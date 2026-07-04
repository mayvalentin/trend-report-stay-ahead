"""Trend Score Engine: cross-reference terms across sources to identify hot trends."""

from collections import Counter
from my_actor.config import DEFAULT_KEYWORDS
from my_actor.scrapers.base import TrendReport


def calculate_trend_scores(
    reports: list[TrendReport],
    custom_keywords: dict[str, list[str]] | None = None,
) -> list[TrendReport]:
    """
    Calculate Trend Score for each report by cross-referencing keywords
    across different sources in the same period.

    How it works:
    1. Flatten all keywords (default + custom) into a searchable list
    2. For each keyword, track which sources mention it
    3. A keyword is 'hot_trend' if it appears in ≥2 different sources
    4. Score = (unique_sources_with_term / total_unique_sources) × frequency

    Result: Each TrendReport gets a trend_score (0.0–1.0+) and trend_tags.
    """
    if not reports:
        return reports

    # Merge keywords
    keywords = dict(DEFAULT_KEYWORDS)
    if custom_keywords:
        for cat, words in custom_keywords.items():
            if cat in keywords:
                keywords[cat].extend(words)
            else:
                keywords[cat] = list(words)

    # Flatten: (category, lowercase_keyword)
    flat_keywords: list[tuple[str, str]] = []
    for cat, words in keywords.items():
        seen = set()
        for w in words:
            w_lower = w.lower().strip()
            if w_lower and w_lower not in seen:
                seen.add(w_lower)
                flat_keywords.append((cat, w_lower))

    # Count keyword occurrences across sources
    term_sources: dict[str, set[str]] = {}
    for _, kw in flat_keywords:
        term_sources[kw] = set()

    for report in reports:
        text = f"{report.report_title} {report.summary} {report.raw_text} {report.pdf_text}".lower()
        found_in_report = []
        for cat, kw in flat_keywords:
            if kw in text:
                term_sources[kw].add(report.source_name)
                found_in_report.append(kw)
        report.keywords_found = list(set(found_in_report))

    total_unique_sources = len({r.source_name for r in reports}) or 1

    for report in reports:
        score = 0.0
        tags: list[str] = []
        for kw in report.keywords_found:
            sources_count = len(term_sources.get(kw, set()))
            if sources_count >= 2:
                tags.append("hot_trend")
                score += (sources_count / total_unique_sources) * 2.0
            else:
                tags.append("emerging")
                score += (1.0 / total_unique_sources)

        report.trend_score = round(score, 3)
        report.trend_tags = list(set(tags))

    # Sort by score descending
    reports.sort(key=lambda r: r.trend_score, reverse=True)
    return reports


def get_hot_trends(reports: list[TrendReport]) -> list[dict]:
    """Extract hot trends with source attribution for summary reporting."""
    trends = []
    for r in reports:
        if "hot_trend" in r.trend_tags:
            for kw in r.keywords_found:
                trends.append({
                    "keyword": kw,
                    "source": r.source_name,
                    "report": r.report_title,
                    "category": r.category,
                    "score": r.trend_score,
                })
    return sorted(trends, key=lambda x: x["score"], reverse=True)


def get_trend_summary(reports: list[TrendReport]) -> dict:
    """Generate a summary of trend analysis results."""
    if not reports:
        return {
            "total_reports": 0, "total_sources": 0,
            "hot_trends": 0, "emerging": 0,
            "top_keywords": [], "top_reports": [],
        }

    hot = [r for r in reports if "hot_trend" in r.trend_tags]
    emerging = [r for r in reports if "emerging" in r.trend_tags and "hot_trend" not in r.trend_tags]

    keyword_counts = Counter()
    for r in reports:
        for kw in r.keywords_found:
            keyword_counts[kw] += 1

    return {
        "total_reports": len(reports),
        "hot_trends": len(hot),
        "emerging": len(emerging),
        "top_keywords": keyword_counts.most_common(20),
        "total_sources": len({r.source_name for r in reports}),
        "top_reports": [
            {"title": r.report_title, "source": r.source_name, "score": r.trend_score}
            for r in reports[:5]
        ],
    }