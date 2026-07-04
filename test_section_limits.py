"""Unit tests for section_limits.py — 1 section per source, max 3 pages.

Coverage:
- Source with < 3 reports → keeps all
- Source with exactly 3 reports → keeps all
- Source with > 3 reports → truncates to 3
- Multiple sources with varied counts → each limited individually
- Empty input
- group_by_source()
- get_section_summary()
- Integration: PDF builder groups by source (not per-report)
"""

import pytest
from datetime import datetime

from my_actor.scrapers.base import TrendReport
from my_actor.pipeline.section_limits import (
    group_by_source,
    limit_reports_per_source,
    get_section_summary,
    MAX_PAGES_PER_SECTION,
)


# ── Helpers ────────────────────────────────────────────────────────────────


def _make_report(
    source_name: str,
    title: str = "",
    score: float = 0.0,
    category: str = "general",
) -> TrendReport:
    """Create a minimal TrendReport for testing."""
    return TrendReport(
        source_name=source_name,
        source_url=f"https://{source_name.lower().replace(' ', '-')}.com",
        report_title=title or f"Report from {source_name}",
        report_url=f"https://{source_name.lower().replace(' ', '-')}.com/report",
        category=category,
        summary=f"Summary for {source_name}",
        trend_score=score,
        trend_tags=[],
        scraped_at=datetime.now().isoformat(),
    )


# ── group_by_source ────────────────────────────────────────────────────────


class TestGroupBySource:
    def test_empty_list(self):
        assert group_by_source([]) == {}

    def test_single_source_single_report(self):
        r = _make_report("UNESCO", score=5.0)
        result = group_by_source([r])
        assert list(result.keys()) == ["UNESCO"]
        assert len(result["UNESCO"]) == 1

    def test_single_source_multiple_reports(self):
        reports = [_make_report("UNESCO", f"Report {i}", score=i) for i in range(5)]
        result = group_by_source(reports)
        assert list(result.keys()) == ["UNESCO"]
        assert len(result["UNESCO"]) == 5
        # Should be sorted by score descending
        scores = [r.trend_score for r in result["UNESCO"]]
        assert scores == sorted(scores, reverse=True)

    def test_multiple_sources(self):
        reports = [
            _make_report("UNESCO", "U1", score=5.0),
            _make_report("DNI", "D1", score=3.0),
            _make_report("UNESCO", "U2", score=4.0),
            _make_report("MIT Sloan", "M1", score=2.0),
            _make_report("DNI", "D2", score=6.0),
        ]
        result = group_by_source(reports)
        assert set(result.keys()) == {"UNESCO", "DNI", "MIT Sloan"}
        assert len(result["UNESCO"]) == 2
        assert len(result["DNI"]) == 2
        assert len(result["MIT Sloan"]) == 1


# ── limit_reports_per_source ───────────────────────────────────────────────


class TestLimitReportsPerSource:

    def test_empty_input(self):
        assert limit_reports_per_source([]) == []

    def test_fewer_than_max__keeps_all(self):
        """Source with < 3 reports → keeps all."""
        reports = [
            _make_report("UNESCO", "U1", score=5.0),
            _make_report("UNESCO", "U2", score=4.0),
        ]
        result = limit_reports_per_source(reports)
        assert len(result) == 2
        source_names = {r.source_name for r in result}
        assert source_names == {"UNESCO"}

    def test_exactly_max__keeps_all(self):
        """Source with exactly 3 reports → keeps all."""
        reports = [
            _make_report("UNESCO", f"U{i}", score=float(5 - i))
            for i in range(3)
        ]
        result = limit_reports_per_source(reports)
        assert len(result) == 3
        assert all(r.source_name == "UNESCO" for r in result)

    def test_more_than_max__truncates(self):
        """Source with > 3 reports → truncates to 3, keeps highest-scored."""
        reports = [
            _make_report("UNESCO", "U0", score=1.0),
            _make_report("UNESCO", "U1", score=5.0),
            _make_report("UNESCO", "U2", score=4.0),
            _make_report("UNESCO", "U3", score=3.0),
            _make_report("UNESCO", "U4", score=2.0),
        ]
        result = limit_reports_per_source(reports)
        assert len(result) == 3
        # Should keep top 3 by score
        kept_scores = {r.trend_score for r in result}
        assert kept_scores == {5.0, 4.0, 3.0}
        # None should be the low-scored ones
        assert 1.0 not in kept_scores
        assert 2.0 not in kept_scores

    def test_multiple_sources_mixed_counts(self):
        """Multiple sources, each limited to max 3."""
        reports = []
        # UNESCO: 5 reports
        for i in range(5):
            reports.append(_make_report("UNESCO", f"U{i}", score=float(10 - i)))
        # DNI: 2 reports
        for i in range(2):
            reports.append(_make_report("DNI", f"D{i}", score=float(6 - i)))
        # MIT Sloan: 4 reports
        for i in range(4):
            reports.append(_make_report("MIT Sloan", f"M{i}", score=float(8 - i)))

        result = limit_reports_per_source(reports)

        # Each source at most 3
        by_source: dict[str, int] = {}
        for r in result:
            by_source[r.source_name] = by_source.get(r.source_name, 0) + 1

        assert by_source.get("UNESCO", 0) <= MAX_PAGES_PER_SECTION
        assert by_source.get("DNI", 0) <= MAX_PAGES_PER_SECTION
        assert by_source.get("MIT Sloan", 0) <= MAX_PAGES_PER_SECTION

        # DNI only has 2 → keeps 2
        assert by_source["DNI"] == 2
        # UNESCO and MIT Sloan have more → truncate to 3
        assert by_source["UNESCO"] == 3
        assert by_source["MIT Sloan"] == 3

        # Total: 3 + 2 + 3 = 8 (from 5+2+4=11)
        assert len(result) == 8

    def test_multiple_sections_per_source_reduced_to_one(self):
        """Multiple 'sections' per source (simulated by reports) → all in 1 section."""
        reports = [
            _make_report("UNESCO", "Section A - Report 1", score=5.0),
            _make_report("UNESCO", "Section A - Report 2", score=4.0),
            _make_report("UNESCO", "Section B - Report 1", score=3.0),
            _make_report("UNESCO", "Section B - Report 2", score=2.0),
        ]
        result = limit_reports_per_source(reports)
        # All UNESCO reports are treated as one source → one "section"
        assert len(result) == 3  # max 3, keeps top 3

    def test_acceptance_criteria__no_source_exceeds_limits(self):
        """Final acceptance: no source exceeds 1 section or 3 pages."""
        reports = []
        # Simulate 6 sources with 1-7 reports each
        for src_idx, count in enumerate([1, 2, 3, 4, 5, 7]):
            for i in range(count):
                reports.append(_make_report(
                    f"Source-{src_idx}", f"R{i}",
                    score=float(count - i),
                ))

        result = limit_reports_per_source(reports)

        # Count per source
        by_source: dict[str, int] = {}
        for r in result:
            by_source[r.source_name] = by_source.get(r.source_name, 0) + 1

        for src, count in by_source.items():
            assert count <= MAX_PAGES_PER_SECTION, (
                f"{src} has {count} reports, exceeds limit of {MAX_PAGES_PER_SECTION}"
            )

        # Sources with < 3 keep all
        assert by_source.get("Source-0", 0) == 1
        assert by_source.get("Source-1", 0) == 2
        assert by_source.get("Source-2", 0) == 3

        # Source-3 (> 3) and Source-4 (> 3) truncate to 3 (not affected by budget trim)
        assert by_source.get("Source-3", 0) == 3
        assert by_source.get("Source-4", 0) == 3
        # Source-5 (> 3, also trimmed by total page budget: 7 raw → cap 3 → budget trims 1 more)
        assert by_source.get("Source-5", 0) == 2


# ── get_section_summary ────────────────────────────────────────────────────


class TestGetSectionSummary:

    def test_empty(self):
        summary = get_section_summary([])
        assert summary["total_reports"] == 0
        assert summary["total_sources"] == 0
        assert summary["omitted_count"] == 0
        assert summary["sections"] == []

    def test_no_truncation_needed(self):
        reports = [
            _make_report("UNESCO", "U1", score=5.0),
            _make_report("DNI", "D1", score=3.0),
        ]
        summary = get_section_summary(reports)
        assert summary["total_reports"] == 2
        assert summary["total_sources"] == 2
        assert summary["omitted_count"] == 0
        assert len(summary["sections"]) == 2

    def test_with_truncation(self):
        reports = [
            _make_report("UNESCO", f"U{i}", score=float(6 - i))
            for i in range(5)
        ] + [
            _make_report("DNI", f"D{i}", score=float(3 - i))
            for i in range(4)
        ]
        summary = get_section_summary(reports)
        assert summary["total_sources"] == 2
        # UNESCO: 5 total, 3 kept, 2 omitted
        # DNI: 4 total, 3 kept, 1 omitted
        assert summary["omitted_count"] == 3

        unesco_section = next(
            s for s in summary["sections"] if s["source_name"] == "UNESCO"
        )
        assert unesco_section["total_reports"] == 5
        assert unesco_section["page_count"] == 3
        assert unesco_section["omitted_count"] == 2

        dni_section = next(
            s for s in summary["sections"] if s["source_name"] == "DNI"
        )
        assert dni_section["total_reports"] == 4
        assert dni_section["page_count"] == 3
        assert dni_section["omitted_count"] == 1

    def test_per_source_limit_property(self):
        """Verify the per_source_limit constant is propagated."""
        reports = [_make_report("Test", "T1")]
        summary = get_section_summary(reports)
        assert summary["per_source_limit"] == MAX_PAGES_PER_SECTION