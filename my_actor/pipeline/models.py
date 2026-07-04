"""
Data models for the Trend Report topic/trend persistence layer.

These dataclasses map to the SQLite schema (schema.sql) and provide:
  - Type-safe row representations
  - JSON serialization for Apify Key-Value Store backup
  - Methods for the classification pipeline and prioritization engine

Usage in pipeline:
  1. After scraping: TopicDetector extracts topics from TrendReport objects
  2. Each detection → TopicDetection row inserted
  3. topic_tracker.ingest_detections() updates topic and source_topic_cache
  4. prioritizer.query_priority_topics() reads vw_priority_topics for ranking
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ═══════════════════════════════════════════════════════════════════════════════
# Enums
# ═══════════════════════════════════════════════════════════════════════════════

class TrendStatus(str, Enum):
    """Lifecycle stages of a topic in the trend pipeline."""
    EMERGING = "emerging"          # Detected in 1 source, < 2 runs
    TRENDING = "trending"          # ≥2 sources OR ≥2 consecutive runs
    ESTABLISHED = "established"    # ≥3 sources AND ≥3 runs
    DECLINING = "declining"        # No recent detections (missed last 2+ runs)
    ARCHIVED = "archived"          # Manually archived or false positive


class Priority(str, Enum):
    """Prioritization tiers for the report generation engine."""
    CRITICAL = "critical"   # Established + high score
    HIGH = "high"           # Trending or established
    MEDIUM = "medium"       # Emerging with 3+ detections
    LOW = "low"             # Everything else


class RunStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


# ═══════════════════════════════════════════════════════════════════════════════
# Core Data Models
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Source:
    """A monitored data source (maps to config.SOURCES entries)."""
    id: str                      # slug: 'unesco', 'dni', etc.
    name: str                    # Display name
    url: str                     # Base URL
    category: str                # Primary category
    language: str = "en"         # 'pt' or 'en'
    active: bool = True
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "url": self.url,
            "category": self.category,
            "language": self.language,
            "active": int(self.active),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_config(cls, slug: str, cfg) -> Source:
        """Create from config.SourceConfig."""
        return cls(
            id=slug,
            name=cfg.name,
            url=cfg.url,
            category=cfg.category,
            language=cfg.language,
        )


@dataclass
class Topic:
    """An identified subject/theme that may become a trend."""
    id: Optional[int] = None
    name: str = ""                        # Canonical lowercase name
    display_name: str = ""                # Original casing for display
    category: str = "general"
    keywords: list[str] = field(default_factory=list)   # Aliases / related terms

    # Detection lifecycle
    first_detected_at: Optional[str] = None
    last_detected_at: Optional[str] = None
    detection_count: int = 0
    source_count: int = 0
    run_count: int = 0

    # Computed metrics
    trend_score: float = 0.0
    trend_status: TrendStatus = TrendStatus.EMERGING

    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "display_name": self.display_name,
            "category": self.category,
            "keywords": self.keywords,
            "first_detected_at": self.first_detected_at,
            "last_detected_at": self.last_detected_at,
            "detection_count": self.detection_count,
            "source_count": self.source_count,
            "run_count": self.run_count,
            "trend_score": self.trend_score,
            "trend_status": self.trend_status.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def compute_status(self) -> TrendStatus:
        """
        Determine trend_status from accumulated metrics.
        Called by topic_tracker after each run's detections are ingested.
        """
        if self.trend_status == TrendStatus.ARCHIVED:
            return TrendStatus.ARCHIVED

        if self.source_count >= 3 and self.run_count >= 3:
            return TrendStatus.ESTABLISHED
        elif self.source_count >= 2 or self.run_count >= 2:
            return TrendStatus.TRENDING
        else:
            return TrendStatus.EMERGING


@dataclass
class TopicDetection:
    """A single detection of a topic in a source report during a run."""
    id: Optional[int] = None
    topic_id: int = 0
    source_id: str = ""
    run_id: str = ""

    # Source report context
    report_title: str = ""
    report_url: str = ""
    report_date: Optional[str] = None
    matched_keyword: str = ""

    # Quality metrics
    frequency: int = 1                 # How many times keyword appeared in report
    relevance: float = 0.5             # 0.0–1.0 local relevance score
    context_snippet: str = ""          # Surrounding text (~200 chars)

    detected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @classmethod
    def from_trend_report(
        cls,
        topic_id: int,
        source_id: str,
        run_id: str,
        report: "TrendReport",         # Forward ref to base.TrendReport
        matched_keyword: str,
        frequency: int = 1,
    ) -> TopicDetection:
        """Create a detection from a scraped TrendReport + matched keyword."""
        return cls(
            topic_id=topic_id,
            source_id=source_id,
            run_id=run_id,
            report_title=report.report_title,
            report_url=report.report_url,
            report_date=report.report_date,
            matched_keyword=matched_keyword,
            frequency=frequency,
            relevance=report.trend_score if report.trend_score else 0.5,
            detected_at=report.scraped_at,
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "topic_id": self.topic_id,
            "source_id": self.source_id,
            "run_id": self.run_id,
            "report_title": self.report_title,
            "report_url": self.report_url,
            "report_date": self.report_date,
            "matched_keyword": self.matched_keyword,
            "frequency": self.frequency,
            "relevance": self.relevance,
            "context_snippet": self.context_snippet,
            "detected_at": self.detected_at,
        }


@dataclass
class Run:
    """Execution record for a single Actor run."""
    id: str                                    # run-YYYYMMDD-HHMMSS
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    ended_at: Optional[str] = None
    status: RunStatus = RunStatus.RUNNING

    # Stats
    sources_requested: int = 0
    sources_succeeded: int = 0
    sources_failed: int = 0
    reports_scraped: int = 0
    reports_filtered: int = 0
    reports_processed: int = 0
    topics_detected: int = 0
    topics_new: int = 0
    topics_updated: int = 0

    error_summary: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "status": self.status.value,
            "sources_requested": self.sources_requested,
            "sources_succeeded": self.sources_succeeded,
            "sources_failed": self.sources_failed,
            "reports_scraped": self.reports_scraped,
            "reports_filtered": self.reports_filtered,
            "reports_processed": self.reports_processed,
            "topics_detected": self.topics_detected,
            "topics_new": self.topics_new,
            "topics_updated": self.topics_updated,
            "error_summary": self.error_summary,
        }


@dataclass
class SourceTopicCache:
    """Denormalized snapshot of topics per source (materialized view)."""
    source_id: str
    topic_id: int
    topic_name: str
    topic_category: str
    topic_status: TrendStatus
    trend_score: float = 0.0
    last_detected: Optional[str] = None
    detection_count: int = 0


@dataclass
class TopicTrend:
    """Time-series aggregation bucket for a topic."""
    id: Optional[int] = None
    topic_id: int = 0
    bucket_type: str = "week"        # 'week' or 'month'
    bucket_start: str = ""           # ISO date: '2026-06-30'
    detection_count: int = 0
    source_count: int = 0
    score: float = 0.0


@dataclass
class KeywordAlias:
    """Maps keyword variations to canonical topics."""
    id: Optional[int] = None
    alias: str = ""                  # Raw keyword (lowercase)
    canonical_topic_id: Optional[int] = None
    category: str = ""


# ═══════════════════════════════════════════════════════════════════════════════
# View Models (read-only results from SQL views)
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class HotTopic:
    """Row from vw_hot_topics: trending/established topics with source list."""
    topic_id: int
    display_name: str
    category: str
    trend_status: str
    trend_score: float
    source_count: int
    detection_count: int
    first_detected_at: Optional[str]
    last_detected_at: Optional[str]
    sources: str                     # Comma-separated source IDs
    active_sources: int


@dataclass
class PriorityTopic:
    """Row from vw_priority_topics: ranked for report generation."""
    topic_id: int
    display_name: str
    category: str
    trend_status: str
    trend_score: float
    source_count: int
    detection_count: int
    last_detected_at: Optional[str]
    days_since_last: Optional[float]
    priority: Priority


@dataclass
class TrendMomentum:
    """Row from vw_trend_momentum: rolling time-series."""
    display_name: str
    category: str
    bucket_start: str
    detection_count: int
    source_count: int
    score: float
    rolling_4w_detections: int


# ═══════════════════════════════════════════════════════════════════════════════
# Aggregation results
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class RunSummary:
    """Aggregated summary for one run — feeds the trend pipeline output."""
    run: Run
    topics: list[Topic] = field(default_factory=list)
    hot_topics: list[HotTopic] = field(default_factory=list)
    priority_topics: list[PriorityTopic] = field(default_factory=list)
    new_topics: list[Topic] = field(default_factory=list)  # First-time detections this run
    momentum: list[TrendMomentum] = field(default_factory=list)


@dataclass
class SourceReport:
    """Aggregated trend report for a single source."""
    source_id: str
    source_name: str
    topic_count: int
    trending_count: int
    emerging_count: int
    top_topics: list[Topic] = field(default_factory=list)