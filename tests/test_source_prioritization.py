#!/usr/bin/env python3
"""
Test suite for source prioritization by user interests.

Validates priorizarFontes: prioritize_sources_by_interests() on PrioritizationEngine.

Usage:
    cd /opt/data/trend-report-stay-ahead
    python tests/test_source_prioritization.py
"""

import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from my_actor.scrapers.base import TrendReport
from my_actor.pipeline.topic_classifier import ClassificationPipeline
from my_actor.pipeline.models import RunStatus


# ═══════════════════════════════════════════════════════════════════════════════
# Helper: build a test DB with known data
# ═══════════════════════════════════════════════════════════════════════════════

def _build_test_pipeline() -> ClassificationPipeline:
    """Create a ClassificationPipeline with a temp DB and seeded data."""
    db_path = tempfile.mktemp(suffix=".db")
    pipeline = ClassificationPipeline(db_path=db_path)
    pipeline.open()

    # Seed sources
    sources = [
        ("unesco", "UNESCO", "https://unesco.org", "business", "en"),
        ("vml", "VML Future 100", "https://vml.com", "marketing", "pt"),
        ("mintel", "Mintel", "https://mintel.com", "marketing", "pt"),
        ("abes", "ABES", "https://abes.org.br", "technology", "pt"),
        ("globo_ads", "Globo Ads", "https://globoads.globo.com", "media", "pt"),
    ]
    for sid, name, url, cat, lang in sources:
        pipeline.tracker.conn.execute(
            "INSERT OR IGNORE INTO source (id, name, url, category, language) VALUES (?, ?, ?, ?, ?)",
            (sid, name, url, cat, lang),
        )

    # Seed topics with varied categories
    topics = [
        ("artificial intelligence", "Artificial Intelligence", "technology"),
        ("machine learning", "Machine Learning", "technology"),
        ("sustainable design", "Sustainable Design", "design"),
        ("generative ai", "Generative AI", "technology"),
        ("social commerce", "Social Commerce", "marketing"),
        ("hybrid work", "Hybrid Work", "business"),
        ("esg", "ESG", "business"),
        ("streaming", "Streaming", "entertainment"),
        ("short-form content", "Short-Form Content", "media"),
        ("inclusive design", "Inclusive Design", "design"),
    ]
    topic_ids = {}
    for name, display, cat in topics:
        cur = pipeline.tracker.conn.execute(
            "INSERT INTO topic (name, display_name, category, source_count, run_count, detection_count, trend_score, trend_status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (name, display, cat, 1, 1, 5, 0.7, "trending"),
        )
        topic_ids[name] = cur.lastrowid

    # Seed detections — topics per source
    detections = [
        # UNESCO: AI-heavy source (technology focused)
        ("artificial intelligence", "unesco", 8, 0.85),
        ("machine learning", "unesco", 5, 0.70),
        ("generative ai", "unesco", 6, 0.80),
        ("hybrid work", "unesco", 2, 0.40),
        # VML: marketing/design focused
        ("social commerce", "vml", 7, 0.75),
        ("sustainable design", "vml", 4, 0.65),
        ("short-form content", "vml", 3, 0.50),
        # Mintel: marketing + ESG
        ("social commerce", "mintel", 5, 0.60),
        ("esg", "mintel", 6, 0.70),
        ("sustainable design", "mintel", 3, 0.55),
        # ABES: pure technology
        ("artificial intelligence", "abes", 7, 0.80),
        ("machine learning", "abes", 4, 0.65),
        ("generative ai", "abes", 5, 0.75),
        # Globo Ads: media/entertainment
        ("streaming", "globo_ads", 6, 0.70),
        ("short-form content", "globo_ads", 4, 0.60),
        ("inclusive design", "globo_ads", 2, 0.35),
    ]

    run_id = "test-run-001"
    for topic_name, source_id, freq, rel in detections:
        tid = topic_ids[topic_name]
        pipeline.tracker.conn.execute(
            "INSERT INTO topic_detection (topic_id, source_id, run_id, report_title, report_url, matched_keyword, frequency, relevance) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, source_id, run_id, f"Test: {topic_name}", f"https://example.com/{source_id}/{topic_name}",
             topic_name, freq, rel),
        )

    # Also create a run record
    pipeline.tracker.conn.execute(
        "INSERT INTO run (id, started_at, status) VALUES (?, datetime('now'), 'completed')",
        (run_id,),
    )

    # Refresh the cache (simulate finalize_run without the full status updates)
    pipeline.tracker._refresh_source_topic_cache()

    pipeline.tracker.conn.commit()
    return pipeline


# ═══════════════════════════════════════════════════════════════════════════════
# Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestSourcePrioritization:
    """Test prioritize_sources_by_interests on PrioritizationEngine."""

    def setup_method(self):
        self.pipeline = _build_test_pipeline()
        self.engine = self.pipeline.engine

    def teardown_method(self):
        self.pipeline.close()

    def test_single_interest_ai_ranks_unesco_and_abes_top(self):
        """UNESCO and ABES should rank highest for 'artificial intelligence'."""
        result = self.engine.prioritize_sources_by_interests(
            ["artificial intelligence"]
        )
        top_ids = [r["source_id"] for r in result if r["match_score"] > 0]

        # UNESCO and ABES both have AI topics
        assert "unesco" in top_ids
        assert "abes" in top_ids
        # First two should be UNESCO or ABES (both AI-heavy)
        assert result[0]["source_id"] in ("unesco", "abes")
        assert result[1]["source_id"] in ("unesco", "abes")

        # Verify match details
        for r in result:
            if r["source_id"] == "unesco":
                assert r["matched_count"] >= 1
                assert "Artificial Intelligence" in r["matched_topics"]
            if r["source_id"] == "abes":
                assert r["matched_count"] >= 1
                assert "Artificial Intelligence" in r["matched_topics"]

    def test_multiple_interests_technology(self):
        """Multiple tech interests should weight UNESCO+ABES highest."""
        result = self.engine.prioritize_sources_by_interests(
            ["artificial intelligence", "machine learning", "generative ai"]
        )
        # Both UNESCO and ABES have all 3 topics
        top = result[0]
        assert top["source_id"] in ("unesco", "abes")
        assert top["matched_count"] >= 2  # Should match multiple topics

    def test_design_interest_ranks_vml_and_mintel(self):
        """'sustainable design' should put VML and Mintel at top."""
        result = self.engine.prioritize_sources_by_interests(
            ["sustainable design"]
        )
        matching_ids = {r["source_id"] for r in result if r["match_score"] > 0}
        assert "vml" in matching_ids
        assert "mintel" in matching_ids
        # UNESCO has no design topics
        unesco = next(r for r in result if r["source_id"] == "unesco")
        assert unesco["match_score"] == 0.0

    def test_esg_interest_only_mintel_matches(self):
        """ESG should only match Mintel."""
        result = self.engine.prioritize_sources_by_interests(["esg"])
        matching = [r for r in result if r["match_score"] > 0]
        assert len(matching) == 1
        assert matching[0]["source_id"] == "mintel"
        assert "Esg" in matching[0]["matched_topics"] or "ESG" in matching[0]["matched_topics"]

    def test_no_match_source_returns_zero_score(self):
        """Sources with no match should appear with score=0."""
        result = self.engine.prioritize_sources_by_interests(
            ["quantum computing"]
        )
        # All sources should have match_score = 0
        for r in result:
            assert r["match_score"] == 0.0
            assert r["matched_count"] == 0
            assert r["matched_topics"] == []

    def test_empty_interests_returns_all_sources_zero_scored(self):
        """Empty interests list should return all sources with zero scores."""
        result = self.engine.prioritize_sources_by_interests([])
        assert len(result) >= 5
        for r in result:
            assert r["match_score"] == 0.0
            assert r["matched_count"] == 0

    def test_result_structure(self):
        """Verify each result dict has all expected keys."""
        result = self.engine.prioritize_sources_by_interests(["ai"])
        for r in result:
            assert "source_id" in r
            assert "source_name" in r
            assert "match_score" in r
            assert "matched_topics" in r
            assert isinstance(r["matched_topics"], list)
            assert "matched_count" in r
            assert isinstance(r["matched_count"], int)
            assert "total_topics" in r
            assert isinstance(r["total_topics"], int)
            assert "top_match" in r
            assert "top_match_score" in r

    def test_ordering_by_score(self):
        """Results must be ordered by match_score descending."""
        result = self.engine.prioritize_sources_by_interests(
            ["artificial intelligence", "social commerce"]
        )
        scores = [r["match_score"] for r in result]
        assert scores == sorted(scores, reverse=True), f"Scores not descending: {scores}"

    def test_partial_match_multi_word(self):
        """Partial word matches for multi-word interests should work."""
        result = self.engine.prioritize_sources_by_interests(
            ["artificial intelligence technology"]
        )
        # Should match sources that have 'artificial intelligence' (partial match)
        matching_ids = {r["source_id"] for r in result if r["match_score"] > 0}
        assert "unesco" in matching_ids or "abes" in matching_ids

    def test_case_insensitive(self):
        """Interest matching should be case-insensitive."""
        result_lower = self.engine.prioritize_sources_by_interests(
            ["artificial intelligence"]
        )
        result_upper = self.engine.prioritize_sources_by_interests(
            ["ARTIFICIAL INTELLIGENCE"]
        )
        assert result_lower[0]["source_id"] == result_upper[0]["source_id"]

    def test_accented_pt_keywords(self):
        """Portuguese keywords with accents should work (normalized)."""
        # Add a PT topic to the DB
        self.pipeline.tracker.conn.execute(
            "INSERT INTO topic (name, display_name, category, source_count, run_count, detection_count, trend_score, trend_status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("inteligencia artificial", "Inteligência Artificial", "technology", 1, 1, 3, 0.6, "trending"),
        )
        self.pipeline.tracker._refresh_source_topic_cache()

        # Search for accented version
        result = self.engine.prioritize_sources_by_interests(
            ["inteligência artificial"]
        )
        # The normalized version should match
        matching = [r for r in result if r["match_score"] > 0]
        assert len(matching) > 0

    def test_multiple_sources_same_match_score_stable_order(self):
        """When all match_score=0, ordering is stable by source_name."""
        result = self.engine.prioritize_sources_by_interests(
            ["nonexistent topic"]
        )
        names = [r["source_name"] for r in result]
        assert names == sorted(names), f"Names not sorted: {names}"

    def test_marketing_interest_ranks_vml_and_mintel(self):
        """'social commerce' should match both VML and Mintel."""
        result = self.engine.prioritize_sources_by_interests(
            ["social commerce"]
        )
        matching = [r for r in result if r["match_score"] > 0]
        # Both VML and Mintel have "social commerce" as a tracked topic
        assert len(matching) >= 2
        matching_ids = {r["source_id"] for r in matching}
        assert "vml" in matching_ids
        assert "mintel" in matching_ids
        # Both should have social commerce in matched topics
        for r in matching:
            assert "Social Commerce" in r["matched_topics"]

    def test_multiple_detection_rows_gives_higher_score(self):
        """A source with more detection rows for a topic ranks higher."""
        pipeline = _build_test_pipeline()

        # Add additional detection rows for VML's "social commerce"
        vml_social_id = pipeline.tracker.conn.execute(
            "SELECT id FROM topic WHERE name = ?", ("social commerce",)
        ).fetchone()["id"]

        # Insert 3 more detection rows for VML
        for i in range(3):
            pipeline.tracker.conn.execute(
                "INSERT INTO topic_detection "
                "(topic_id, source_id, run_id, report_title, report_url, matched_keyword, frequency, relevance) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (vml_social_id, "vml", f"run-extra-{i}", f"Extra {i}", f"https://ex.com/{i}",
                 "social commerce", 3, 0.5),
            )

        pipeline.tracker._refresh_source_topic_cache()

        result = pipeline.engine.prioritize_sources_by_interests(["social commerce"])
        matching = [r for r in result if r["match_score"] > 0]
        # VML should rank above Mintel now (more detection rows = higher detection_count)
        assert matching[0]["source_id"] == "vml", \
            f"Expected VML first with more detection rows, got {matching[0]['source_id']}"
        # VML should have higher match_score
        vml = next(r for r in result if r["source_id"] == "vml")
        mintel = next(r for r in result if r["source_id"] == "mintel")
        assert vml["match_score"] > mintel["match_score"], \
            f"VML score {vml['match_score']} should be > Mintel score {mintel['match_score']}"

        pipeline.close()


# ═══════════════════════════════════════════════════════════════════════════════
# Integration test: full pipeline with real classification
# ═══════════════════════════════════════════════════════════════════════════════

class TestIntegrationWithPipeline:
    """End-to-end: classify reports → track → prioritize sources by interests."""

    def setup_method(self):
        self.pipeline = _build_test_pipeline()
        self.engine = self.pipeline.engine

    def teardown_method(self):
        self.pipeline.close()

    def test_pipeline_integration_prioritize_after_classification(self):
        """After classification and tracking, source prioritization works."""
        # Given a populated pipeline (from _build_test_pipeline)
        # When we query prioritize_sources_by_interests
        result = self.engine.prioritize_sources_by_interests(
            ["artificial intelligence", "generative ai"]
        )

        # Then UNESCO and ABES should be top (both have AI + GenAI)
        assert result[0]["source_id"] in ("unesco", "abes")
        assert result[0]["match_score"] > 0

        # Globo Ads should have no AI match
        globo = next(r for r in result if r["source_id"] == "globo_ads")
        assert globo["match_score"] == 0.0

    def test_all_sources_returned_even_without_match(self):
        """All 5 sources should appear in result, even unmatched ones."""
        result = self.engine.prioritize_sources_by_interests(["esg"])
        source_ids = {r["source_id"] for r in result}
        expected = {"unesco", "vml", "mintel", "abes", "globo_ads"}
        assert source_ids == expected, f"Missing sources: {expected - source_ids}"

    def test_source_without_topics_still_appears(self):
        """A source with no topic rows should still be included with score 0."""
        # Add a source with no topics
        self.pipeline.tracker.conn.execute(
            "INSERT OR IGNORE INTO source (id, name, url, category, language) VALUES (?, ?, ?, ?, ?)",
            ("empty_source", "Empty Source", "https://empty.com", "general", "en"),
        )
        result = self.engine.prioritize_sources_by_interests(["ai"])
        empty = next(r for r in result if r["source_id"] == "empty_source")
        assert empty["match_score"] == 0.0
        assert empty["total_topics"] == 0
        assert empty["matched_count"] == 0


# ═══════════════════════════════════════════════════════════════════════════════
# Runner
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import traceback

    all_tests = TestSourcePrioritization()
    all_tests.setup_method()

    test_methods = [
        m for m in dir(TestSourcePrioritization)
        if m.startswith("test_") and callable(getattr(TestSourcePrioritization, m))
    ]

    passed = 0
    failed = 0

    for method_name in test_methods:
        try:
            method = getattr(all_tests, method_name)
            # Rebuild DB for each test
            all_tests.teardown_method()
            all_tests = TestSourcePrioritization()
            all_tests.setup_method()
            getattr(all_tests, method_name)()
            print(f"  ✓ {method_name}")
            passed += 1
        except Exception:
            print(f"  ✗ {method_name}")
            traceback.print_exc()
            failed += 1

    all_tests.teardown_method()

    # Integration tests
    int_tests = TestIntegrationWithPipeline()
    int_methods = [
        m for m in dir(TestIntegrationWithPipeline)
        if m.startswith("test_") and callable(getattr(TestIntegrationWithPipeline, m))
    ]

    for method_name in int_methods:
        try:
            int_tests = TestIntegrationWithPipeline()
            int_tests.setup_method()
            getattr(int_tests, method_name)()
            print(f"  ✓ {method_name}")
            passed += 1
        except Exception:
            print(f"  ✗ {method_name}")
            traceback.print_exc()
            failed += 1
        finally:
            try:
                int_tests.teardown_method()
            except Exception:
                pass

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed, {passed + failed} total")
    print(f"{'='*60}")

    sys.exit(0 if failed == 0 else 1)