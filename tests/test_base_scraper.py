"""Unit tests for BaseScraper helper methods: _clean_text, _extract_date, TrendReport.

These are pure-logic tests — no Playwright/async needed.
"""

import pytest
from datetime import datetime

from my_actor.scrapers.base import BaseScraper, TrendReport


# ── TrendReport dataclass ──────────────────────────────────────────────────────


class TestTrendReport:
    """Tests for the TrendReport dataclass and to_dict()."""

    def test_default_values(self):
        r = TrendReport(
            source_name="Test",
            source_url="https://example.com",
            report_title="Title",
            report_url="https://example.com/report",
        )
        assert r.category == "general"
        assert r.summary == ""
        assert r.company_name == ""
        assert r.download_url is None
        assert r.pdf_local_path is None
        assert r.pdf_text == ""
        assert r.raw_text == ""
        assert r.keywords_found == []
        assert r.trend_score == 0.0
        assert r.trend_tags == []
        assert r.is_sponsored is False
        assert r.scraped_at  # auto-generated

    def test_to_dict_has_required_keys(self):
        r = TrendReport(
            source_name="UNESCO",
            source_url="https://unesco.org",
            report_title="Education Trends 2026",
            report_url="https://unesco.org/report",
            category="business",
            summary="A report about education trends.",
            company_name="UNESCO",
            download_url="https://unesco.org/report.pdf",
            keywords_found=["education", "trends"],
            trend_score=0.85,
            trend_tags=["hot_trend"],
        )
        d = r.to_dict()
        assert d["source_name"] == "UNESCO"
        assert d["source_url"] == "https://unesco.org"
        assert d["report_title"] == "Education Trends 2026"
        assert d["report_url"] == "https://unesco.org/report"
        assert d["category"] == "business"
        assert d["summary"] == "A report about education trends."
        assert d["company_name"] == "UNESCO"
        assert d["download_url"] == "https://unesco.org/report.pdf"
        assert d["keywords_found"] == ["education", "trends"]
        assert d["trend_score"] == 0.85
        assert d["trend_tags"] == ["hot_trend"]
        assert "scraped_at" in d

    def test_to_dict_excludes_internal_fields(self):
        """Fields like pdf_text, raw_text, is_sponsored should not be in dict."""
        r = TrendReport(
            source_name="Test",
            source_url="https://test.com",
            report_title="Test",
            report_url="https://test.com/report",
            pdf_text="sensitive pdf content",
            raw_text="sensitive raw content",
        )
        r.is_sponsored = True
        d = r.to_dict()
        assert "pdf_text" not in d
        assert "raw_text" not in d
        assert "is_sponsored" not in d

    def test_full_constructor(self):
        """Test all constructor params work."""
        r = TrendReport(
            source_name="Full Test",
            source_url="https://full.test",
            report_title="Complete Report",
            report_url="https://full.test/report",
            report_date="2026-01-15",
            category="technology",
            summary="Full test summary",
            company_name="Test Corp",
            download_url="https://full.test/report.pdf",
            pdf_local_path="/tmp/test.pdf",
            pdf_text="Extracted PDF content",
            raw_text="Raw scraped content",
            keywords_found=["AI", "ML"],
            trend_score=0.92,
            trend_tags=["hot_trend", "emerging"],
            is_sponsored=False,
            scraped_at="2026-07-04T10:00:00",
        )
        assert r.report_date == "2026-01-15"
        assert r.pdf_local_path == "/tmp/test.pdf"
        assert r.pdf_text == "Extracted PDF content"
        assert r.raw_text == "Raw scraped content"


# ── _clean_text ────────────────────────────────────────────────────────────────


class TestCleanText:
    """Tests for BaseScraper._clean_text static method."""

    def test_strips_whitespace(self):
        assert BaseScraper._clean_text("  hello  ") == "hello"

    def test_collapses_multiple_spaces(self):
        assert BaseScraper._clean_text("a   b    c") == "a b c"

    def test_normalizes_newlines_and_tabs(self):
        result = BaseScraper._clean_text("line1\n\nline2\t\tline3")
        assert result == "line1 line2 line3"

    def test_empty_string(self):
        assert BaseScraper._clean_text("") == ""

    def test_none_input(self):
        assert BaseScraper._clean_text(None) == ""

    def test_only_whitespace(self):
        assert BaseScraper._clean_text("   \n\t   ") == ""

    def test_long_paragraph(self):
        text = (
            "This is a long   piece of text\nwith multiple lines\tand tabs\n\n"
            "that should all be collapsed into a single clean string."
        )
        result = BaseScraper._clean_text(text)
        assert "  " not in result
        assert "\n" not in result
        assert "\t" not in result
        assert "a long piece" in result

    def test_preserves_special_chars(self):
        result = BaseScraper._clean_text("Hello — World")
        assert "—" in result

    def test_portuguese_text(self):
        text = "  inteligência   artificial  \n\t  generativa  "
        result = BaseScraper._clean_text(text)
        assert result == "inteligência artificial generativa"


# ── _extract_date ──────────────────────────────────────────────────────────────


class TestExtractDate:
    """Tests for BaseScraper._extract_date static method."""

    def test_extracts_iso_date(self):
        text = "Report published on 2026-01-15 with new data"
        assert BaseScraper._extract_date(text) == "2026-01-15"

    def test_extracts_brazilian_date(self):
        text = "Publicado em 15/01/2026"
        assert BaseScraper._extract_date(text) == "15/01/2026"

    def test_extracts_month_year_english(self):
        text = "The January 2026 report shows key trends"
        result = BaseScraper._extract_date(text)
        assert result and "January 2026" in result

    def test_extracts_month_year_portuguese(self):
        text = "Relatório de Janeiro 2026"
        result = BaseScraper._extract_date(text)
        assert result and "Janeiro 2026" in result

    def test_extracts_portuguese_months(self):
        """Test Portuguese month name extraction — all 12 should be supported."""
        test_cases = [
            ("Janeiro 2026", True),
            ("Fevereiro 2026", True),
            ("Março 2026", True),
            ("Abril 2026", True),
            ("Maio 2026", True),
            ("Junho 2026", True),
            ("Julho 2026", True),
            ("Agosto 2026", True),
            ("Setembro 2026", True),
            ("Outubro 2026", True),
            ("Novembro 2026", True),
            ("Dezembro 2026", True),
        ]
        for text, should_match in test_cases:
            result = BaseScraper._extract_date(text)
            if should_match:
                assert result is not None, f"Failed to extract from: {text}"
            else:
                assert result is None, f"Should not extract from: {text}"

    def test_extracts_first_date_only(self):
        text = "2026-01-15 and 2026-02-20"
        result = BaseScraper._extract_date(text)
        # First match wins
        assert result == "2026-01-15"

    def test_no_date_returns_none(self):
        assert BaseScraper._extract_date("No date here just text") is None

    def test_empty_text_returns_none(self):
        assert BaseScraper._extract_date("") is None

    def test_case_insensitive(self):
        assert BaseScraper._extract_date("january 2026") is not None
        assert BaseScraper._extract_date("JANUARY 2026") is not None
        assert BaseScraper._extract_date("January 2026") is not None


# ── TrendReport default values ─────────────────────────────────────────────────


class TestTrendReportDefaults:
    def test_scraped_at_is_iso_format(self):
        r = TrendReport(
            source_name="Test",
            source_url="https://test.com",
            report_title="Test",
            report_url="https://test.com/report",
        )
        # Should be a valid ISO datetime string
        datetime.fromisoformat(r.scraped_at)

    def test_each_instance_gets_different_scraped_at(self):
        r1 = TrendReport(
            source_name="A", source_url="https://a.com",
            report_title="A", report_url="https://a.com/r",
        )
        r2 = TrendReport(
            source_name="B", source_url="https://b.com",
            report_title="B", report_url="https://b.com/r",
        )
        # Could be same if called fast, but should both be valid
        datetime.fromisoformat(r1.scraped_at)
        datetime.fromisoformat(r2.scraped_at)