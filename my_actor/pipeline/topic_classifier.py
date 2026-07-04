"""
Topic Classifier — NLP pipeline for extracting topics from TrendReport content.

This module is the classification engine that bridges the scraping output
and the persistence layer. It takes raw TrendReport objects and:

  1. Extracts keywords via pattern matching against DEFAULT_KEYWORDS
  2. Performs multi-word phrase extraction (bigrams/trigrams)
  3. Handles PT/EN cross-referencing and normalization
  4. Computes relevance scores based on position, frequency, and context
  5. Extracts contextual snippets around matched topics
  6. Infers categories from keyword category maps

Design:
  - Pure Python, zero external NLP dependencies (runs in Apify container)
  - Configurable thresholds for sensitivity
  - Incrementally processable (one report at a time or batch)
  - Outputs enriched TrendReport with keywords_found + metadata

Usage:
    classifier = TopicClassifier()
    enriched = classifier.classify_report(report)
    # report.keywords_found is now populated
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from my_actor.config import DEFAULT_KEYWORDS


# ═══════════════════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════════════════

# Minimum keyword length (characters)
MIN_KEYWORD_LENGTH = 2

# Minimum frequency for a keyword to be considered "found"
MIN_FREQUENCY = 1

# Max context snippet characters
SNIPPET_CHARS = 200

# Weight multipliers for relevance scoring
WEIGHT_TITLE = 1.5       # Keywords in the title are more relevant
WEIGHT_SUMMARY = 1.2     # Keywords in the summary
WEIGHT_BODY = 1.0        # Keywords in raw_text / pdf_text
WEIGHT_FREQ_LOG = 0.5    # Log-scale frequency boost

# Characters to strip before keyword matching
NORMALIZE_RE = re.compile(r'[^\w\s-]', re.UNICODE)

# Word boundary pattern for exact keyword matching
def _word_boundary_pattern(keyword: str) -> re.Pattern:
    """Build a word-boundary regex for a keyword, handling multi-word phrases."""
    escaped = re.escape(keyword)
    return re.compile(r'\b' + escaped + r'\b', re.IGNORECASE)


# ═══════════════════════════════════════════════════════════════════════════════
# Data structures
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class TopicMatch:
    """A single keyword match found in report text."""
    keyword: str                 # The matched keyword (normalized, lowercase)
    display_keyword: str         # Original keyword for display
    category: str                # Category from keyword map
    frequency: int = 0           # How many times it appears
    positions: list[str] = field(default_factory=list)  # Where found: title/summary/body/pdf
    context_snippet: str = ""    # Surrounding text excerpt
    relevance: float = 0.0       # Local relevance score (0.0–1.0)


@dataclass
class ClassificationResult:
    """Full classification output for a single report."""
    report_title: str
    source_name: str
    matches: list[TopicMatch] = field(default_factory=list)
    keyword_count: int = 0
    top_keywords: list[str] = field(default_factory=list)
    inferred_categories: list[str] = field(default_factory=list)


# ═══════════════════════════════════════════════════════════════════════════════
# Topic Classifier
# ═══════════════════════════════════════════════════════════════════════════════

class TopicClassifier:
    """
    NLP pipeline for topic extraction from TrendReport content.

    Features:
      - Keyword matching (single + multi-word) against DEFAULT_KEYWORDS
      - Bigram/trigram phrase extraction from report summaries
      - PT/EN keyword normalization
      - Relevance scoring (position-weighted frequency)
      - Context snippet extraction
      - Category inference from matched keywords

    The classifier is stateless and can process reports in any order.
    Keyword maps can be extended via custom_keywords.
    """

    def __init__(
        self,
        custom_keywords: dict[str, list[str]] | None = None,
        min_frequency: int = MIN_FREQUENCY,
        min_keyword_length: int = MIN_KEYWORD_LENGTH,
    ):
        """
        Args:
            custom_keywords: Additional keyword dictionaries (category → [keywords]).
            min_frequency: Minimum occurrences for a keyword to be included.
            min_keyword_length: Minimum keyword character length.
        """
        self.min_frequency = min_frequency
        self.min_keyword_length = min_keyword_length

        # Build flattened keyword index: {normalized_keyword: category}
        self._keyword_index: dict[str, str] = {}
        self._build_keyword_index(DEFAULT_KEYWORDS)
        if custom_keywords:
            self._build_keyword_index(custom_keywords)

        # Pre-compile regexes for all keywords (word-boundary matching)
        self._keyword_patterns: dict[str, re.Pattern] = {}
        for kw in self._keyword_index:
            if len(kw) >= min_keyword_length:
                self._keyword_patterns[kw] = _word_boundary_pattern(kw)

    def _build_keyword_index(self, keyword_dict: dict[str, list[str]]) -> None:
        """Build flattened {keyword: category} index, normalizing all keywords."""
        for category, words in keyword_dict.items():
            for w in words:
                normalized = self._normalize(w)
                if len(normalized) >= self.min_keyword_length:
                    if normalized not in self._keyword_index:
                        self._keyword_index[normalized] = category

    @staticmethod
    def _normalize(text: str) -> str:
        """Normalize text for comparison: lowercase, strip punctuation, collapse whitespace."""
        text = NORMALIZE_RE.sub('', text)
        return ' '.join(text.lower().split()).strip()

    # ── Public API ──────────────────────────────────────────────────────────────

    def classify_report(
        self,
        report: 'TrendReport',  # type: ignore
        source_id: str = "",
    ) -> ClassificationResult:
        """
        Extract topics from a single TrendReport.

        Populates report.keywords_found and returns a ClassificationResult
        with detailed match information for downstream persistence.

        Args:
            report: A TrendReport from any scraper.
            source_id: Optional source slug for attribution.

        Returns:
            ClassificationResult with all matches, frequencies, and categories.
        """
        # Build the searchable text corpus with position labels
        text_corpus = self._build_text_corpus(report)

        # Extract keyword matches
        matches = self._extract_keywords(text_corpus)

        # Extract multi-word phrases (bigrams/trigrams from summary/title)
        phrase_matches = self._extract_phrases(text_corpus)
        matches.extend(phrase_matches)

        # Deduplicate by keyword (keep highest frequency)
        matches = self._deduplicate_matches(matches)

        # Compute relevance scores
        for m in matches:
            m.relevance = self._compute_relevance(m, text_corpus)

        # Filter by min frequency
        matches = [m for m in matches if m.frequency >= self.min_frequency]

        # Sort by relevance
        matches.sort(key=lambda m: m.relevance, reverse=True)

        # Populate report keywords
        report.keywords_found = [m.keyword for m in matches]

        # Build result
        keywords = [m.keyword for m in matches]
        categories = list(set(m.category for m in matches))

        return ClassificationResult(
            report_title=report.report_title,
            source_name=getattr(report, 'source_name', source_id),
            matches=matches,
            keyword_count=len(matches),
            top_keywords=keywords[:10],
            inferred_categories=categories,
        )

    def classify_reports(
        self,
        reports: list['TrendReport'],  # type: ignore
        source_id: str = "",
    ) -> list[ClassificationResult]:
        """
        Classify a batch of reports from a single source.

        Args:
            reports: List of TrendReport objects.
            source_id: Source slug for all reports.

        Returns:
            List of ClassificationResult, one per report.
        """
        results = []
        for report in reports:
            result = self.classify_report(report, source_id)
            results.append(result)
        return results

    def get_keyword_categories(self) -> dict[str, str]:
        """Return the full keyword→category index for external use."""
        return dict(self._keyword_index)

    # ── Internal: Text Corpus ───────────────────────────────────────────────────

    @staticmethod
    def _build_text_corpus(report: 'TrendReport') -> dict:  # type: ignore
        """
        Build a labeled text corpus from all report text fields.

        Returns a dict with keys 'title', 'summary', 'body', 'pdf', 'full'
        each containing the normalized text from that section.
        """
        title = TopicClassifier._normalize(report.report_title or "")
        summary = TopicClassifier._normalize(report.summary or "")
        body = TopicClassifier._normalize(report.raw_text or "")
        pdf = TopicClassifier._normalize(getattr(report, 'pdf_text', '') or "")

        full = " ".join(filter(None, [title, summary, body, pdf]))

        return {
            "title": title,
            "summary": summary,
            "body": body,
            "pdf": pdf,
            "full": full,
        }

    # ── Internal: Keyword Extraction ────────────────────────────────────────────

    def _extract_keywords(self, corpus: dict) -> list[TopicMatch]:
        """
        Scan all text sections for keyword matches.

        For each keyword in the index, search all text sections and record
        frequencies, positions, and context snippets.
        """
        matches: list[TopicMatch] = []

        for keyword, category in self._keyword_index.items():
            pattern = self._keyword_patterns.get(keyword)
            if pattern is None:
                continue

            total_freq = 0
            positions: list[str] = []
            all_snippets: list[str] = []

            for section_name in ("title", "summary", "body", "pdf"):
                text = corpus.get(section_name, "")
                if not text:
                    continue

                found = pattern.findall(text)
                count = len(found)
                if count > 0:
                    total_freq += count
                    positions.append(section_name)

                    # Extract context snippet from first match
                    if not all_snippets:
                        snippet = self._extract_snippet(text, keyword)
                        if snippet:
                            all_snippets.append(snippet)

            if total_freq > 0:
                # Get display name from keyword list
                display = self._find_display_keyword(keyword)

                matches.append(TopicMatch(
                    keyword=keyword,
                    display_keyword=display,
                    category=category,
                    frequency=total_freq,
                    positions=positions,
                    context_snippet=all_snippets[0] if all_snippets else "",
                ))

        return matches

    def _find_display_keyword(self, normalized: str) -> str:
        """Find the original display form of a keyword from DEFAULT_KEYWORDS."""
        for cat, words in DEFAULT_KEYWORDS.items():
            for w in words:
                if self._normalize(w) == normalized:
                    return w
        return normalized.title()

    # ── Internal: Phrase Extraction ─────────────────────────────────────────────

    def _extract_phrases(self, corpus: dict) -> list[TopicMatch]:
        """
        Extract significant bigrams and trigrams from title and summary.

        This catches multi-word concepts that aren't in the keyword index,
        e.g. "circular economy", "subscription model", "digital transformation"
        that may appear as natural phrases in report content.
        """
        # Focus on title and summary for high-signal phrases
        text = " ".join(filter(None, [
            corpus.get("title", ""),
            corpus.get("summary", ""),
        ]))

        if not text:
            return []

        words = text.split()
        if len(words) < 2:
            return []

        matches: list[TopicMatch] = []

        # Known high-value patterns to catch (domain-specific phrases)
        # These are common in trend reports and map to our categories
        domain_patterns: list[tuple[str, str, str]] = [
            # (regex pattern, category, display name)
            (r'\b(?:intelig[êe]ncia\s+artificial|artificial\s+intelligence)\b', 'technology', 'Artificial Intelligence'),
            (r'\b(?:generative\s+ai|ia\s+generativa|ia\s+gerativa|gen\s*ai)\b', 'technology', 'Generative AI'),
            (r'\b(?:machine\s+learning|aprendizado\s+de\s+m[áa]quina)\b', 'technology', 'Machine Learning'),
            (r'\b(?:future\s+of\s+work|futuro\s+do\s+trabalho)\b', 'business', 'Future of Work'),
            (r'\b(?:circular\s+economy|economia\s+circular)\b', 'business', 'Circular Economy'),
            (r'\b(?:subscription\s+economy|economia\s+de\s+assinatura)\b', 'business', 'Subscription Economy'),
            (r'\b(?:sustainable\s+design|design\s+sustent[áa]vel)\b', 'design', 'Sustainable Design'),
            (r'\b(?:inclusive\s+design|design\s+inclusivo)\b', 'design', 'Inclusive Design'),
            (r'\b(?:retail\s+media|m[íi]dia\s+retail)\b', 'media', 'Retail Media'),
            (r'\b(?:social\s+commerce)\b', 'marketing', 'Social Commerce'),
            (r'\b(?:creator\s+economy|economia\s+criadora)\b', 'marketing', 'Creator Economy'),
            (r'\b(?:hybrid\s+work|trabalho\s+h[íi]brido)\b', 'business', 'Hybrid Work'),
            (r'\b(?:employee\s+experience|experi[êe]ncia\s+do\s+colaborador)\b', 'business', 'Employee Experience'),
            (r'\b(?:digital\s+transformation|transforma[çc][ãa]o\s+digital)\b', 'technology', 'Digital Transformation'),
            (r'\b(?:supply\s+chain|cadeia\s+de\s+suprimentos)\b', 'business', 'Supply Chain'),
            (r'\b(?:quantum\s+computing|computa[çc][ãa]o\s+qu[âa]ntica)\b', 'technology', 'Quantum Computing'),
            (r'\b(?:spatial\s+computing|computa[çc][ãa]o\s+espacial)\b', 'technology', 'Spatial Computing'),
            (r'\b(?:design\s+system)\b', 'design', 'Design System'),
            (r'\b(?:immersive\s+experience|experi[êe]ncia\s+imersiva)\b', 'entertainment', 'Immersive Experience'),
            (r'\b(?:short[\s-]form\s+(?:video|content)|v[íi]deos?\s+curtos?|conte[úu]do\s+curto)\b', 'media', 'Short-Form Content'),
        ]

        seen_keywords = set()
        for pattern_str, category, display_name in domain_patterns:
            pattern = re.compile(pattern_str, re.IGNORECASE)
            found = pattern.findall(text)
            if found:
                keyword = self._normalize(display_name)
                if keyword not in seen_keywords and keyword not in self._keyword_index:
                    seen_keywords.add(keyword)
                    count = len(found)
                    snippet = self._extract_snippet(text, display_name)
                    matches.append(TopicMatch(
                        keyword=keyword,
                        display_keyword=display_name,
                        category=category,
                        frequency=count,
                        positions=["summary"] if corpus.get("summary") else ["title"],
                        context_snippet=snippet,
                    ))

        return matches

    # ── Internal: Relevance Scoring ─────────────────────────────────────────────

    def _compute_relevance(self, match: TopicMatch, corpus: dict) -> float:
        """
        Compute a 0.0–1.0 relevance score for a keyword match.

        Factors:
          - Position: title (+0.2) > summary (+0.15) > body (+0.1) > pdf (+0.05)
          - Frequency: log-scale boost (capped at 1.0)
          - Multi-position: appearing in multiple sections adds a bonus
        """
        score = 0.0

        # Position weights
        if "title" in match.positions:
            score += 0.3
        if "summary" in match.positions:
            score += 0.2
        if "body" in match.positions:
            score += 0.15
        if "pdf" in match.positions:
            score += 0.1

        # Frequency boost (log scale to avoid linear over-weighting)
        freq_boost = min(1.0, (match.frequency ** 0.5) / 5) * 0.4
        score += freq_boost

        # Multi-position bonus
        if len(match.positions) >= 3:
            score += 0.1
        elif len(match.positions) >= 2:
            score += 0.05

        # Cap at 1.0
        return round(min(1.0, score), 3)

    # ── Internal: Snippet Extraction ────────────────────────────────────────────

    @staticmethod
    def _extract_snippet(text: str, keyword: str, context_chars: int = SNIPPET_CHARS) -> str:
        """
        Extract a context window around a keyword match in text.

        Tries to align to sentence boundaries for readability.
        Falls back to summary text if the keyword isn't found.
        """
        normalized_text = TopicClassifier._normalize(text)
        normalized_kw = TopicClassifier._normalize(keyword)

        idx = normalized_text.find(normalized_kw)
        if idx < 0:
            return text[:context_chars]

        half = context_chars // 2
        start = max(0, idx - half)
        end = min(len(text), idx + len(keyword) + half)

        snippet = text[start:end].strip()

        # Try to align to sentence boundaries
        if start > 0 and ". " in snippet[:60]:
            parts = snippet.split(". ", 1)
            if len(parts) > 1:
                snippet = parts[-1]
        if end < len(text) and ". " in snippet[-60:]:
            parts = snippet.rsplit(". ", 1)
            if len(parts) > 1:
                snippet = parts[0] + "."

        return snippet[:context_chars].strip()

    # ── Internal: Deduplication ─────────────────────────────────────────────────

    def _deduplicate_matches(self, matches: list[TopicMatch]) -> list[TopicMatch]:
        """
        Merge duplicate matches for the same keyword (e.g., from keyword index
        and phrase extraction). Keeps the entry with the highest frequency.
        """
        merged: dict[str, TopicMatch] = {}
        for m in matches:
            if m.keyword in merged:
                existing = merged[m.keyword]
                existing.frequency = max(existing.frequency, m.frequency)
                existing.positions = list(set(existing.positions + m.positions))
                if m.context_snippet and not existing.context_snippet:
                    existing.context_snippet = m.context_snippet
            else:
                merged[m.keyword] = m
        return list(merged.values())


# ═══════════════════════════════════════════════════════════════════════════════
# Classification Pipeline (orchestrates classifier + tracker)
# ═══════════════════════════════════════════════════════════════════════════════

class ClassificationPipeline:
    """
    High-level pipeline that orchestrates topic classification and persistence.

    Usage in main.py:
        pipeline = ClassificationPipeline(db_path="./data/trends.db")
        pipeline.start_run(run_id, len(sources))

        for source_id, reports in scraped_data:
            pipeline.process_source(source_id, reports, run_id)

        summary = pipeline.finish_run(run_id)
    """

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self.classifier = TopicClassifier()
        self.tracker = None  # type: ignore
        self.engine = None   # type: ignore

        # Lazy imports to avoid circular deps
        from my_actor.pipeline.topic_tracker import TopicTracker, PrioritizationEngine
        self._TrackerClass = TopicTracker
        self._EngineClass = PrioritizationEngine

    def open(self) -> None:
        """Open database and initialize tracker."""
        self.tracker = self._TrackerClass(self.db_path)
        self.tracker.open()
        self.engine = self._EngineClass(self.tracker)

    def close(self) -> None:
        """Close database connection."""
        if self.tracker:
            self.tracker.close()

    def start_run(self, run_id: str, sources_requested: int = 0) -> None:
        """Begin a new scraping + classification run."""
        if not self.tracker:
            self.open()
        self.tracker.start_run(run_id, sources_requested=sources_requested)

    def process_source(
        self,
        source_id: str,
        reports: list['TrendReport'],  # type: ignore
        run_id: str,
    ) -> ClassificationResult:
        """
        Process all reports from one source: classify + persist detections.

        Args:
            source_id: Source slug (e.g., 'unesco', 'dni')
            reports: List of TrendReport objects from this source
            run_id: Current run identifier

        Returns:
            Aggregated ClassificationResult for the source.
        """
        all_matches: list[TopicMatch] = []
        report_count = 0

        for report in reports:
            # Classify the report
            result = self.classifier.classify_report(report, source_id)
            all_matches.extend(result.matches)
            report_count += 1

            # Persist detections via tracker
            self.tracker.ingest_report_keywords(
                report=report,
                source_id=source_id,
                run_id=run_id,
            )

        # Update run stats
        self.tracker._run_stats["sources_succeeded"] += 1
        self.tracker._run_stats["reports_scraped"] += report_count
        self.tracker._run_stats["reports_processed"] += report_count

        # Build aggregated result
        keywords = list(set(m.keyword for m in all_matches))
        categories = list(set(m.category for m in all_matches))

        return ClassificationResult(
            report_title=f"Aggregated: {source_id}",
            source_name=source_id,
            matches=all_matches,
            keyword_count=len(keywords),
            top_keywords=keywords[:10],
            inferred_categories=categories,
        )

    def finish_run(self, run_id: str) -> dict:
        """
        Finalize the run: recalculate metrics, update statuses, rank topics.

        Returns a summary dict suitable for logging and JSON output.
        """
        from my_actor.pipeline.models import RunStatus

        self.tracker.finalize_run(run_id, status=RunStatus.COMPLETED)

        # Get ranked outputs
        priority_topics = self.engine.rank_topics(min_score=0.0, max_results=20)
        cross_trends = self.engine.detect_cross_source_trends(min_sources=2)
        source_rankings = self.engine.get_source_rankings()

        run_summary = self.tracker.get_run_summary(run_id)

        return {
            "run_id": run_id,
            "hot_topics_count": len(self.tracker.get_hot_topics()),
            "priority_topics": [
                {
                    "topic": p.display_name,
                    "category": p.category,
                    "status": p.trend_status,
                    "score": p.trend_score,
                    "priority": p.priority.value,
                }
                for p in priority_topics
            ],
            "cross_source_trends": cross_trends,
            "source_rankings": [
                {
                    "source_id": s.source_id,
                    "source_name": s.source_name,
                    "topic_count": s.topic_count,
                    "trending_count": s.trending_count,
                    "emerging_count": s.emerging_count,
                }
                for s in source_rankings
            ],
            "run_stats": run_summary.run.to_dict(),
            "new_topics": [t.display_name for t in run_summary.new_topics],
        }