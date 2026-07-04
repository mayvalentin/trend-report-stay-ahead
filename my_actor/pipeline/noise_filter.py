"""Noise filter: remove sponsored content, press releases, and job postings."""

import re
from my_actor.config import SPONSORED_PATTERNS, RESEARCH_PATTERNS
from my_actor.scrapers.base import TrendReport


def is_noise(report: TrendReport) -> bool:
    """
    Check if a report looks like noise/sponsored/job-posting content.
    
    Uses heuristics: if sponsored patterns outweigh research patterns,
    and the content is short or lacks research indicators, it's noise.
    """
    text = f"{report.report_title} {report.summary} {report.raw_text} {report.pdf_text}"

    if not text.strip():
        return True

    research_score = sum(1 for p in RESEARCH_PATTERNS if re.search(p, text))
    sponsored_score = sum(1 for p in SPONSORED_PATTERNS if re.search(p, text))

    # Strong sponsored signal with no research signal = noise
    # BUT if the report has a valid download URL (PDF), it's likely legitimate research
    if sponsored_score > 0 and research_score == 0:
        if not report.download_url:
            return True

    # Very short content (< 200 chars) with no research indicators
    # BUT if the report has a valid download URL (PDF), it's likely legitimate research
    if len(text) < 200 and research_score == 0:
        if not report.download_url:
            return True

    # Overwhelming sponsored signal
    if sponsored_score >= 3 and research_score <= 1:
        return True

    # Empty or placeholder title
    empty_titles = {"untitled", "sem título", "no title", "", "undefined", "null"}
    if report.report_title.lower().strip() in empty_titles:
        return True

    return False


def filter_reports(reports: list[TrendReport]) -> list[TrendReport]:
    """
    Filter out noise reports. Returns only genuine trend/research reports.
    Marks filtered reports with is_sponsored=True for logging.
    """
    clean = []
    noise_count = 0
    for r in reports:
        r.is_sponsored = is_noise(r)
        if not r.is_sponsored:
            clean.append(r)
        else:
            noise_count += 1

    if noise_count > 0:
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"Noise filter: removed {noise_count}/{len(reports)} reports")

    return clean