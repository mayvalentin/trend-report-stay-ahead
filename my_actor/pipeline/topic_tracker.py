"""
Topic Tracker — bridges scraped TrendReport objects to the persistent data model.

This module is the integration layer between the scraping pipeline and the
SQLite database. It handles:

  1. Ingesting scraped TrendReport → TopicDetection rows
  2. Creating/updating Topic records with accumulated metrics
  3. Refreshing SourceTopicCache after each run
  4. Updating topic trend status (emerging → trending → established)
  5. Generating time-series TopicTrend buckets
  6. Feeding the prioritization engine

Usage in main.py:
    tracker = TopicTracker(db_path)

    # After scraping:
    for report in reports:
        for kw in report.keywords_found:
            detection = tracker.create_detection(report, kw, source_id, run_id)

    # After all detections:
    tracker.finalize_run(run_id)
    summary = tracker.get_run_summary(run_id)
"""

from __future__ import annotations

import json
import math
import sqlite3
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from my_actor.pipeline.models import (
    Topic, TopicDetection, TopicTrend, SourceTopicCache,
    KeywordAlias, Run, RunSummary, RunStatus, SourceReport,
    HotTopic, PriorityTopic, TrendMomentum,
    TrendStatus, Priority,
)

# Forward reference type hint (optional — only needed within the trend-report project)
try:
    from my_actor.scrapers.base import TrendReport  # type: ignore
except ImportError:
    TrendReport = object  # type: ignore  # Standalone usage (tests, validation)


# ═══════════════════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════════════════

# Normalization: strip these from keyword matches before canonical lookup
NORMALIZE_RE = re.compile(r'[^\w\s-]')

# Minimum thresholds for trend status transitions
MIN_SOURCES_FOR_TRENDING = 2
MIN_RUNS_FOR_TRENDING = 2
MIN_SOURCES_FOR_ESTABLISHED = 3
MIN_RUNS_FOR_ESTABLISHED = 3

# A topic is "declining" if it hasn't been detected in this many runs
DECLINING_RUN_THRESHOLD = 2

# How many past runs to consider when marking declined
MAX_PAST_RUNS_FOR_DECLINE = 5


# ═══════════════════════════════════════════════════════════════════════════════
# Topic Tracker
# ═══════════════════════════════════════════════════════════════════════════════

class TopicTracker:
    """
    Persistence layer for topic/trend tracking across scraping runs.

    Creates and manages a SQLite database with the schema defined in schema.sql.
    Each Actor run reads/writes to this database, enabling:
      - Cross-run trend detection (what's new since last time?)
      - Accumulated frequency scoring
      - Source attribution (which sources are talking about what)
      - Priority ranking for PDF report generation
    """

    def __init__(self, db_path: str | Path = ":memory:"):
        self.db_path = Path(db_path)
        self.conn: Optional[sqlite3.Connection] = None
        self._run_stats: dict = defaultdict(int)

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def open(self) -> sqlite3.Connection:
        """Open DB and ensure schema exists."""
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._ensure_schema()
        return self.conn

    def close(self):
        if self.conn:
            self.conn.close()
            self.conn = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *args):
        self.close()

    def _ensure_schema(self):
        """Create tables from embedded DDL if they don't exist."""
        schema_path = Path(__file__).parent / "schema.sql"
        if schema_path.exists():
            ddl = schema_path.read_text()
            self.conn.executescript(ddl)
            self.conn.commit()

    # ── Run Management ─────────────────────────────────────────────────────────

    def start_run(
        self,
        run_id: str,
        sources_requested: int = 0,
    ) -> Run:
        """Create a new run record."""
        run = Run(
            id=run_id,
            sources_requested=sources_requested,
        )
        self.conn.execute(
            """INSERT OR REPLACE INTO run (id, started_at, status, sources_requested)
               VALUES (?, ?, ?, ?)""",
            (run.id, run.started_at, run.status.value, run.sources_requested),
        )
        self.conn.commit()
        return run

    def finalize_run(self, run_id: str, status: RunStatus = RunStatus.COMPLETED):
        """
        Complete a run: update stats, refresh caches, compute trends.
        Call this after all detections for the run have been ingested.
        """
        now = datetime.now(timezone.utc).isoformat()

        # Update run stats
        self.conn.execute(
            """UPDATE run
               SET ended_at = ?, status = ?,
                   sources_succeeded = ?, sources_failed = ?,
                   reports_scraped = ?, reports_filtered = ?,
                   reports_processed = ?,
                   topics_detected = ?, topics_new = ?, topics_updated = ?
               WHERE id = ?""",
            (
                now,
                status.value,
                self._run_stats["sources_succeeded"],
                self._run_stats["sources_failed"],
                self._run_stats["reports_scraped"],
                self._run_stats["reports_filtered"],
                self._run_stats["reports_processed"],
                self._run_stats["topics_detected"],
                self._run_stats["topics_new"],
                self._run_stats["topics_updated"],
                run_id,
            ),
        )

        # Refresh topic metrics
        self._refresh_topic_metrics(run_id)

        # Update trend statuses
        self._update_trend_statuses()

        # Refresh source-topic cache
        self._refresh_source_topic_cache()

        # Update time-series
        self._update_trend_buckets(run_id)

        self.conn.commit()

    # ── Detection Ingestion ────────────────────────────────────────────────────

    def create_detection(
        self,
        report: TrendReport,
        matched_keyword: str,
        source_id: str,
        run_id: str,
    ) -> Optional[TopicDetection]:
        """
        Record a single keyword→topic detection from a scraped report.

        Steps:
          1. Normalize the keyword → canonical topic name
          2. Ensure source exists in source table
          3. Find or create the Topic row
          4. Insert TopicDetection row
          5. Update run stats counters

        Returns the TopicDetection or None if the keyword should be skipped.
        """
        keyword = self._normalize_keyword(matched_keyword)
        if not keyword or len(keyword) < 2:
            return None

        # Ensure source exists
        self._ensure_source(source_id)

        # Determine canonical topic name
        canonical = self._resolve_canonical(keyword)
        category = self._infer_category(keyword)

        # Find or create topic
        topic_id = self._find_or_create_topic(
            name=canonical,
            display_name=self._display_name(matched_keyword),
            category=category,
        )

        # Compute frequency (how many times the keyword appears in the report)
        text = f"{report.report_title} {report.summary} {report.raw_text}".lower()
        frequency = text.count(keyword)

        # Compute local relevance
        relevance = self._compute_local_relevance(report, frequency)

        # Extract context snippet
        snippet = self._extract_snippet(report, keyword)

        detection = TopicDetection.from_trend_report(
            topic_id=topic_id,
            source_id=source_id,
            run_id=run_id,
            report=report,
            matched_keyword=keyword,
            frequency=frequency,
        )
        detection.relevance = relevance
        detection.context_snippet = snippet

        self.conn.execute(
            """INSERT INTO topic_detection
               (topic_id, source_id, run_id, report_title, report_url,
                report_date, matched_keyword, frequency, relevance,
                context_snippet, detected_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                detection.topic_id,
                detection.source_id,
                detection.run_id,
                detection.report_title,
                detection.report_url,
                detection.report_date,
                detection.matched_keyword,
                detection.frequency,
                detection.relevance,
                detection.context_snippet,
                detection.detected_at,
            ),
        )

        self._run_stats["topics_detected"] += 1
        return detection

    def ingest_report_keywords(
        self,
        report: TrendReport,
        source_id: str,
        run_id: str,
    ) -> list[TopicDetection]:
        """
        Ingest all keywords from a single report.
        Convenience wrapper around create_detection for batch processing.
        """
        detections = []
        for kw in report.keywords_found:
            det = self.create_detection(report, kw, source_id, run_id)
            if det:
                detections.append(det)
        return detections

    # ── Query Interface (for classification & prioritization pipeline) ─────────

    def get_hot_topics(self, limit: int = 20) -> list[HotTopic]:
        """Query vw_hot_topics: trending + established topics with sources."""
        rows = self.conn.execute(
            "SELECT * FROM vw_hot_topics ORDER BY trend_score DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [HotTopic(**dict(r)) for r in rows]

    def get_priority_topics(self, limit: int = 20) -> list[PriorityTopic]:
        """Query vw_priority_topics: ranked for report generation."""
        rows = self.conn.execute(
            "SELECT * FROM vw_priority_topics ORDER BY trend_score DESC LIMIT ?",
            (limit,),
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            if 'priority' in d and isinstance(d['priority'], str):
                d['priority'] = Priority(d['priority'])
            result.append(PriorityTopic(**d))
        return result

    def get_topics_for_source(self, source_id: str) -> list[SourceTopicCache]:
        """Get all topics associated with a specific source."""
        rows = self.conn.execute(
            """SELECT * FROM source_topic_cache
               WHERE source_id = ?
               ORDER BY trend_score DESC""",
            (source_id,),
        ).fetchall()
        return [
            SourceTopicCache(
                source_id=r["source_id"],
                topic_id=r["topic_id"],
                topic_name=r["topic_name"],
                topic_category=r["topic_category"],
                topic_status=TrendStatus(r["topic_status"]),
                trend_score=r["trend_score"],
                last_detected=r["last_detected"],
                detection_count=r["detection_count"],
            )
            for r in rows
        ]

    def get_trend_momentum(self, weeks: int = 8) -> list[TrendMomentum]:
        """Time-series trend data for the last N weeks."""
        cutoff = (datetime.now(timezone.utc) - timedelta(weeks=weeks)).strftime("%Y-%m-%d")
        rows = self.conn.execute(
            "SELECT * FROM vw_trend_momentum WHERE bucket_start >= ?",
            (cutoff,),
        ).fetchall()
        return [TrendMomentum(**dict(r)) for r in rows]

    def get_source_report(self, source_id: str) -> SourceReport:
        """Aggregated trend report for one source."""
        cache = self.get_topics_for_source(source_id)
        source_row = self.conn.execute(
            "SELECT name FROM source WHERE id = ?", (source_id,)
        ).fetchone()

        trending = [t for t in cache if t.topic_status in (TrendStatus.TRENDING, TrendStatus.ESTABLISHED)]
        emerging = [t for t in cache if t.topic_status == TrendStatus.EMERGING]

        return SourceReport(
            source_id=source_id,
            source_name=source_row["name"] if source_row else source_id,
            topic_count=len(cache),
            trending_count=len(trending),
            emerging_count=len(emerging),
            top_topics=[],  # Filled by caller if needed
        )

    def get_run_summary(self, run_id: str) -> RunSummary:
        """Complete summary for a run: all aggregates the pipeline needs."""
        run_row = self.conn.execute(
            "SELECT * FROM run WHERE id = ?", (run_id,)
        ).fetchone()
        if not run_row:
            raise ValueError(f"Run {run_id} not found")

        run = Run(**{k: run_row[k] for k in run_row.keys()
                       if k in Run.__dataclass_fields__})
        run.status = RunStatus(run.status) if run.status else RunStatus.RUNNING

        # New topics this run
        new_topic_rows = self.conn.execute(
            """SELECT DISTINCT t.* FROM topic t
               JOIN topic_detection td ON td.topic_id = t.id
               WHERE td.run_id = ?
               AND t.run_count = 1""",
            (run_id,),
        ).fetchall()
        new_topics = [
            Topic(**{k: row[k] for k in row.keys()
                    if k in Topic.__dataclass_fields__}) for row in new_topic_rows
        ]

        return RunSummary(
            run=run,
            topics=[],
            hot_topics=self.get_hot_topics(),
            priority_topics=self.get_priority_topics(),
            new_topics=new_topics,
            momentum=self.get_trend_momentum(),
        )

    def check_new_only(self, source_id: str, report_urls: list[str]) -> list[str]:
        """
        Monitoring mode: filter out already-seen report URLs.
        Returns only genuinely new URLs for this source.
        """
        if not report_urls:
            return []

        placeholders = ",".join("?" * len(report_urls))
        seen_rows = self.conn.execute(
            f"""SELECT DISTINCT report_url FROM topic_detection
                WHERE source_id = ? AND report_url IN ({placeholders})""",
            (source_id, *report_urls),
        ).fetchall()

        seen = {r["report_url"] for r in seen_rows}
        return [u for u in report_urls if u not in seen]

    def get_last_run_state(self) -> dict:
        """Get the most recent completed run's snapshot for comparison."""
        last_run = self.conn.execute(
            "SELECT id, started_at, ended_at FROM run WHERE status = 'completed' ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        if not last_run:
            return {"has_previous": False}

        return {
            "has_previous": True,
            "run_id": last_run["id"],
            "started_at": last_run["started_at"],
            "ended_at": last_run["ended_at"],
            "topic_count": self.conn.execute("SELECT COUNT(*) FROM topic").fetchone()[0],
            "hot_trends": len(self.get_hot_topics()),
        }

    # ── Internal Methods ───────────────────────────────────────────────────────

    def _ensure_source(self, source_id: str):
        """Create a source row if it doesn't exist (auto-registration)."""
        existing = self.conn.execute(
            "SELECT id FROM source WHERE id = ?", (source_id,)
        ).fetchone()
        if not existing:
            self.conn.execute(
                """INSERT OR IGNORE INTO source (id, name, url, category, language)
                   VALUES (?, ?, ?, ?, ?)""",
                (source_id, source_id, "", "general", "en"),
            )
            self.conn.commit()

    def _normalize_keyword(self, kw: str) -> str:
        """Normalize a keyword for canonical lookup."""
        kw = NORMALIZE_RE.sub("", kw)
        kw = " ".join(kw.split())
        return kw.lower().strip()

    def _resolve_canonical(self, keyword: str) -> str:
        """
        Resolve a keyword to its canonical topic name.
        First checks keyword_alias table, falls back to the keyword itself.
        """
        row = self.conn.execute(
            "SELECT canonical_topic_id, t.name FROM keyword_alias ka "
            "LEFT JOIN topic t ON t.id = ka.canonical_topic_id "
            "WHERE ka.alias = ?",
            (keyword,),
        ).fetchone()

        if row and row["name"]:
            return row["name"]
        return keyword

    def _display_name(self, keyword: str) -> str:
        """Generate a display-friendly name for a keyword."""
        # If the keyword has mixed case or special chars, preserve it
        # For simple lowercase keywords, title-case them
        return keyword.title() if keyword.islower() and keyword.isalpha() else keyword

    def _infer_category(self, keyword: str) -> str:
        """Infer category from keyword aliases."""
        row = self.conn.execute(
            "SELECT category FROM keyword_alias WHERE alias = ?",
            (keyword,),
        ).fetchone()
        return row["category"] if row else "general"

    def _find_or_create_topic(
        self,
        name: str,
        display_name: str,
        category: str,
    ) -> int:
        """Find existing topic by name or create a new one. Returns topic_id."""
        row = self.conn.execute(
            "SELECT id FROM topic WHERE name = ?", (name,)
        ).fetchone()

        if row:
            self._run_stats["topics_updated"] += 1
            return row["id"]

        # New topic
        now = datetime.now(timezone.utc).isoformat()
        cursor = self.conn.execute(
            """INSERT INTO topic (name, display_name, category, keywords,
                                  first_detected_at, last_detected_at, created_at, updated_at)
               VALUES (?, ?, ?, '[]', ?, ?, ?, ?)""",
            (name, display_name, category, now, now, now, now),
        )
        self._run_stats["topics_new"] += 1
        return cursor.lastrowid

    def _compute_local_relevance(self, report: TrendReport, frequency: int) -> float:
        """
        Compute local relevance score (0.0–1.0) for a keyword within a report.
        Factors: report's own trend_score (if set), keyword frequency, report length.
        """
        base = report.trend_score if report.trend_score else 0.3
        # Frequency boost: log scale to avoid over-weighting
        freq_boost = min(1.0, (frequency ** 0.5) / 10)
        return round(min(1.0, base * 0.6 + freq_boost * 0.4), 3)

    def _extract_snippet(self, report: TrendReport, keyword: str, context_chars: int = 200) -> str:
        """Extract context snippet around a keyword match in report text."""
        text = f"{report.report_title} {report.summary} {report.raw_text}".lower()
        idx = text.find(keyword)
        if idx < 0:
            return report.summary[:context_chars]

        start = max(0, idx - context_chars // 2)
        end = min(len(text), idx + len(keyword) + context_chars // 2)
        snippet = text[start:end].strip()

        # Trim to sentence boundaries
        if start > 0 and ". " in snippet[:50]:
            snippet = snippet.split(". ", 1)[-1]
        if end < len(text) and ". " in snippet[-50:]:
            snippet = snippet.rsplit(". ", 1)[0] + "."

        return snippet[:context_chars]

    def _refresh_topic_metrics(self, run_id: str):
        """
        Recalculate accumulated metrics for all topics that had detections
        in the current run. Updates: detection_count, source_count, run_count,
        first_detected_at, last_detected_at.
        """
        self.conn.execute("""
            UPDATE topic SET
                detection_count = (
                    SELECT COUNT(*) FROM topic_detection WHERE topic_id = topic.id
                ),
                source_count = (
                    SELECT COUNT(DISTINCT source_id) FROM topic_detection WHERE topic_id = topic.id
                ),
                run_count = (
                    SELECT COUNT(DISTINCT run_id) FROM topic_detection WHERE topic_id = topic.id
                ),
                first_detected_at = (
                    SELECT MIN(detected_at) FROM topic_detection WHERE topic_id = topic.id
                ),
                last_detected_at = (
                    SELECT MAX(detected_at) FROM topic_detection WHERE topic_id = topic.id
                ),
                updated_at = datetime('now')
            WHERE id IN (
                SELECT DISTINCT topic_id FROM topic_detection WHERE run_id = ?
            )
        """, (run_id,))

    def _update_trend_statuses(self):
        """
        Apply threshold rules to update trend_status for all non-archived topics.

        Rules:
          - established: ≥3 sources AND ≥3 runs
          - trending:    ≥2 sources OR ≥2 runs
          - declining:   missed last 2+ completed runs
          - emerging:    everything else
        """
        # Get the last N completed run IDs for decline detection
        recent_runs = self.conn.execute(
            "SELECT id FROM run WHERE status = 'completed' ORDER BY started_at DESC LIMIT ?",
            (MAX_PAST_RUNS_FOR_DECLINE,),
        ).fetchall()
        recent_run_ids = [r["id"] for r in recent_runs]

        if len(recent_run_ids) < DECLINING_RUN_THRESHOLD:
            # Not enough history for decline detection
            self.conn.execute("""
                UPDATE topic SET
                    trend_status = CASE
                        WHEN trend_status = 'archived' THEN 'archived'
                        WHEN source_count >= ? AND run_count >= ? THEN 'established'
                        WHEN source_count >= ? OR run_count >= ? THEN 'trending'
                        ELSE 'emerging'
                    END,
                    updated_at = datetime('now')
                WHERE trend_status != 'archived'
            """, (
                MIN_SOURCES_FOR_ESTABLISHED, MIN_RUNS_FOR_ESTABLISHED,
                MIN_SOURCES_FOR_TRENDING, MIN_RUNS_FOR_TRENDING,
            ))
        else:
            # Check which topics missed the last DECLINING_RUN_THRESHOLD runs
            recent_ids_str = ",".join(f"'{rid}'" for rid in recent_run_ids[:DECLINING_RUN_THRESHOLD])
            self.conn.execute(f"""
                UPDATE topic SET
                    trend_status = CASE
                        WHEN trend_status = 'archived' THEN 'archived'
                        WHEN source_count >= ? AND run_count >= ? THEN 'established'
                        WHEN source_count >= ? OR run_count >= ? THEN 'trending'
                        WHEN (
                            SELECT COUNT(DISTINCT run_id) FROM topic_detection
                            WHERE topic_id = topic.id AND run_id IN ({recent_ids_str})
                        ) = 0 THEN 'declining'
                        ELSE 'emerging'
                    END,
                    updated_at = datetime('now')
                WHERE trend_status != 'archived'
            """, (
                MIN_SOURCES_FOR_ESTABLISHED, MIN_RUNS_FOR_ESTABLISHED,
                MIN_SOURCES_FOR_TRENDING, MIN_RUNS_FOR_TRENDING,
            ))

    def _refresh_source_topic_cache(self):
        """Rebuild the source_topic_cache materialized view."""
        self.conn.execute("DELETE FROM source_topic_cache")
        self.conn.execute("""
            INSERT INTO source_topic_cache
                (source_id, topic_id, topic_name, topic_category,
                 topic_status, trend_score, last_detected, detection_count)
            SELECT
                td.source_id,
                t.id,
                t.display_name,
                t.category,
                t.trend_status,
                t.trend_score,
                MAX(td.detected_at),
                COUNT(*)
            FROM topic_detection td
            JOIN topic t ON t.id = td.topic_id
            GROUP BY td.source_id, t.id
        """)

    def _update_trend_buckets(self, run_id: str):
        """
        Update time-series TopicTrend buckets for the current week.
        Aggregates topic_detection rows into 'week' buckets.
        """
        # Determine the start of the current ISO week
        now = datetime.now(timezone.utc)
        week_start = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")

        # Aggregate detections for this run into the current week bucket
        self.conn.execute("""
            INSERT OR REPLACE INTO topic_trend
                (topic_id, bucket_type, bucket_start, detection_count, source_count, score)
            SELECT
                td.topic_id,
                'week',
                ?,
                COUNT(*),
                COUNT(DISTINCT td.source_id),
                AVG(td.relevance)
            FROM topic_detection td
            WHERE td.run_id = ?
            GROUP BY td.topic_id
        """, (week_start, run_id))


# ═══════════════════════════════════════════════════════════════════════════════
# Prioritization Engine
# ═══════════════════════════════════════════════════════════════════════════════

class PrioritizationEngine:
    """
    Feeds the PDF generator and report logic with ranked topics.

    Priority is determined by:
      1. trend_status (established > trending > emerging)
      2. trend_score (cross-source confirmed topics rank higher)
      3. recency (recently detected topics get a boost)
      4. source diversity (mentioned in more sources = higher priority)
    """

    def __init__(self, tracker: TopicTracker):
        self.tracker = tracker

    def rank_topics(
        self,
        min_score: float = 0.0,
        max_results: int = 20,
        categories: Optional[list[str]] = None,
    ) -> list[PriorityTopic]:
        """
        Return priority-ranked topics for report generation.

        Args:
            min_score: Minimum trend_score threshold
            max_results: Max topics to return
            categories: Optional category filter
        """
        topics = self.tracker.get_priority_topics(limit=max_results * 2)

        # Filter
        if min_score > 0:
            topics = [t for t in topics if t.trend_score >= min_score]
        if categories:
            topics = [t for t in topics if t.category in categories]

        # Sort: priority tier first, then score
        priority_order = {
            Priority.CRITICAL: 0,
            Priority.HIGH: 1,
            Priority.MEDIUM: 2,
            Priority.LOW: 3,
        }
        topics.sort(
            key=lambda t: (
                priority_order.get(t.priority, 9),
                -t.trend_score,
            )
        )

        return topics[:max_results]

    def get_source_rankings(self) -> list[SourceReport]:
        """Rank sources by how many trending topics they contribute."""
        cache_rows = self.tracker.conn.execute("""
            SELECT
                source_id,
                s.name AS source_name,
                COUNT(*) AS topic_count,
                SUM(CASE WHEN topic_status IN ('trending', 'established') THEN 1 ELSE 0 END) AS trending_count,
                SUM(CASE WHEN topic_status = 'emerging' THEN 1 ELSE 0 END) AS emerging_count
            FROM source_topic_cache stc
            JOIN source s ON s.id = stc.source_id
            GROUP BY source_id
            ORDER BY trending_count DESC, topic_count DESC
        """).fetchall()

        return [
            SourceReport(
                source_id=r["source_id"],
                source_name=r["source_name"],
                topic_count=r["topic_count"],
                trending_count=r["trending_count"],
                emerging_count=r["emerging_count"],
            )
            for r in cache_rows
        ]

    def detect_cross_source_trends(self, min_sources: int = 2) -> list[dict]:
        """
        Find keywords appearing in multiple sources during the current period.
        These are the strongest trend signals.
        """
        rows = self.tracker.conn.execute("""
            SELECT
                t.display_name,
                t.category,
                COUNT(DISTINCT td.source_id) AS source_count,
                GROUP_CONCAT(DISTINCT s.name) AS source_names,
                COUNT(*) AS total_detections,
                AVG(td.relevance) AS avg_relevance
            FROM topic_detection td
            JOIN topic t ON t.id = td.topic_id
            JOIN source s ON s.id = td.source_id
            GROUP BY t.id
            HAVING source_count >= ?
            ORDER BY source_count DESC, total_detections DESC
        """, (min_sources,)).fetchall()

        return [dict(r) for r in rows]

    def prioritize_sources_by_interests(
        self,
        interests: list[str],
    ) -> list[dict]:
        """
        Rank sources by how well their detected topics match user interests.

        For each source, this method:
          1. Retrieves all topics from source_topic_cache
          2. Scores each topic against the user's interest keywords using
             word-boundary matching (same logic as interest_filter.py)
          3. Aggregates weighted scores: topic relevance × detection_count × status multiplier
          4. Returns sources sorted by total interest match score

        Args:
            interests: List of topic keywords the user cares about.
                       Examples: ['artificial intelligence', 'sustainable design', 'ESG']

        Returns:
            List of dicts with keys:
              - source_id: Source slug
              - source_name: Display name
              - match_score: Aggregate relevance score (float, higher = better match)
              - matched_topics: List of topic names that matched interests
              - matched_count: How many topics matched
              - total_topics: Total topics tracked for this source
              - top_match: The best-matching topic name
              - top_match_score: Score of the best-matching topic

            Sources with zero matches are included at the bottom with match_score=0.
            Empty interests returns all sources with score=0.
        """
        if not interests:
            # No interests specified — return all sources unranked
            all_sources = self.tracker.conn.execute("""
                SELECT DISTINCT stc.source_id, s.name AS source_name,
                       0.0 AS match_score, '' AS matched_topics,
                       0 AS matched_count, COUNT(*) AS total_topics
                FROM source_topic_cache stc
                JOIN source s ON s.id = stc.source_id
                GROUP BY stc.source_id
                ORDER BY s.name
            """).fetchall()
            return [
                {
                    "source_id": r["source_id"],
                    "source_name": r["source_name"],
                    "match_score": 0.0,
                    "matched_topics": [],
                    "matched_count": 0,
                    "total_topics": r["total_topics"],
                    "top_match": "",
                    "top_match_score": 0.0,
                }
                for r in all_sources
            ]

        # Normalize interest keywords
        interests_lower = [i.lower().strip() for i in interests if i.strip()]

        def _matches_interest(topic_name: str, topic_category: str) -> tuple[bool, float]:
            """Check if a topic name/category matches any interest keyword.
            Returns (matched, score) where score is 1.0 for exact match,
            0.5 for partial/phrase match, 0.0 for no match.
            """
            text = f"{topic_name} {topic_category}".lower()
            best_score = 0.0
            for interest in interests_lower:
                # Full phrase match (word boundary)
                if bool(re.search(rf'\b{re.escape(interest)}\b', text)):
                    return True, 1.0
                # Partial: if multi-word interest, at least half the words match
                words = interest.split()
                if len(words) > 1:
                    matched_words = sum(
                        1 for w in words
                        if bool(re.search(rf'\b{re.escape(w)}\b', text))
                    )
                    if matched_words >= len(words) * 0.5:
                        partial_score = 0.5 * (matched_words / len(words))
                        best_score = max(best_score, partial_score)
            return (True, best_score) if best_score > 0 else (False, 0.0)

        # Query all source-topic pairs
        rows = self.tracker.conn.execute("""
            SELECT
                stc.source_id,
                s.name AS source_name,
                stc.topic_name,
                stc.topic_category,
                stc.topic_status,
                stc.trend_score,
                stc.detection_count
            FROM source_topic_cache stc
            JOIN source s ON s.id = stc.source_id
            ORDER BY stc.source_id, stc.trend_score DESC
        """).fetchall()

        if not rows:
            return []

        # Aggregate per source

        source_data: dict[str, dict] = defaultdict(lambda: {
            "source_id": "",
            "source_name": "",
            "match_score": 0.0,
            "matched_topics": [],
            "matched_count": 0,
            "total_topics": 0,
            "top_match": "",
            "top_match_score": 0.0,
        })

        for r in rows:
            sid = r["source_id"]
            entry = source_data[sid]
            entry["source_id"] = sid
            entry["source_name"] = r["source_name"]
            entry["total_topics"] += 1

            matched, interest_score = _matches_interest(
                r["topic_name"], r["topic_category"]
            )
            if matched or interest_score > 0:
                # Topic relevance weight: detection_count + trend_status bonus
                status_mult = {
                    "established": 3.0,
                    "trending": 2.0,
                    "emerging": 1.0,
                    "declining": 0.5,
                }.get(r["topic_status"], 1.0)

                # Match score = interest_score × status_weight × log(detection_count + 1)
                detection_weight = math.log(r["detection_count"] + 1, 2)
                topic_match_score = interest_score * status_mult * detection_weight

                entry["match_score"] += topic_match_score
                entry["matched_topics"].append(r["topic_name"])
                entry["matched_count"] += 1

                if topic_match_score > entry["top_match_score"]:
                    entry["top_match_score"] = topic_match_score
                    entry["top_match"] = r["topic_name"]

        # Build result list sorted by match_score desc, then by source_name
        result = []
        for sid, data in sorted(
            source_data.items(),
            key=lambda item: (-item[1]["match_score"], item[1]["source_name"]),
        ):
            result.append({
                "source_id": data["source_id"],
                "source_name": data["source_name"],
                "match_score": round(data["match_score"], 3),
                "matched_topics": data["matched_topics"],
                "matched_count": data["matched_count"],
                "total_topics": data["total_topics"],
                "top_match": data["top_match"],
                "top_match_score": round(data["top_match_score"], 3),
            })

        # Include any sources that exist but have zero topics (no cache rows)
        all_source_rows = self.tracker.conn.execute(
            "SELECT id, name FROM source"
        ).fetchall()
        known_ids = {r["source_id"] for r in result}
        for s in all_source_rows:
            if s["id"] not in known_ids:
                result.append({
                    "source_id": s["id"],
                    "source_name": s["name"],
                    "match_score": 0.0,
                    "matched_topics": [],
                    "matched_count": 0,
                    "total_topics": 0,
                    "top_match": "",
                    "top_match_score": 0.0,
                })

        return result