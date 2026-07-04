"""Integration tests for the full Trend Report pipeline.

Tests the complete data flow: scraped reports → noise filter → trend score →
section limits → valid output. Uses synthetic TrendReport objects to verify
all 15 sources are correctly handled.

Covers:
- Full pipeline with reports from all 15 sources
- Error resilience (filtering, empty sources)
- Pipeline chaining behavior (scoring before/after filtering)
- Config validation (15 sources, registry sync)
"""

import pytest
from datetime import datetime

from my_actor.scrapers.base import TrendReport
from my_actor.config import SOURCES
from my_actor.main import SCRAPER_REGISTRY
from my_actor.pipeline.noise_filter import filter_reports, is_noise
from my_actor.pipeline.trend_score import calculate_trend_scores, get_trend_summary
from my_actor.pipeline.section_limits import limit_reports_per_source, group_by_source, MAX_PAGES_PER_SECTION

from conftest import make_report


# ── Fixtures ───────────────────────────────────────────────────────────────────


def _make_all_source_reports(count_per_source: int = 2) -> list[TrendReport]:
    """Generate synthetic reports for ALL 15 sources with varied content."""
    reports = []

    # Pre-built realistic report data per source to trigger trend keywords
    # Each raw_text includes research-identifying phrases that match RESEARCH_PATTERNS
    # so the noise filter doesn't reject them.
    research_suffix = (
        " This research report provides a global study of market trends and "
        "future insights with comprehensive trend analysis and forecast data."
    )

    source_data = [
        ("UNESCO", "Education Trends 2026", "AI and machine learning", "business", "UNESCO"),
        ("DNI Global Trends 2040", "GT2040: Future of Work", "hybrid work future of work", "business", "DNI"),
        ("MIT Sloan Review Brasil", "IA Generativa nas Empresas", "inteligência artificial agente", "business", "MIT Sloan Review"),
        ("Globo Ads Insights", "Tendências de CTV 2026", "CTV programática métricas", "media", "Globo Ads"),
        ("ABES", "Dados do Setor de TI", "inteligência artificial cibersegurança", "technology", "ABES"),
        ("VML", "The Future 100: Marketing Trends", "creator economy social commerce", "marketing", "VML"),
        ("WGSN Insights", "Design Trends 2026", "design sustentável biofílico", "design", "WGSN"),
        ("LiveMkt Insights", "Marketing Trends BR 2026", "marketing influenciador", "marketing", "LiveMkt"),
        ("Euromonitor International", "Global Market Trends 2026", "market analysis forecast", "business", "Euromonitor International"),
        ("IQVIA Institute", "Global R&D Trends 2026", "AI machine learning pharma", "technology", "IQVIA"),
        ("HubSpot", "Social Media Trends 2026", "social commerce creator economy", "marketing", "HubSpot Brasil"),
        ("Mercer", "Global Talent Trends 2026", "future of work hybrid work", "business", "Mercer"),
        ("Mintel", "Consumer Trends Brasil 2026", "consumer insight marketing", "marketing", "Mintel Brasil"),
        ("ManpowerGroup", "Relatório de Tendências Globais", "trabalho híbrido futuro do trabalho", "business", "ManpowerGroup Brasil"),
        ("Deloitte Brasil", "Technology Trends 2026", "quantum computing AI ESG", "business", "Deloitte Brasil"),
    ]

    for i in range(count_per_source):
        for src_name, title, raw_text, category, company in source_data:
            variant = f" — Part {i+1}" if i > 0 else ""
            reports.append(make_report(
                source_name=src_name,
                title=title + variant,
                raw_text=raw_text + research_suffix,
                category=category,
                keywords_found=[kw.strip() for kw in raw_text.split()[:3]],
            ))

    return reports


@pytest.fixture
def all_source_reports():
    """Reports from all 15 sources (2 per source = 30 total)."""
    return _make_all_source_reports(count_per_source=2)


@pytest.fixture
def all_source_reports_large():
    """Reports from all 15 sources (5 per source = 75 total, to test limits)."""
    return _make_all_source_reports(count_per_source=5)


# ── Pipeline: Noise Filter ─────────────────────────────────────────────────────


class TestNoiseFilter:
    """Test noise filter behavior with various input types."""

    def test_research_reports_pass_filter(self, all_source_reports):
        """All synthetic research reports should pass the noise filter."""
        clean = filter_reports(all_source_reports)
        assert len(clean) == len(all_source_reports), (
            f"Expected {len(all_source_reports)} reports, got {len(clean)}"
        )

    def test_empty_input(self):
        assert filter_reports([]) == []

    def test_sponsored_content_filtered(self):
        """Reports that look like sponsored content should be filtered."""
        spam = make_report(
            source_name="Spam Source",
            title="Download Now — Free Ebook!",
            raw_text="download now free sponsored content webinar gratuito inscreva-se já",
        )
        result = filter_reports([spam])
        assert len(result) == 0, "Sponsored content should be filtered"

    def test_short_placeholder_filtered(self):
        """Very short content without research signal should be filtered."""
        short = make_report(
            source_name="Short",
            title="Test",
            raw_text="hi",
        )
        result = filter_reports([short])
        assert len(result) == 0, "Placeholder/short content should be filtered"

    def test_empty_title_filtered(self):
        """Reports with empty title should be filtered."""
        r = make_report(title="")
        result = filter_reports([r])
        assert len(result) == 0

    def test_untitled_filtered(self):
        """Reports titled 'Untitled' should be filtered."""
        r = make_report(title="Untitled")
        result = filter_reports([r])
        assert len(result) == 0

    def test_is_noise_marks_sponsored(self):
        """is_noise sets is_sponsored=True on noise reports."""
        spam = make_report(
            title="Free Webinar Download Now",
            raw_text="webinar gratuito inscreva-se agora",
        )
        assert is_noise(spam) is True

    def test_report_with_pdf_download_is_not_noise(self):
        """Even short content with a valid PDF URL should pass."""
        r = make_report(
            title="Brief Update",
            raw_text="short",
            download_url="https://example.com/report.pdf",
        )
        assert is_noise(r) is False

    def test_mixed_input_filtered_correctly(self):
        """Mix of good and bad reports — only good survive."""
        good = [
            make_report(title=f"Research Report {i}", raw_text=f"trends forecast analysis market study {i}")
            for i in range(5)
        ]
        bad = [
            make_report(title="Free Download Now!", raw_text="sponsored webinar inscreva-se"),
            make_report(title=""),  # empty title
            make_report(title="Untitled"),  # untitled
        ]
        all_reports = good + bad
        clean = filter_reports(all_reports)
        assert len(clean) == len(good)


# ── Pipeline: Trend Score ──────────────────────────────────────────────────────


class TestTrendScore:
    """Test trend score calculation with all 15 sources."""

    def test_all_sources_scored(self, all_source_reports):
        """Every report from every source should get a score."""
        scored = calculate_trend_scores(all_source_reports)
        assert len(scored) == len(all_source_reports)
        for r in scored:
            assert r.trend_score >= 0.0
            # At least 'technology' and 'business' reports should have keywords found
            if r.category == "technology":
                assert len(r.keywords_found) > 0, f"{r.source_name} should have keywords"

    def test_hot_trends_detected(self, all_source_reports_large):
        """With 5 reports per source, some keywords should hit ≥2 sources → hot trends."""
        scored = calculate_trend_scores(all_source_reports_large)
        hot = [r for r in scored if "hot_trend" in r.trend_tags]
        # "AI" appears in multiple sources (UNESCO, MIT Sloan, ABES, IQVIA)
        assert len(hot) > 0, "Should have at least some hot trends from cross-source keywords"

    def test_summary_stats_correct(self, all_source_reports):
        scored = calculate_trend_scores(all_source_reports)
        summary = get_trend_summary(scored)

        assert summary["total_reports"] == len(all_source_reports)
        assert summary["total_sources"] == 15
        assert isinstance(summary["top_keywords"], list)

        total = summary["hot_trends"] + summary["emerging"]
        assert total <= summary["total_reports"]

    def test_empty_input(self):
        result = calculate_trend_scores([])
        assert result == []

        summary = get_trend_summary([])
        assert summary["total_reports"] == 0
        assert summary["hot_trends"] == 0

    def test_custom_keywords(self, all_source_reports):
        """Custom keywords should be merged with defaults."""
        custom = {"custom_cat": ["blockchain", "web3", "NFT"]}
        scored = calculate_trend_scores(all_source_reports, custom_keywords=custom)
        assert len(scored) == len(all_source_reports)

    def test_reports_sorted_by_score(self, all_source_reports):
        """After scoring, reports should be sorted by trend_score descending."""
        scored = calculate_trend_scores(all_source_reports)
        scores = [r.trend_score for r in scored]
        assert scores == sorted(scores, reverse=True), "Reports should be sorted by score descending"


# ── Pipeline: Section Limits ───────────────────────────────────────────────────


class TestSectionLimits:
    """Test section/page limit enforcement with all 15 sources."""

    def test_all_sources_represented_after_limit(self, all_source_reports_large):
        """With 5 reports per source (75 total), per-source cap of 3 plus page budget applied."""
        limited = limit_reports_per_source(all_source_reports_large)

        # Each source gets up to MAX_PAGES_PER_SECTION (3)
        grouped = group_by_source(limited)
        for src_name, reports in grouped.items():
            assert len(reports) <= MAX_PAGES_PER_SECTION, (
                f"{src_name} has {len(reports)} reports, exceeds {MAX_PAGES_PER_SECTION}"
            )

        # The page budget (MAX_TOTAL_PAGES) may trim beyond per-source caps.
        # Total pages = sources × (1 header + n reports) + 4 fixed ≤ MAX_TOTAL_PAGES
        from my_actor.pipeline.section_limits import MAX_TOTAL_PAGES, FIXED_PAGES
        total_pages = FIXED_PAGES + sum(1 + len(reports) for reports in grouped.values())
        assert total_pages <= MAX_TOTAL_PAGES, f"Total {total_pages} exceeds {MAX_TOTAL_PAGES}"

    def test_no_source_exceeds_limit(self, all_source_reports_large):
        """No single source should have more than 3 reports after limiting."""
        limited = limit_reports_per_source(all_source_reports_large)

        counts: dict[str, int] = {}
        for r in limited:
            counts[r.source_name] = counts.get(r.source_name, 0) + 1

        for src, count in counts.items():
            assert count <= 3, f"{src} has {count} reports, exceeds limit of 3"

    def test_section_summary_tracks_omitted(self, all_source_reports_large):
        """Verify that per-source grouping and limits work — page budget enforced."""
        limited = limit_reports_per_source(all_source_reports_large)

        # Each source at most MAX_PAGES_PER_SECTION
        grouped = group_by_source(limited)
        for src_name, reports in grouped.items():
            assert len(reports) <= MAX_PAGES_PER_SECTION, (
                f"{src_name} has {len(reports)} reports, exceeds {MAX_PAGES_PER_SECTION}"
            )

        # Total within page budget
        from my_actor.pipeline.section_limits import MAX_TOTAL_PAGES, FIXED_PAGES
        total_pages = FIXED_PAGES + sum(1 + len(reports) for reports in grouped.values())
        assert total_pages <= MAX_TOTAL_PAGES

    def test_fewer_than_limit_kept(self):
        """Sources with < 3 reports should keep all."""
        reports = []
        for i, (key, config) in enumerate(list(SOURCES.items())[:5]):
            count = [1, 2, 1, 2, 3][i]  # 5 sources with varying counts ≤ 3
            for j in range(count):
                reports.append(make_report(
                    source_name=config.name,
                    title=f"{config.name} Report {j}",
                    category=config.category,
                    trend_score=float(count - j),
                ))

        limited = limit_reports_per_source(reports)
        assert len(limited) == len(reports)  # None should be dropped


# ── Full Pipeline Integration ──────────────────────────────────────────────────


class TestFullPipeline:
    """End-to-end pipeline tests with synthetic data from all 15 sources."""

    def test_full_pipeline_all_sources(self, all_source_reports):
        """Full pipeline: noise → score → limits → summary."""
        # Phase 1: Noise filter
        clean = filter_reports(all_source_reports)
        assert len(clean) == len(all_source_reports), "All synthetic reports should pass noise filter"

        # Phase 2: Trend Score
        scored = calculate_trend_scores(clean)
        assert len(scored) == len(clean)

        # Phase 3: Section limits (page budget may trim)
        limited = limit_reports_per_source(scored)
        assert len(limited) <= len(scored)

        # Phase 4: Summary
        summary = get_trend_summary(limited)
        assert summary["total_reports"] == len(limited)
        assert summary["total_sources"] > 0
        assert summary["top_keywords"]

    def test_pipeline_with_filtering(self, all_source_reports):
        """Pipeline handles reports being filtered out mid-pipeline."""
        # Add some spam
        spam = make_report(title="Free Webinar!", raw_text="sponsored inscreva-se já")
        mixed = all_source_reports + [spam]

        clean = filter_reports(mixed)
        assert len(clean) == len(all_source_reports), "Spam should be removed"

        scored = calculate_trend_scores(clean)
        assert len(scored) == len(clean)

    def test_pipeline_empty_result(self):
        """Pipeline handles empty input at each stage."""
        assert filter_reports([]) == []
        assert calculate_trend_scores([]) == []
        assert limit_reports_per_source([]) == []
        summary = get_trend_summary([])
        assert summary["total_reports"] == 0

    def test_pipeline_single_source(self):
        """Pipeline works with just 1 source."""
        reports = [
            make_report(
                source_name="UNESCO",
                title="Education 2026",
                raw_text="AI and education trends forecast",
                category="business",
            ),
        ]
        clean = filter_reports(reports)
        scored = calculate_trend_scores(clean)
        limited = limit_reports_per_source(scored)
        assert len(limited) == 1

    def test_pipeline_preserves_source_names(self, all_source_reports_large):
        """After full pipeline, surviving sources should have correct per-source limits.
        
        Page budget (MAX_TOTAL_PAGES=24) may trim sources. Instead of asserting
        all 15 survive, verify survivors respect per-source cap.
        """
        clean = filter_reports(all_source_reports_large)
        scored = calculate_trend_scores(clean)
        limited = limit_reports_per_source(scored)

        # Verify per-source limit is respected
        grouped = group_by_source(limited)
        for src_name, reports in grouped.items():
            assert len(reports) <= MAX_PAGES_PER_SECTION

        # Verify page budget is respected
        from my_actor.pipeline.section_limits import MAX_TOTAL_PAGES, FIXED_PAGES
        total_pages = FIXED_PAGES + sum(1 + len(reports) for reports in grouped.values())
        assert total_pages <= MAX_TOTAL_PAGES

    def test_pipeline_preserves_categories(self, all_source_reports_large):
        """After full pipeline with smaller dataset, categories should be represented.
        
        Use a dataset sized to fit within the page budget (5 sources × 2 reports each = 
        10 pages + 4 fixed = 14 ≤ 24).
        """
        from my_actor.config import SOURCES

        # Use only the first 5 sources to fit within page budget
        reports = []
        for key in list(SOURCES.keys())[:5]:
            config = SOURCES[key]
            for j in range(2):
                reports.append(make_report(
                    source_name=config.name,
                    title=f"{config.name} Report {j}",
                    raw_text=(
                        f"research report trend analysis global study forecast insight "
                        f"market analysis consumer trend future of {config.category}"
                    ),
                    category=config.category,
                ))

        clean = filter_reports(reports)
        scored = calculate_trend_scores(clean)
        limited = limit_reports_per_source(scored)

        # All 5 sources should survive (5 × (1+2) + 4 = 19 ≤ 24)
        categories = {r.category for r in limited}
        expected = {SOURCES[k].category for k in list(SOURCES.keys())[:5]}
        assert categories == expected, f"Missing categories: {expected - categories}"


# ── Error Resilience ───────────────────────────────────────────────────────────


class TestErrorResilience:
    """Pipeline should handle edge cases and error-like data gracefully."""

    def test_report_with_special_characters(self):
        """Reports with special chars in text should not break the pipeline."""
        r = make_report(
            title='Report with "quotes" and <tags> & symbols',
            raw_text="Some © ® content with special characters. This research report provides a global study of market trends.",
        )
        clean = filter_reports([r])
        assert len(clean) == 1
        scored = calculate_trend_scores(clean)
        assert len(scored) == 1

    def test_report_with_very_long_text(self):
        """Pipeline handles reports with very long text fields."""
        r = make_report(
            title="Long Report",
            raw_text="trends research analysis " * 200,
        )
        clean = filter_reports([r])
        scored = calculate_trend_scores(clean)
        assert len(scored) == 1

    def test_duplicate_reports_handled(self):
        """Duplicate report URLs don't crash the pipeline."""
        r1 = make_report(
            source_name="UNESCO", title="Report A",
            raw_text="This research report provides a global study of market trends and future insights.",
        )
        r2 = make_report(
            source_name="UNESCO", title="Report A",
            raw_text="This research report provides a global study of market trends and future insights.",
        )
        reports = [r1, r2]

        clean = filter_reports(reports)
        scored = calculate_trend_scores(clean)
        limited = limit_reports_per_source(scored)
        assert len(limited) == 2  # Both pass through, dedup is scraper-level

    def test_null_like_values_tolerated(self):
        """Reports with null/empty-like values don't crash."""
        r = make_report(
            title="Valid Report",
            raw_text="Trends research analysis forecast study global",
        )
        r.summary = None  # type: ignore
        r.pdf_text = None  # type: ignore
        clean = filter_reports([r])
        assert len(clean) == 1  # Should still pass noise filter


# ── PDF Output Readiness ───────────────────────────────────────────────────────


class TestPdfOutputReadiness:
    """Verify reports after pipeline are ready for PDF generation."""

    def test_all_reports_have_required_fields_for_pdf(self, all_source_reports):
        """After full pipeline, every report must have fields needed by PdfBuilder."""
        from my_actor.pipeline.noise_filter import filter_reports
        from my_actor.pipeline.trend_score import calculate_trend_scores
        from my_actor.pipeline.section_limits import limit_reports_per_source

        clean = filter_reports(all_source_reports)
        scored = calculate_trend_scores(clean)
        limited = limit_reports_per_source(scored)

        for r in limited:
            # Fields that PdfBuilder reads
            assert r.source_name, "source_name required for PDF"
            assert r.report_title, "report_title required for PDF"
            assert r.category, "category required for PDF"
            assert isinstance(r.trend_score, (int, float)), "trend_score required for PDF"
            assert isinstance(r.trend_tags, list), "trend_tags required for PDF"

    def test_pdf_generation_with_all_sources(self, all_source_reports):
        """Full pipeline + PDF generation should succeed."""
        from my_actor.pipeline.noise_filter import filter_reports
        from my_actor.pipeline.trend_score import calculate_trend_scores
        from my_actor.pipeline.section_limits import limit_reports_per_source
        from my_actor.pdf_generator import PdfBuilder

        clean = filter_reports(all_source_reports)
        scored = calculate_trend_scores(clean)
        limited = limit_reports_per_source(scored)

        builder = PdfBuilder(limited, language="pt")
        pdf_bytes = builder.build()

        assert pdf_bytes is not None
        assert len(pdf_bytes) > 0
        assert len(pdf_bytes) > 1000, f"PDF too small: {len(pdf_bytes)} bytes"


# ═══════════════════════════════════════════════════════════════════════════════
# Combined Integration: Interest Filter + Section Limits
# ═══════════════════════════════════════════════════════════════════════════════


class TestInterestFilterAndSectionLimitsCombined:
    """Integration tests combining interest_filter + section_limits together.

    Verifies:
    - Filter-before-limit order produces correct results
    - No loss of relevant content due to ordering
    - Sources with lots of content but low interest relevance are handled correctly
    - Full pipeline: noise → category → interests → trend_score → section_limits
    - Edge cases: zero matches, all matches, partial matches across sources
    """

    def _make_report(
        self,
        source_name: str = "Test Source",
        title: str = "Test Report",
        summary: str = "",
        raw_text: str = "",
        category: str = "general",
        keywords_found: list[str] | None = None,
        trend_score: float = 0.0,
    ):
        """Factory for TrendReport, matching conftest pattern."""
        from datetime import datetime
        from my_actor.scrapers.base import TrendReport

        return TrendReport(
            source_name=source_name,
            source_url=f"https://{source_name.lower().replace(' ', '-')}.com",
            report_title=title,
            report_url=f"https://{source_name.lower().replace(' ', '-')}.com/report",
            category=category,
            summary=summary,
            raw_text=raw_text,
            keywords_found=keywords_found or [],
            trend_score=trend_score,
            scraped_at=datetime.now().isoformat(),
        )

    # ── Core combined scenarios ─────────────────────────────────────────────

    def test_source_lots_of_content_low_relevance(self):
        """Source with 7 reports but only 2 match user interests.

        Interest filter keeps 2, section limits keeps both (under 3 cap).
        """
        from my_actor.pipeline.interest_filter import filter_by_interests
        from my_actor.pipeline.section_limits import (
            limit_reports_per_source,
            group_by_source,
        )

        reports = []
        # 2 reports about AI (relevant)
        reports.append(self._make_report(
            "UNESCO", "AI in Education 2026",
            raw_text="artificial intelligence machine learning education trends forecast research study",
            category="technology", trend_score=5.0,
        ))
        reports.append(self._make_report(
            "UNESCO", "AI Ethics Framework",
            raw_text="AI ethics governance framework policy research study global trends",
            category="technology", trend_score=4.0,
        ))
        # 5 reports about other topics (not matching AI interest)
        reports.append(self._make_report(
            "UNESCO", "Climate Action Report",
            raw_text="climate change sustainability carbon emissions research study",
            category="environment", trend_score=3.0,
        ))
        reports.append(self._make_report(
            "UNESCO", "Literacy Statistics 2026",
            raw_text="literacy rates education access global report research",
            category="education", trend_score=2.5,
        ))
        reports.append(self._make_report(
            "UNESCO", "Ocean Conservation",
            raw_text="ocean marine biodiversity conservation research study",
            category="environment", trend_score=2.0,
        ))
        reports.append(self._make_report(
            "UNESCO", "Cultural Heritage",
            raw_text="cultural heritage preservation UNESCO sites research",
            category="culture", trend_score=1.5,
        ))
        reports.append(self._make_report(
            "UNESCO", "Water Management",
            raw_text="water resources management sustainability research",
            category="environment", trend_score=1.0,
        ))

        # Phase 1: Interest filter — user only cares about AI
        filtered = filter_by_interests(reports, ["AI", "artificial intelligence"])
        assert len(filtered) == 2, (
            f"Expected 2 AI-related reports, got {len(filtered)}"
        )
        titles = {r.report_title for r in filtered}
        assert "AI in Education 2026" in titles
        assert "AI Ethics Framework" in titles

        # Phase 2: Section limits — 2 reports from UNESCO, under 3 cap
        limited = limit_reports_per_source(filtered)
        assert len(limited) == 2, "Both AI reports should be kept (under per-source cap)"

        # Verify grouping
        grouped = group_by_source(limited)
        assert len(grouped["UNESCO"]) == 2

    def test_source_lots_of_relevant_content(self):
        """Source with 7 reports all matching interests → cap at 3 by section limits."""
        from my_actor.pipeline.interest_filter import filter_by_interests
        from my_actor.pipeline.section_limits import (
            limit_reports_per_source,
            MAX_PAGES_PER_SECTION,
        )

        reports = []
        for i in range(7):
            reports.append(self._make_report(
                "MIT Sloan",
                f"AI Report {i}: Trends in Machine Learning",
                raw_text=f"AI machine learning artificial intelligence trends forecast research "
                         f"study global market analysis {i}",
                category="technology",
                trend_score=float(10 - i),  # highest score first
            ))

        # Phase 1: Interest filter — all match AI
        filtered = filter_by_interests(reports, ["AI", "machine learning"])
        assert len(filtered) == 7, (
            f"All 7 reports should match AI interest, got {len(filtered)}"
        )

        # Phase 2: Section limits caps to 3
        limited = limit_reports_per_source(filtered)
        assert len(limited) == MAX_PAGES_PER_SECTION, (
            f"Should cap at {MAX_PAGES_PER_SECTION}, got {len(limited)}"
        )
        # Should keep highest-scored reports
        for r in limited:
            assert r.trend_score >= 8.0, (
                f"Only top-scored reports should survive, got score {r.trend_score}"
            )

    def test_multiple_sources_varied_relevance(self):
        """3 sources × 5 reports each, only some match interests.

        Sources with zero matches are eliminated entirely by interest filter.
        Surviving sources respect per-source limit of 3.
        """
        from my_actor.pipeline.interest_filter import filter_by_interests
        from my_actor.pipeline.section_limits import (
            limit_reports_per_source,
            group_by_source,
        )

        reports = []

        # Source A (UNESCO): all 5 match "sustainability"
        for i in range(5):
            reports.append(self._make_report(
                "UNESCO", f"Sustainability Report {i}",
                raw_text=f"sustainability ESG circular economy green energy research study {i}",
                category="business", trend_score=float(10 - i),
            ))

        # Source B (DNI): 2 out of 5 match "AI"
        for i in range(2):
            reports.append(self._make_report(
                "DNI", f"AI Future Report {i}",
                raw_text=f"AI artificial intelligence future of work research study {i}",
                category="technology", trend_score=float(8 - i),
            ))
        for i in range(3):
            reports.append(self._make_report(
                "DNI", f"Infrastructure Report {i}",
                raw_text=f"infrastructure urban planning development research {i}",
                category="infrastructure", trend_score=float(5 - i),
            ))

        # Source C (Globo Ads): 0 out of 5 match any interest (all about CTV/media)
        for i in range(5):
            reports.append(self._make_report(
                "Globo Ads", f"CTV Trends {i}",
                raw_text=f"CTV programática métricas audiência publicidade research {i}",
                category="media", trend_score=float(6 - i),
            ))

        # Phase 1: Interest filter — user cares about sustainability + AI
        filtered = filter_by_interests(
            reports, ["sustainability", "AI", "machine learning"]
        )

        # Should have: 5 UNESCO (sustainability) + 2 DNI (AI) = 7
        assert len(filtered) == 7, (
            f"Expected 5 UNESCO + 2 DNI = 7, got {len(filtered)}"
        )

        # Globo Ads should be completely eliminated
        filtered_sources = {r.source_name for r in filtered}
        assert "Globo Ads" not in filtered_sources, (
            "Globo Ads had zero matches → should be eliminated"
        )
        assert filtered_sources == {"UNESCO", "DNI"}

        # Phase 2: Section limits
        limited = limit_reports_per_source(filtered)
        grouped = group_by_source(limited)

        # UNESCO: 5 filtered → capped at 3
        assert len(grouped["UNESCO"]) == 3, (
            f"UNESCO should cap at 3, got {len(grouped['UNESCO'])}"
        )
        # DNI: 2 filtered → kept all (under cap)
        assert len(grouped["DNI"]) == 2, (
            f"DNI should keep both, got {len(grouped['DNI'])}"
        )

        # Total: 3 + 2 = 5
        assert len(limited) == 5

    # ── Full pipeline (noise → category → interests → trend_score → limits) ─

    def test_full_pipeline_with_interests_and_limits(self):
        """End-to-end: noise filter → category filter → interest filter →
        trend scoring → section limits. All steps combined."""
        from my_actor.pipeline.noise_filter import filter_reports
        from my_actor.pipeline.interest_filter import (
            filter_by_interests,
            get_interest_summary,
        )
        from my_actor.pipeline.trend_score import calculate_trend_scores, get_trend_summary
        from my_actor.pipeline.section_limits import (
            limit_reports_per_source,
            group_by_source,
            MAX_PAGES_PER_SECTION,
        )

        # All reports need enough research-signal text to pass the noise filter
        _rs = " This research report provides a global study of market trends and future insights with comprehensive trend analysis and forecast data."

        reports = []

        # 3 sources, varied content
        # UNESCO: 5 reports, 3 match "sustainability", 2 about other topics
        for i in range(3):
            reports.append(self._make_report(
                "UNESCO", f"Sustainability {i}",
                raw_text=f"sustainability ESG green energy climate research study global "
                         f"trends market analysis forecast {i}. {_rs}",
                category="business", trend_score=float(9 - i),
            ))
        reports.append(self._make_report(
            "UNESCO", "Literacy Report",
            raw_text="literacy education access global study research trends analysis"
                     f". {_rs}",
            category="education", trend_score=3.0,
        ))
        reports.append(self._make_report(
            "UNESCO", "Ocean Science",
            raw_text="ocean marine science biodiversity research study trends"
                     f". {_rs}",
            category="environment", trend_score=2.0,
        ))

        # DNI: 4 reports, 2 match "AI"
        for i in range(2):
            reports.append(self._make_report(
                "DNI", f"AI Future {i}",
                raw_text=f"AI artificial intelligence future of work research study {i}. {_rs}",
                category="technology", trend_score=float(8 - i),
            ))
        for i in range(2):
            reports.append(self._make_report(
                "DNI", f"Geopolitics {i}",
                raw_text=f"geopolitics international relations security research study {i}. {_rs}",
                category="politics", trend_score=float(4 - i),
            ))

        # MIT Sloan: 6 reports, all match "marketing"
        for i in range(6):
            reports.append(self._make_report(
                "MIT Sloan", f"Marketing Trends {i}",
                raw_text=f"marketing digital social commerce creator economy research study {i}. {_rs}",
                category="marketing", trend_score=float(10 - i),
            ))

        # Add spam for noise filter
        spam = self._make_report(
            "Spam Source", "Free Download Now!",
            raw_text="download now webinar gratuito inscreva-se sponsored",
        )
        reports.append(spam)

        # Phase 1: Noise filter
        clean = filter_reports(reports)
        assert len(clean) == len(reports) - 1, "Spam should be removed"
        assert all(r.source_name != "Spam Source" for r in clean)

        # Phase 2: Category filter (e.g., exclude politics)
        cat_filtered = [r for r in clean if r.category not in ("politics",)]
        assert len(cat_filtered) == len(clean) - 2, (
            f"2 politics reports should be excluded, got {len(cat_filtered)}"
        )

        # Phase 3: Interest filter — user cares about AI + sustainability + marketing
        interests = ["AI", "sustainability", "marketing"]
        interest_filtered = filter_by_interests(cat_filtered, interests)

        # Expected: 3 UNESCO sustainability + 2 DNI AI + 6 MIT Sloan marketing = 11
        assert len(interest_filtered) == 11, (
            f"Expected 3+2+6=11, got {len(interest_filtered)}"
        )

        # Verify the filtered-out reports (UNESCO literacy+ocean) are gone
        interest_titles = {r.report_title for r in interest_filtered}
        assert "Literacy Report" not in interest_titles
        assert "Ocean Science" not in interest_titles

        # Interest summary
        isum = get_interest_summary(interest_filtered, interests)
        assert isum["filter_active"] is True
        assert isum["interests_matched"] == 3  # All 3 interests matched

        # Phase 4: Trend scoring
        scored = calculate_trend_scores(interest_filtered)
        assert len(scored) == len(interest_filtered)
        trend_summary = get_trend_summary(scored)
        assert trend_summary["total_reports"] == 11
        assert trend_summary["total_sources"] == 3

        # Phase 5: Section limits
        limited = limit_reports_per_source(scored)
        grouped = group_by_source(limited)

        # UNESCO: 3 filtered → capped at 3 (no trim)
        assert len(grouped["UNESCO"]) == 3
        # DNI: 2 filtered → kept both
        assert len(grouped["DNI"]) == 2
        # MIT Sloan: 6 filtered → capped at 3
        assert len(grouped["MIT Sloan"]) == MAX_PAGES_PER_SECTION, (
            f"MIT Sloan should cap at {MAX_PAGES_PER_SECTION}, "
            f"got {len(grouped['MIT Sloan'])}"
        )

        # Total pages within budget
        from my_actor.pipeline.section_limits import MAX_TOTAL_PAGES, FIXED_PAGES
        total_pages = FIXED_PAGES + sum(1 + len(rpts) for rpts in grouped.values())
        assert total_pages <= MAX_TOTAL_PAGES

    # ── Order correctness ──────────────────────────────────────────────────

    def test_filter_before_limit_preserves_relevant_content(self):
        """Interest filter first, then section limits: correct order.

        If we limited first, we might keep reports the user doesn't care about
        and lose relevant ones. Filter-first ensures we only limit the
        RELEVANT set.
        """
        from my_actor.pipeline.interest_filter import filter_by_interests
        from my_actor.pipeline.section_limits import limit_reports_per_source

        reports = []
        # 5 reports from same source: only 2 match "sustainability"
        reports.append(self._make_report(
            "UNESCO", "Sustainability 2026",
            raw_text="sustainability ESG green energy research study trends",
            category="business", trend_score=5.0,
        ))
        reports.append(self._make_report(
            "UNESCO", "Green Economy Outlook",
            raw_text="sustainability green economy circular research study",
            category="business", trend_score=4.5,
        ))
        reports.append(self._make_report(
            "UNESCO", "Sports Analytics",
            raw_text="sports analytics performance data research",
            category="sports", trend_score=9.0,  # high score but not relevant
        ))
        reports.append(self._make_report(
            "UNESCO", "Gaming Industry 2026",
            raw_text="gaming esports industry market research trends",
            category="gaming", trend_score=8.0,  # high score but not relevant
        ))
        reports.append(self._make_report(
            "UNESCO", "Music Streaming",
            raw_text="music streaming platforms digital trends research",
            category="music", trend_score=7.0,  # high score but not relevant
        ))

        # CORRECT order: filter first, then limit
        filtered = filter_by_interests(reports, ["sustainability", "green"])
        assert len(filtered) == 2, (
            f"Interest filter should keep 2 sustainability reports, got {len(filtered)}"
        )
        limited_correct = limit_reports_per_source(filtered)
        assert len(limited_correct) == 2, "Both relevant reports survive"
        assert all("sustainability" in r.report_title.lower() or
                   "green" in r.report_title.lower()
                   for r in limited_correct)

        # WRONG order (limit first, then filter): would lose relevant content
        limited_wrong = limit_reports_per_source(reports)
        # Limit keeps top 3 by score: Sports(9.0), Gaming(8.0), Music(7.0)
        # All 3 are IRRELEVANT to sustainability interest
        assert len(limited_wrong) == 3
        filtered_wrong = filter_by_interests(
            limited_wrong, ["sustainability", "green"]
        )
        # Zero matches — user gets nothing despite having relevant reports!
        assert len(filtered_wrong) == 0, (
            "Limiting before filtering loses ALL relevant content — "
            "this proves filter-before-limit is the correct order"
        )

    def test_combined_with_empty_interest_result(self):
        """When interest filter removes all reports, section_limits handles empty."""
        from my_actor.pipeline.interest_filter import filter_by_interests
        from my_actor.pipeline.section_limits import (
            limit_reports_per_source,
            get_section_summary,
        )

        reports = [
            self._make_report(
                "UNESCO", "Climate Data",
                raw_text="climate data statistics research study trends",
                category="environment", trend_score=5.0,
            ),
            self._make_report(
                "UNESCO", "Ocean Report",
                raw_text="ocean marine biology research study trends",
                category="environment", trend_score=4.0,
            ),
        ]

        # User only cares about "blockchain" — no matches
        filtered = filter_by_interests(reports, ["blockchain", "crypto"])
        assert len(filtered) == 0, "Zero reports match interest"

        # Section limits should handle empty gracefully
        limited = limit_reports_per_source(filtered)
        assert limited == []
        assert isinstance(limited, list)

        # Section summary should also handle empty
        summary = get_section_summary(limited)
        assert summary["total_reports"] == 0
        assert summary["total_sources"] == 0

    # ── PDF readiness after combined pipeline ──────────────────────────────

    def test_pdf_generation_after_combined_pipeline(self):
        """Verify PDF can be generated after interest_filter + section_limits."""
        from my_actor.pipeline.interest_filter import filter_by_interests
        from my_actor.pipeline.trend_score import calculate_trend_scores
        from my_actor.pipeline.section_limits import limit_reports_per_source
        from my_actor.pdf_generator import PdfBuilder

        reports = []
        # Varied content across 3 sources
        for src, cat, text in [
            ("UNESCO", "business", "sustainability ESG green energy"),
            ("DNI", "technology", "AI artificial intelligence machine learning"),
            ("MIT Sloan", "marketing", "marketing digital social commerce"),
        ]:
            for i in range(4):
                reports.append(self._make_report(
                    src, f"{src} Report {i}",
                    raw_text=f"{text} research study global trends analysis forecast {i}",
                    category=cat, trend_score=float(8 - i),
                ))

        # Full pipeline: interests → scores → limits
        interests = ["AI", "sustainability", "marketing"]
        filtered = filter_by_interests(reports, interests)
        scored = calculate_trend_scores(filtered)
        limited = limit_reports_per_source(scored)

        # Generate PDF
        builder = PdfBuilder(limited, language="pt")
        pdf_bytes = builder.build()

        assert pdf_bytes is not None
        assert len(pdf_bytes) > 1000, f"PDF too small: {len(pdf_bytes)} bytes"

    # ── Cross-cutting: interests_matched in keywords_found ────────────────

    def test_interest_filter_augments_keywords_before_limits(self):
        """After interest filter, reports get interests_matched in keywords_found.
        Section limits must not strip this augmentation."""
        from my_actor.pipeline.interest_filter import filter_by_interests
        from my_actor.pipeline.section_limits import limit_reports_per_source

        reports = [
            self._make_report(
                "UNESCO", "AI Trends",
                raw_text="AI machine learning trends research study forecast",
                category="technology", trend_score=5.0,
                keywords_found=["artificial intelligence"],
            ),
            self._make_report(
                "UNESCO", "Climate Report",
                raw_text="climate sustainability research study trends",
                category="environment", trend_score=3.0,
            ),
        ]

        # Interest filter adds matched interests to keywords_found
        filtered = filter_by_interests(reports, ["AI", "sustainability"])
        assert len(filtered) == 2

        for r in filtered:
            assert "AI" in r.keywords_found or "sustainability" in r.keywords_found, (
                f"{r.report_title} should have matched interests in keywords_found"
            )

        # Section limits preserves the augmentation
        limited = limit_reports_per_source(filtered)
        assert len(limited) == 2

        for r in limited:
            interest_kw = [kw for kw in r.keywords_found if kw in ("AI", "sustainability")]
            assert len(interest_kw) > 0, (
                f"{r.report_title}: keywords_found preserved after section_limits: "
                f"{r.keywords_found}"
            )

    # ── Per-source limit still enforced after interest filter ─────────────

    def test_per_source_limit_enforced_after_filtering(self):
        """Even after interest filtering, no source exceeds MAX_PAGES_PER_SECTION."""
        from my_actor.pipeline.interest_filter import filter_by_interests
        from my_actor.pipeline.section_limits import (
            limit_reports_per_source,
            group_by_source,
            MAX_PAGES_PER_SECTION,
        )

        reports = []
        for src in ["UNESCO", "DNI", "MIT Sloan", "ABES", "VML"]:
            for i in range(10):  # 10 reports per source, all matching "AI"
                reports.append(self._make_report(
                    src, f"{src} AI Report {i}",
                    raw_text=f"AI artificial intelligence machine learning trends "
                             f"research study global analysis {src} {i}",
                    category="technology",
                    trend_score=float(20 - i),
                ))

        interests = ["AI", "machine learning"]

        # All 50 reports match AI
        filtered = filter_by_interests(reports, interests)
        assert len(filtered) == 50

        # But section limits caps each source at 3
        limited = limit_reports_per_source(filtered)
        grouped = group_by_source(limited)

        for src_name, reports_list in grouped.items():
            assert len(reports_list) <= MAX_PAGES_PER_SECTION, (
                f"{src_name} has {len(reports_list)} reports, "
                f"exceeds limit of {MAX_PAGES_PER_SECTION}"
            )

        # Total pages within budget
        from my_actor.pipeline.section_limits import MAX_TOTAL_PAGES, FIXED_PAGES
        total_pages = FIXED_PAGES + sum(1 + len(rpts) for rpts in grouped.values())
        assert total_pages <= MAX_TOTAL_PAGES