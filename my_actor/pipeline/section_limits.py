"""Section and page limits for PDF generation.

Ensures:
- Max 3 reports per source section
- Total PDF cap of 24 pages (cover + TOC + trend summary + opportunities ≈ 4 pages fixed)
- Remaining pages distributed across source sections
"""

MAX_PAGES_PER_SECTION = 3
MAX_TOTAL_PAGES = 24
FIXED_PAGES = 4  # cover + TOC + trend summary + opportunities


def group_by_source(reports: list) -> dict[str, list]:
    """Group reports by source_name for sectioned PDF output."""
    grouped: dict[str, list] = {}
    for r in reports:
        grouped.setdefault(r.source_name, []).append(r)
    for reports_list in grouped.values():
        reports_list.sort(key=lambda r: r.trend_score, reverse=True)
    return grouped


def limit_reports_per_source(reports: list) -> list:
    """
    Apply section/page budget to reports.
    
    Strategy:
    1. Cap 3 reports per source
    2. If total pages would exceed MAX_TOTAL_PAGES, trim lowest-scored
       reports across ALL sources to fit
    3. Reports already sorted by trend_score descending from pipeline
    """
    if not reports:
        return reports

    # Step 1: Cap per source
    grouped = group_by_source(reports)
    capped = []
    for source_reports in grouped.values():
        capped.extend(source_reports[:MAX_PAGES_PER_SECTION])

    # Step 2: Total page budget
    # Each source = 1 page header + 1 page per report = (1 + n) pages per source
    # Fixed pages: cover(1) + TOC(1) + trend summary(1) + opportunities(1) = 4
    available_pages = MAX_TOTAL_PAGES - FIXED_PAGES

    grouped_capped = group_by_source(capped)
    total_pages = sum(1 + len(reports_list) for reports_list in grouped_capped.values())

    if total_pages <= available_pages:
        return capped

    # Need to trim — remove lowest-scored reports across all sources
    # (reports already sorted by trend_score, last = lowest)
    while total_pages > available_pages and len(capped) > 1:
        # Remove the lowest-scored report
        capped.pop()
        grouped_capped = group_by_source(capped)
        total_pages = sum(1 + len(reports_list) for reports_list in grouped_capped.values())

    return capped


def get_section_summary(reports: list) -> dict:
    """Build a per-source section summary for the PDF builder.

    Returns:
        dict with:
          - sections: list of {source_name, reports, page_count}
          - total_reports, total_sources, omitted_count
    """
    grouped = group_by_source(reports)

    sections: list[dict] = []
    omitted_count = 0

    for source_name in sorted(grouped.keys()):
        source_reports = grouped[source_name]
        kept = source_reports[:MAX_PAGES_PER_SECTION]
        omitted = source_reports[MAX_PAGES_PER_SECTION:]
        omitted_count += len(omitted)

        sections.append({
            "source_name": source_name,
            "reports": kept,
            "page_count": len(kept),
            "total_reports": len(source_reports),
            "omitted_count": len(omitted),
        })

    return {
        "sections": sections,
        "total_reports": len(reports),
        "total_sources": len(sections),
        "omitted_count": omitted_count,
        "per_source_limit": MAX_PAGES_PER_SECTION,
    }