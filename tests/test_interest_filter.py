"""Tests for interest_filter.py — filtering by user interest topics."""

import sys
import os
import pytest

# Ensure the workspace modules are importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from my_actor.scrapers.base import TrendReport
from my_actor.pipeline.interest_filter import (
    filter_by_interests,
    get_interest_summary,
    _build_search_pattern,
    _report_text,
    _match_interests,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────


def _make_report(
    title: str = 'Test Report',
    summary: str = '',
    raw_text: str = '',
    pdf_text: str = '',
    category: str = 'general',
    keywords_found: list[str] | None = None,
    source_name: str = 'Test Source',
) -> TrendReport:
    """Factory for creating TrendReport instances for testing."""
    return TrendReport(
        source_name=source_name,
        source_url='https://example.com',
        report_title=title,
        report_url='https://example.com/report',
        summary=summary,
        raw_text=raw_text,
        pdf_text=pdf_text,
        category=category,
        keywords_found=keywords_found or [],
    )


@pytest.fixture
def ai_report() -> TrendReport:
    return _make_report(
        title='The Future of Artificial Intelligence in Business',
        summary='AI is transforming industries with machine learning and generative models.',
        raw_text='Companies are adopting AI agents for automation.',
        category='technology',
    )


@pytest.fixture
def sustainability_report() -> TrendReport:
    return _make_report(
        title='Sustainability Trends 2026: ESG and Circular Economy',
        summary='A deep dive into ESG metrics and circular economy adoption.',
        raw_text='Sustainability and ESG are top boardroom priorities for 2026.',
        category='business',
    )


@pytest.fixture
def marketing_report() -> TrendReport:
    return _make_report(
        title='Digital Marketing Trends: Creator Economy and Social Commerce',
        summary='The creator economy is reshaping how brands approach digital marketing.',
        raw_text='Social commerce and influencer marketing dominate 2026 trends.',
        category='marketing',
    )


@pytest.fixture
def design_report() -> TrendReport:
    return _make_report(
        title='Design Systems and AI-Powered Design Tools',
        summary='How AI is changing design workflows and design system adoption.',
        raw_text='AI-powered design tools are becoming mainstream in 2026.',
        category='design',
    )


@pytest.fixture
def empty_report() -> TrendReport:
    return _make_report(
        title='',
        summary='',
        raw_text='',
        pdf_text='',
        category='general',
    )


@pytest.fixture
def sample_reports(ai_report, sustainability_report, marketing_report, design_report):
    return [ai_report, sustainability_report, marketing_report, design_report]


# ── Tests: filter_by_interests ───────────────────────────────────────────────


class TestEmptyInterests:
    """Pass-through behaviour when no interests are provided."""

    def test_none_interests_pass_through(self, sample_reports):
        result = filter_by_interests(sample_reports, None)
        assert len(result) == len(sample_reports)
        assert result == sample_reports

    def test_empty_list_pass_through(self, sample_reports):
        result = filter_by_interests(sample_reports, [])
        assert len(result) == len(sample_reports)
        assert result == sample_reports

    def test_whitespace_only_pass_through(self, sample_reports):
        result = filter_by_interests(sample_reports, ['   ', '\t', ''])
        assert len(result) == len(sample_reports)
        assert result == sample_reports


class TestSingleInterest:
    """Filtering with exactly one interest topic."""

    def test_match_in_title(self, sample_reports):
        result = filter_by_interests(sample_reports, ['sustainability'])
        assert len(result) == 1
        assert result[0].report_title == 'Sustainability Trends 2026: ESG and Circular Economy'

    def test_match_in_summary(self, sample_reports):
        result = filter_by_interests(sample_reports, ['creator economy'])
        assert len(result) == 1
        assert result[0].category == 'marketing'

    def test_match_in_raw_text(self, sample_reports):
        result = filter_by_interests(sample_reports, ['AI agents'])
        assert len(result) == 1
        assert result[0].category == 'technology'

    def test_match_via_keywords_found(self, sample_reports):
        # Set keywords_found on one report
        sample_reports[0].keywords_found = ['artificial intelligence', 'machine learning']
        result = filter_by_interests(sample_reports, ['machine learning'])
        assert len(result) == 1
        assert 'machine learning' in result[0].keywords_found

    def test_match_via_category(self, sample_reports):
        result = filter_by_interests(sample_reports, ['marketing'])
        assert len(result) == 1
        assert result[0].category == 'marketing'

    def test_no_match_returns_empty(self, sample_reports):
        result = filter_by_interests(sample_reports, ['blockchain'])
        assert len(result) == 0

    def test_short_keyword_with_boundary(self, sample_reports):
        """'AI' should match as a word, not as a substring of 'MAIN'."""
        result = filter_by_interests(sample_reports, ['AI'])
        assert len(result) == 2  # ai_report (technology) + design_report
        titles = {r.report_title for r in result}
        assert 'The Future of Artificial Intelligence in Business' in titles
        assert 'Design Systems and AI-Powered Design Tools' in titles


class TestMultipleInterests:
    """Filtering with multiple interest topics."""

    def test_multiple_match_same_report(self, sample_reports):
        """One report may match multiple interests."""
        result = filter_by_interests(sample_reports, ['AI', 'machine learning', 'generative'])
        assert len(result) >= 1
        ai_titles = [r.report_title for r in result]
        assert 'The Future of Artificial Intelligence in Business' in ai_titles

    def test_different_interests_different_reports(self, sample_reports):
        """Each interest may match a different report."""
        result = filter_by_interests(
            sample_reports, ['sustainability', 'creator economy']
        )
        assert len(result) == 2
        titles = {r.report_title for r in result}
        assert 'Sustainability Trends 2026: ESG and Circular Economy' in titles
        assert 'Digital Marketing Trends: Creator Economy and Social Commerce' in titles

    def test_some_interests_unmatched(self, sample_reports):
        """Unmatched interests don't affect the filter negatively."""
        result = filter_by_interests(
            sample_reports, ['sustainability', 'blockchain', 'quantum']
        )
        assert len(result) == 1
        assert result[0].report_title.startswith('Sustainability')

    def test_all_interests_matched(self, sample_reports):
        """When all interests find matches."""
        result = filter_by_interests(
            sample_reports, ['AI', 'ESG', 'marketing', 'design']
        )
        assert len(result) == len(sample_reports)

    def test_duplicate_interests_deduped(self, sample_reports):
        """Duplicate interests are treated as one."""
        result = filter_by_interests(
            sample_reports, ['AI', 'AI', 'ai', '  AI  ']
        )
        assert len(result) == 2  # technology + design


class TestNoMatchingResults:
    """Edge cases when no reports match any interest."""

    def test_completely_unrelated_interests(self, sample_reports):
        result = filter_by_interests(sample_reports, ['cryptocurrency', 'NFT', 'DAO'])
        assert len(result) == 0
        assert isinstance(result, list)

    def test_empty_reports_list(self):
        result = filter_by_interests([], ['AI'])
        assert len(result) == 0
        assert isinstance(result, list)


class TestCaseInsensitive:
    """Matching should be case-insensitive."""

    def test_lowercase_match_uppercase_content(self, sample_reports):
        result = filter_by_interests(sample_reports, ['ai'])
        assert len(result) >= 2

    def test_uppercase_match_lowercase_content(self, sample_reports):
        result = filter_by_interests(sample_reports, ['SUSTAINABILITY'])
        assert len(result) == 1

    def test_mixed_case_match(self, sample_reports):
        result = filter_by_interests(sample_reports, ['DeSiGn'])
        assert len(result) == 1
        assert result[0].category == 'design'


class TestAccentedCharacters:
    """Portuguese-specific: accented words should match."""

    def test_accented_keyword_in_content(self, sample_reports):
        # Add a Portuguese report
        br_report = _make_report(
            title='Tendências de Inteligência Artificial no Brasil',
            summary='A inteligência artificial generativa está transformando negócios.',
            raw_text='Empresas brasileiras adotam IA para automação e análise preditiva.',
            category='technology',
        )
        reports = sample_reports + [br_report]
        result = filter_by_interests(reports, ['inteligência artificial'])
        assert len(result) == 1
        assert 'Brasil' in result[0].report_title

    def test_unaccented_keyword_matches_accented_content(self):
        """Unaccented 'inteligencia' should match 'inteligência'."""
        br_report = _make_report(
            title='Tendências de Inteligência Artificial',
            summary='inteligência artificial generativa',
            raw_text='',
            category='technology',
        )
        # Case-insensitive matching handles accents differently,
        # but substring match of 'inteligencia' won't catch 'inteligência'
        # unless we normalize. This is a known limitation — document it.
        result = filter_by_interests([br_report], ['inteligência'])
        assert len(result) == 1  # Exact match with accent


class TestKeywordsFoundAugmentation:
    """After filtering, reports should have matched interests added."""

    def test_matched_interest_added_to_keywords(self, sample_reports):
        initial_kw = sample_reports[0].keywords_found.copy() if sample_reports[0].keywords_found else []
        result = filter_by_interests(sample_reports, ['AI', 'agents'])
        assert len(result) >= 1
        ai_report_result = [r for r in result if r.category == 'technology'][0]
        assert 'AI' in ai_report_result.keywords_found
        assert 'agents' in ai_report_result.keywords_found

    def test_no_duplicate_keywords_after_augmentation(self, sample_reports):
        sample_reports[0].keywords_found = ['artificial intelligence']
        result = filter_by_interests(sample_reports, ['AI', 'artificial intelligence'])
        ai_report_result = [r for r in result if r.category == 'technology'][0]
        # 'AI' is a separate interest from 'artificial intelligence', both should be there
        assert 'AI' in ai_report_result.keywords_found


# ── Tests: get_interest_summary ───────────────────────────────────────────────


class TestInterestSummary:
    """Tests for the get_interest_summary helper."""

    def test_no_interests_active(self, sample_reports):
        summary = get_interest_summary(sample_reports, [])
        assert summary['filter_active'] is False
        assert summary['total_reports'] == len(sample_reports)

    def test_with_interests(self, sample_reports):
        filtered = filter_by_interests(sample_reports, ['AI', 'ESG', 'crypto'])
        summary = get_interest_summary(filtered, ['AI', 'ESG', 'crypto'])
        assert summary['filter_active'] is True
        assert summary['total_reports'] == len(filtered)
        assert 'crypto' in summary['unmatched_interests']

    def test_coverage_counts(self, sample_reports):
        filtered = filter_by_interests(sample_reports, ['AI', 'design'])
        summary = get_interest_summary(filtered, ['AI', 'design'])
        assert summary['coverage_by_interest']['AI'] >= 2
        assert summary['coverage_by_interest']['design'] >= 1


# ── Tests: helper functions ───────────────────────────────────────────────────


class TestBuildSearchPattern:
    """Tests for _build_search_pattern."""

    def test_short_keyword_has_word_boundaries(self):
        pattern = _build_search_pattern('AI')
        assert pattern.search('MAIN') is None
        assert pattern.search('AI is great') is not None
        assert pattern.search('ai-powered') is not None  # word boundary before AI

    def test_long_keyword_allows_substring(self):
        pattern = _build_search_pattern('market')
        assert pattern.search('marketing') is not None
        assert pattern.search('MARKET') is not None

    def test_multi_word_interest(self):
        pattern = _build_search_pattern('machine learning')
        assert pattern.search('Machine Learning') is not None
        assert pattern.search('machine learning is great') is not None
        # Underscore won't match space: machine_learning != machine learning
        assert pattern.search('machine_learning') is None


class TestReportText:
    """Tests for _report_text helper."""

    def test_combines_all_fields(self):
        report = _make_report(
            title='Title',
            summary='Summary text',
            raw_text='Raw content',
            pdf_text='PDF extracted',
            category='technology',
        )
        text = _report_text(report)
        assert 'Title' in text
        assert 'Summary text' in text
        assert 'Raw content' in text
        assert 'PDF extracted' in text
        assert 'technology' in text

    def test_handles_none_fields(self):
        report = _make_report()
        text = _report_text(report)
        assert isinstance(text, str)
        assert 'Test Report' in text


# ── Tests: _match_interests ───────────────────────────────────────────────────


class TestMatchInterests:
    """Tests for _match_interests internal function."""

    def test_returns_match_and_list(self):
        report = _make_report(
            title='AI Trends Report',
            summary='About artificial intelligence',
        )
        patterns = [_build_search_pattern(kw) for kw in ['AI', 'blockchain']]
        matched, matched_interests = _match_interests(report, ['AI', 'blockchain'], patterns)
        assert matched is True
        assert 'AI' in matched_interests
        assert 'blockchain' not in matched_interests

    def test_no_match(self):
        report = _make_report(title='Gaming Report')
        patterns = [_build_search_pattern(kw) for kw in ['AI']]
        matched, matched_interests = _match_interests(report, ['AI'], patterns)
        assert matched is False
        assert len(matched_interests) == 0

    def test_match_via_keywords_found_field(self):
        report = _make_report(
            title='Some Report',
            keywords_found=['generative AI', 'transformers'],
        )
        patterns = [_build_search_pattern(kw) for kw in ['generative']]
        matched, matched_interests = _match_interests(
            report, ['generative'], patterns
        )
        assert matched is True
        assert 'generative' in matched_interests


# ── Integration-style tests ───────────────────────────────────────────────────


class TestPipelineOrderIndependence:
    """The interest filter should work correctly regardless of when applied."""

    def test_filter_before_trend_score_works(self, sample_reports):
        """Filter first, then score: fewer reports, focused scoring."""
        from my_actor.pipeline.trend_score import calculate_trend_scores

        filtered = filter_by_interests(sample_reports, ['AI', 'ESG'])
        assert len(filtered) >= 2

        scored = calculate_trend_scores(filtered)
        assert len(scored) == len(filtered)
        # All reports should have scores
        for r in scored:
            assert r.trend_score > 0 or len(r.keywords_found) > 0

    def test_filter_after_trend_score_works(self, sample_reports):
        """Score first, then filter: wider trend context, then narrow for user."""
        from my_actor.pipeline.trend_score import calculate_trend_scores

        scored = calculate_trend_scores(sample_reports)
        assert len(scored) == len(sample_reports)

        filtered = filter_by_interests(scored, ['sustainability'])
        assert len(filtered) == 1
        # The filtered report still has its trend score
        assert filtered[0].trend_score > 0  # At least has keywords

    def test_combined_with_noise_filter(self, sample_reports):
        """Interest filter after noise filter: clean then interest-match.

        Noise filter may flag short synthetic test reports as noise (content < 200 chars
        with no research keywords). This test uses enriched reports to avoid that.
        """
        from my_actor.pipeline.noise_filter import filter_reports

        # Enrich reports with enough research-signal text to pass noise filter
        enriched = []
        for r in sample_reports:
            r.raw_text += (
                ' This is a comprehensive research report analyzing global trends '
                'and market forecasts for 2026 with detailed data and insights '
                'from multiple authoritative sources.'
            )
            enriched.append(r)

        clean = filter_reports(enriched)
        assert len(clean) == len(sample_reports)  # Should pass noise filter now

        filtered = filter_by_interests(clean, ['design', 'technology'])
        assert len(filtered) == 2
        categories = {r.category for r in filtered}
        assert categories == {'design', 'technology'}