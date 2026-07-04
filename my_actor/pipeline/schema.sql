-- =============================================================================
-- Trend Report — Stay Ahead: Data Model for Topics & Trends per Source
-- =============================================================================
-- SQLite DDL (compatible with Apify Key-Value Store via JSON serialization)
--
-- Design goals:
--   1. Track topics/subjects per source across multiple runs
--   2. Compute trend scores from accumulated detections
--   3. Enable monitoring mode (only-new detection)
--   4. Feed prioritization logic (which trends to highlight)
--   5. Time-series querying for trend evolution visualization
-- =============================================================================

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;


-- =============================================================================
-- 1. SOURCE — Monitored data sources
-- =============================================================================
-- Each source corresponds to one configured scraper (UNESCO, DNI, etc.)
-- Static config lives in Python config.py; this is the operational record.

CREATE TABLE IF NOT EXISTS source (
    id              TEXT PRIMARY KEY,          -- slug: 'unesco', 'dni', 'mit_sloan'
    name            TEXT NOT NULL,             -- Display: 'UNESCO', 'DNI Global Trends 2040'
    url             TEXT NOT NULL,             -- Base URL for scraping
    category        TEXT NOT NULL,             -- Primary category (marketing/design/technology/...)
    language        TEXT NOT NULL DEFAULT 'en',-- 'pt' or 'en'
    active          INTEGER NOT NULL DEFAULT 1,-- 1=active, 0=paused
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);


-- =============================================================================
-- 2. TOPIC — An identified subject/theme/trend topic
-- =============================================================================
-- Topics are the atomic unit of trend analysis. A topic can be:
--   - A keyword match (e.g. "generative AI")
--   - An extracted named entity (e.g. "ChatGPT")
--   - A manually curated subject (e.g. "sustainable packaging")
--
-- Topics accumulate detections across sources and runs. When a topic crosses
-- thresholds (min_sources, min_detections) it becomes a confirmed trend.

CREATE TABLE IF NOT EXISTS topic (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,       -- Canonical name (lowercase, trimmed)
    display_name    TEXT NOT NULL,              -- Display name (original casing)
    category        TEXT NOT NULL,              -- Category from keyword map
    keywords        TEXT NOT NULL DEFAULT '[]', -- JSON array of related keywords/aliases

    -- Detection lifecycle
    first_detected_at   TEXT,                   -- ISO timestamp of first detection
    last_detected_at    TEXT,                   -- ISO timestamp of most recent detection
    detection_count     INTEGER NOT NULL DEFAULT 0, -- Total number of detections (all sources)
    source_count        INTEGER NOT NULL DEFAULT 0, -- Number of unique sources that mentioned it
    run_count           INTEGER NOT NULL DEFAULT 0, -- Number of runs where it appeared

    -- Computed metrics (updated by trend_score engine after each run)
    trend_score     REAL NOT NULL DEFAULT 0.0,  -- Aggregate relevance (0.0–1.0+)
    trend_status    TEXT NOT NULL DEFAULT 'emerging',
        -- 'emerging'    = detected in 1 source, < 2 runs
        -- 'trending'    = detected in ≥2 sources OR ≥2 consecutive runs
        -- 'established' = detected in ≥3 sources AND ≥3 runs
        -- 'declining'   = no recent detections (missed last 2+ runs)
        -- 'archived'    = manually archived / false positive

    -- Metadata
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_topic_category ON topic(category);
CREATE INDEX idx_topic_status ON topic(trend_status);
CREATE INDEX idx_topic_score ON topic(trend_score DESC);
CREATE INDEX idx_topic_last_detected ON topic(last_detected_at);


-- =============================================================================
-- 3. TOPIC_DETECTION — A single mention/finding of a topic in a source
-- =============================================================================
-- Each row represents one topic being found in one report from one source
-- during one run. This is the fact table that feeds all analytics.

CREATE TABLE IF NOT EXISTS topic_detection (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id        INTEGER NOT NULL REFERENCES topic(id) ON DELETE CASCADE,
    source_id       TEXT NOT NULL REFERENCES source(id) ON DELETE CASCADE,
    run_id          TEXT NOT NULL,              -- Run identifier (UUID or ISO timestamp)

    -- What was detected
    report_title    TEXT,                       -- Title of the report where found
    report_url      TEXT,                       -- URL to the source report
    report_date     TEXT,                       -- Publication date from the report
    matched_keyword TEXT,                       -- The specific keyword that triggered detection

    -- Detection quality
    frequency       INTEGER NOT NULL DEFAULT 1, -- How many times keyword appeared in report
    relevance       REAL NOT NULL DEFAULT 0.5,  -- Local relevance score (0.0–1.0)
    context_snippet TEXT,                       -- Surrounding text for human review (~200 chars)

    detected_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_detection_topic ON topic_detection(topic_id, detected_at);
CREATE INDEX idx_detection_source ON topic_detection(source_id, detected_at);
CREATE INDEX idx_detection_run ON topic_detection(run_id);


-- =============================================================================
-- 4. RUN — Execution record for each Actor run
-- =============================================================================
-- Tracks each scraping run: what was run, how many reports found, errors, etc.
-- Used by monitoring mode to compare runs and detect new content.

CREATE TABLE IF NOT EXISTS run (
    id              TEXT PRIMARY KEY,           -- run-YYYYMMDD-HHMMSS or UUID
    started_at      TEXT NOT NULL,
    ended_at        TEXT,
    status          TEXT NOT NULL DEFAULT 'running',
        -- 'running', 'completed', 'failed', 'partial'

    -- Stats
    sources_requested  INTEGER NOT NULL DEFAULT 0,
    sources_succeeded  INTEGER NOT NULL DEFAULT 0,
    sources_failed     INTEGER NOT NULL DEFAULT 0,
    reports_scraped    INTEGER NOT NULL DEFAULT 0,
    reports_filtered   INTEGER NOT NULL DEFAULT 0,  -- Removed by noise filter
    reports_processed  INTEGER NOT NULL DEFAULT 0,  -- After filtering
    topics_detected    INTEGER NOT NULL DEFAULT 0,  -- New topic_detection rows
    topics_new         INTEGER NOT NULL DEFAULT 0,  -- Newly created topics
    topics_updated     INTEGER NOT NULL DEFAULT 0,  -- Existing topics with new detections

    -- Error tracking
    error_summary   TEXT,                       -- Aggregated error messages if any

    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_run_started ON run(started_at);


-- =============================================================================
-- 5. TOPIC_TREND — Time-series aggregation for trend visualization
-- =============================================================================
-- Pre-computed weekly/monthly buckets showing how topic detection evolves.
-- Updated at the end of each run by aggregating topic_detection rows.

CREATE TABLE IF NOT EXISTS topic_trend (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id        INTEGER NOT NULL REFERENCES topic(id) ON DELETE CASCADE,
    bucket_type     TEXT NOT NULL DEFAULT 'week', -- 'week' or 'month'
    bucket_start    TEXT NOT NULL,              -- ISO date of bucket start (e.g. '2026-06-30')
    detection_count INTEGER NOT NULL DEFAULT 0,
    source_count    INTEGER NOT NULL DEFAULT 0,
    score           REAL NOT NULL DEFAULT 0.0,

    UNIQUE(topic_id, bucket_type, bucket_start)
);

CREATE INDEX idx_trend_topic_time ON topic_trend(topic_id, bucket_start);


-- =============================================================================
-- 6. SOURCE_TOPIC_CACHE — Denormalized snapshot of topics per source
-- =============================================================================
-- Materialized after each run for fast queries like:
--   - "What topics is UNESCO talking about right now?"
--   - "Which source has the most trending topics?"
-- Avoids JOINs in the hot path of the prioritization engine.

CREATE TABLE IF NOT EXISTS source_topic_cache (
    source_id       TEXT NOT NULL REFERENCES source(id) ON DELETE CASCADE,
    topic_id        INTEGER NOT NULL REFERENCES topic(id) ON DELETE CASCADE,
    topic_name      TEXT NOT NULL,
    topic_category  TEXT NOT NULL,
    topic_status    TEXT NOT NULL,
    trend_score     REAL NOT NULL DEFAULT 0.0,
    last_detected   TEXT,
    detection_count INTEGER NOT NULL DEFAULT 0,

    PRIMARY KEY (source_id, topic_id)
);

CREATE INDEX idx_stc_source_score ON source_topic_cache(source_id, trend_score DESC);
CREATE INDEX idx_stc_status ON source_topic_cache(topic_status);


-- =============================================================================
-- 7. KEYWORD_ALIAS — Maps keyword variations to canonical topics
-- =============================================================================
-- When a keyword like "IA generativa" is detected, it maps to the canonical
-- topic "generative AI". This table bridges raw keyword matches → normalized topics.

CREATE TABLE IF NOT EXISTS keyword_alias (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    alias           TEXT NOT NULL UNIQUE,        -- Raw keyword (lowercase, trimmed)
    canonical_topic_id INTEGER REFERENCES topic(id) ON DELETE SET NULL,
    category        TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_alias_lookup ON keyword_alias(alias);


-- =============================================================================
-- VIEWS — Convenience views for the classification & prioritization pipeline
-- =============================================================================

-- Hot topics with source attribution
CREATE VIEW IF NOT EXISTS vw_hot_topics AS
SELECT
    t.id AS topic_id,
    t.display_name,
    t.category,
    t.trend_status,
    t.trend_score,
    t.source_count,
    t.detection_count,
    t.first_detected_at,
    t.last_detected_at,
    GROUP_CONCAT(DISTINCT stc.source_id) AS sources,
    COUNT(DISTINCT stc.source_id) AS active_sources
FROM topic t
JOIN source_topic_cache stc ON stc.topic_id = t.id
WHERE t.trend_status IN ('trending', 'established')
GROUP BY t.id
ORDER BY t.trend_score DESC;


-- Topics to prioritize for the next report (fresh + high momentum)
CREATE VIEW IF NOT EXISTS vw_priority_topics AS
SELECT
    t.id AS topic_id,
    t.display_name,
    t.category,
    t.trend_status,
    t.trend_score,
    t.source_count,
    t.detection_count,
    t.last_detected_at,
    julianday('now') - julianday(t.last_detected_at) AS days_since_last,
    CASE
        WHEN t.trend_status = 'established' AND t.trend_score >= 1.5 THEN 'critical'
        WHEN t.trend_status IN ('trending', 'established') THEN 'high'
        WHEN t.trend_status = 'emerging' AND t.detection_count >= 3 THEN 'medium'
        ELSE 'low'
    END AS priority
FROM topic t
WHERE t.trend_status != 'archived'
ORDER BY
    CASE priority
        WHEN 'critical' THEN 0
        WHEN 'high' THEN 1
        WHEN 'medium' THEN 2
        ELSE 3
    END,
    t.trend_score DESC;


-- Trending time-series for the last 8 weeks
CREATE VIEW IF NOT EXISTS vw_trend_momentum AS
SELECT
    t.display_name,
    t.category,
    tt.bucket_start,
    tt.detection_count,
    tt.source_count,
    tt.score,
    SUM(tt.detection_count) OVER (
        PARTITION BY t.id
        ORDER BY tt.bucket_start
        ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
    ) AS rolling_4w_detections
FROM topic_trend tt
JOIN topic t ON t.id = tt.topic_id
WHERE tt.bucket_start >= date('now', '-56 days')
ORDER BY t.display_name, tt.bucket_start;