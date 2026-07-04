"""Interest filter: restrict reports to user-defined interest topics.

Filters TrendReport items by matching user-provided interest keywords against
report content (title, summary, body text, PDF text, keywords_found, category).
When no interests are provided, acts as a pass-through (returns all reports).
"""

import re
import logging
from my_actor.scrapers.base import TrendReport

logger = logging.getLogger(__name__)

# Minimum keyword length to use substring matching (shorter = word-boundary only)
_MIN_SUBSTRING_LEN = 4


def _build_search_pattern(interest: str) -> re.Pattern:
    """Build a case-insensitive regex pattern for a single interest keyword.

    For short keywords (< 4 chars like "AI", "5G", "IoT"), requires word
    boundaries to avoid matching substrings inside unrelated words.
    For longer keywords, allows substring matching.

    Args:
        interest: A single interest keyword/topic string.

    Returns:
        Compiled regex pattern for case-insensitive matching.
    """
    escaped = re.escape(interest.strip())
    if len(interest.strip()) < _MIN_SUBSTRING_LEN:
        return re.compile(rf'\b{escaped}\b', re.IGNORECASE)
    else:
        return re.compile(escaped, re.IGNORECASE)


def _report_text(report: TrendReport) -> str:
    """Extract all searchable text from a report.

    Combines the most content-rich fields for matching.

    Args:
        report: A TrendReport instance.

    Returns:
        Concatenated normalized text for keyword matching.
    """
    parts = [
        report.report_title or '',
        report.summary or '',
        report.raw_text or '',
        report.pdf_text or '',
        report.category or '',
    ]
    return ' '.join(parts)


def _match_interests(
    report: TrendReport,
    interests: list[str],
    patterns: list[re.Pattern],
) -> tuple[bool, list[str]]:
    """Check whether a report matches any user interest.

    Performs matching against both the combined text and the existing
    keywords_found field.

    Args:
        report: The TrendReport to evaluate.
        interests: Original interest strings (for reporting).
        patterns: Pre-compiled regex patterns (1:1 with interests).

    Returns:
        Tuple of (matched: bool, matched_interests: list[str]).
    """
    text = _report_text(report)

    matched = []
    for i, pattern in enumerate(patterns):
        if pattern.search(text):
            matched.append(interests[i])
            continue
        # Also check against keywords_found for concept-level matches
        for kw in report.keywords_found:
            if pattern.search(kw):
                matched.append(interests[i])
                break

    return len(matched) > 0, matched


def filter_by_interests(
    reports: list[TrendReport],
    user_interests: list[str],
) -> list[TrendReport]:
    """Filter reports to those matching at least one user interest topic.

    When `user_interests` is empty or None, returns all reports unchanged
    (pass-through mode — no filtering applied).

    Args:
        reports: List of TrendReport items to filter.
        user_interests: List of interest keywords/topics from the user
                        (e.g. ['AI', 'sustentabilidade', 'marketing digital']).

    Returns:
        Filtered list of TrendReport items. Each report's keywords_found
        is augmented with the interests that matched it.
    """
    if not user_interests:
        logger.info('Interest filter: no interests defined, pass-through mode')
        return reports

    # Deduplicate and strip whitespace
    interests = list(dict.fromkeys(
        kw.strip() for kw in user_interests if kw and kw.strip()
    ))

    if not interests:
        logger.info('Interest filter: empty after cleanup, pass-through mode')
        return reports

    # Pre-compile patterns
    patterns = [_build_search_pattern(kw) for kw in interests]

    included: list[TrendReport] = []
    excluded_count = 0
    total_matched_interests: set[str] = set()

    for report in reports:
        matched, matched_interests = _match_interests(report, interests, patterns)
        if matched:
            # Augment keywords_found with matched user interests
            new_keywords = list(dict.fromkeys(report.keywords_found + matched_interests))
            report.keywords_found = new_keywords
            included.append(report)
            total_matched_interests.update(matched_interests)
        else:
            excluded_count += 1

    logger.info(
        f'Interest filter: kept {len(included)}/{len(reports)} reports '
        f'(excluded {excluded_count}), '
        f'matched interests: {sorted(total_matched_interests)}'
    )

    return included


def get_interest_summary(
    included: list[TrendReport],
    user_interests: list[str],
) -> dict:
    """Generate a summary of interest-filtering results.

    Args:
        included: Filtered list of TrendReport items.
        user_interests: Original user interest keywords.

    Returns:
        Dict with filter statistics.
    """
    if not user_interests:
        return {
            'filter_active': False,
            'interests_applied': 0,
            'interests_matched': 0,
            'unmatched_interests': [],
            'total_reports': len(included),
            'message': 'No interest filter applied (pass-through)',
        }

    interest_counts = {kw: 0 for kw in user_interests if kw and kw.strip()}
    for report in included:
        for kw in report.keywords_found:
            if kw in interest_counts:
                interest_counts[kw] += 1

    matched_count = sum(1 for count in interest_counts.values() if count > 0)

    return {
        'filter_active': True,
        'total_reports': len(included),
        'interests_applied': len(interest_counts),
        'interests_matched': matched_count,
        'coverage_by_interest': interest_counts,
        'unmatched_interests': [
            kw for kw, count in interest_counts.items() if count == 0
        ],
        'message': (
            f'Filtered by {len(interest_counts)} interests: '
            f'{len(included)} reports matched'
        ),
    }