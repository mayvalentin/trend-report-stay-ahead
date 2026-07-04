"""Trend Report — Stay Ahead: Main Actor Entry Point.

Orchestrates the full pipeline:
1. Read input configuration
2. Initialize and run source scrapers
3. Download PDFs and extract full text (when downloadPdfs=True)
4. Apply noise filter
5. Apply category filter (if categories input provided)
6. Apply interest filter (if userInterests input provided)
7. Calculate Trend Scores
8. Apply section/page limits (max 1 section, 3 pages per source)
9. Generate PDF report
10. Push data to dataset and key-value store
11. Handle monitoring mode (checkNewOnly)
"""

import asyncio
from datetime import datetime

from apify import Actor

from my_actor.config import SOURCES
from my_actor.scrapers.base import TrendReport
from my_actor.scrapers.unesco import UnescoScraper
from my_actor.scrapers.dni import DniScraper
from my_actor.scrapers.mit_sloan import MitSloanScraper
from my_actor.scrapers.globo_ads import GloboAdsScraper
from my_actor.scrapers.abes import AbesScraper
from my_actor.scrapers.vml import VmlScraper
from my_actor.scrapers.wgsn import WgsnScraper
from my_actor.scrapers.livemkt import LiveMktScraper
from my_actor.scrapers.euromonitor import EuromonitorScraper
from my_actor.scrapers.iqvia import IqviaScraper
from my_actor.scrapers.hubspot import HubspotScraper
from my_actor.scrapers.mercer import MercerScraper
from my_actor.scrapers.mintel import MintelScraper
from my_actor.scrapers.manpowergroup import ManpowerGroupScraper
from my_actor.scrapers.deloitte import DeloitteScraper
from my_actor.pipeline.noise_filter import filter_reports
from my_actor.pipeline.pdf_downloader import download_pdf_texts
from my_actor.pipeline.interest_filter import filter_by_interests, get_interest_summary
from my_actor.pipeline.trend_score import calculate_trend_scores, get_trend_summary
from my_actor.pipeline.section_limits import limit_reports_per_source
from my_actor.pipeline.topic_classifier import ClassificationPipeline
from my_actor.pdf_generator import PdfBuilder

# Available scraper classes mapped by config key
SCRAPER_REGISTRY = {
    "unesco": UnescoScraper,
    "dni": DniScraper,
    "mit_sloan": MitSloanScraper,
    "globo_ads": GloboAdsScraper,
    "abes": AbesScraper,
    "vml": VmlScraper,
    "wgsn": WgsnScraper,
    "livemkt": LiveMktScraper,
    "euromonitor": EuromonitorScraper,
    "iqvia": IqviaScraper,
    "hubspot": HubspotScraper,
    "mercer": MercerScraper,
    "mintel": MintelScraper,
    "manpowergroup": ManpowerGroupScraper,
    "deloitte": DeloitteScraper,
}

# Track which reports we've seen (for checkNewOnly mode)
LAST_RUN_STATE_KEY = "last_run_state.json"


async def main() -> None:
    """Main Actor entry point."""
    async with Actor:

        # ── Input ────────────────────────────────────────────
        actor_input = await Actor.get_input() or {}

        selected_sources: list[str] = actor_input.get("sources", [])
        max_reports = actor_input.get("maxReportsPerSource", 5)
        check_new_only = actor_input.get("checkNewOnly", False)
        output_language = actor_input.get("outputLanguage", "pt")
        generate_pdf = actor_input.get("generatePdf", True)
        custom_keywords = actor_input.get("trendKeywords", [])
        categories_filter: list[str] = actor_input.get("categories", [])
        user_interests: list[str] = actor_input.get("userInterests", [])
        download_pdfs = actor_input.get("downloadPdfs", True)

        # Determine which sources to scrape
        if not selected_sources:
            selected_sources = list(SCRAPER_REGISTRY.keys())

        Actor.log.info(
            f"Starting Trend Report — Stay Ahead\n"
            f"  Sources: {', '.join(selected_sources)}\n"
            f"  Max reports/source: {max_reports}\n"
            f"  Check new only: {check_new_only}\n"
            f"  Language: {output_language}\n"
            f"  Generate PDF: {generate_pdf}"
        )

        # ── Load previous state (for monitoring mode) ────────
        previous_state = {}
        if check_new_only:
            try:
                previous_state = await Actor.get_value(LAST_RUN_STATE_KEY) or {}
                Actor.log.info(
                    f"Monitoring mode: loaded previous state with "
                    f"{len(previous_state)} known report URLs"
                )
            except Exception:
                Actor.log.info("Monitoring mode: no previous state found, "
                               "treating all as new")

        # ── Scrape all sources ───────────────────────────────
        Actor.log.info("Launching Playwright browser...")
        all_reports: list[TrendReport] = []

        from playwright.async_api import async_playwright
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                headless=Actor.configuration.headless,
                args=["--disable-gpu", "--no-sandbox"],
            )
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1920, "height": 1080},
            )

            for source_key in selected_sources:
                if source_key not in SCRAPER_REGISTRY:
                    Actor.log.warning(f"Unknown source: {source_key}, skipping")
                    continue

                scraper_class = SCRAPER_REGISTRY[source_key]
                scraper = scraper_class(context, max_reports=max_reports)

                Actor.log.info(f"Scraping {scraper.source_name}...")
                try:
                    reports = await scraper.scrape()
                    Actor.log.info(
                        f"  {scraper.source_name}: {len(reports)} reports found"
                    )

                    # Monitoring: filter out already-seen reports
                    if check_new_only and previous_state:
                        new_reports = []
                        for r in reports:
                            if r.report_url not in previous_state:
                                new_reports.append(r)
                        Actor.log.info(
                            f"  Monitoring: {len(new_reports)}/{len(reports)} "
                            f"new reports"
                        )
                        reports = new_reports

                    all_reports.extend(reports)

                except Exception as e:
                    Actor.log.error(f"  {scraper.source_name}: failed — {e}")

            await context.close()

        Actor.log.info(f"Total raw reports: {len(all_reports)}")

        # ── PDF Download & Text Extraction ──────────────────
        all_reports = await download_pdf_texts(all_reports, download_pdfs)
        # Count how many reports got PDF text
        pdf_text_count = sum(1 for r in all_reports if r.pdf_text)
        Actor.log.info(f"PDFs processed: {pdf_text_count} reports have extracted text")

        # ── Noise Filter ─────────────────────────────────────
        all_reports = filter_reports(all_reports)
        Actor.log.info(f"After noise filter: {len(all_reports)} reports")

        # ── Category Filter ──────────────────────────────────
        if categories_filter:
            before_cat = len(all_reports)
            all_reports = [
                r for r in all_reports
                if r.category in categories_filter
            ]
            Actor.log.info(
                f"After category filter ({', '.join(categories_filter)}): "
                f"{len(all_reports)}/{before_cat} reports"
            )

        # ── Interest Filter ────────────────────────────────
        # Apply BEFORE section limits. Correct order: filter interests first,
        # then apply per-source limits. If reversed (limit first, then filter),
        # sources with lots of irrelevant high-scored content would discard all
        # relevant lower-scored content — losing reports the user cares about.
        # See TestInterestFilterAndSectionLimitsCombined for proof.
        if user_interests:
            before_interest = len(all_reports)
            all_reports = filter_by_interests(all_reports, user_interests)
            interest_summary = get_interest_summary(all_reports, user_interests)
            Actor.log.info(
                f"After interest filter: {len(all_reports)}/{before_interest} "
                f"reports ({interest_summary['interests_applied']} interests applied)"
            )
            if interest_summary.get('unmatched_interests'):
                Actor.log.info(
                    f"  Unmatched interests: "
                    f"{', '.join(interest_summary['unmatched_interests'])}"
                )

        # ── Trend Score ──────────────────────────────────────
        # Build custom keywords dict from input
        custom_kw = None
        if custom_keywords:
            custom_kw = {"custom": custom_keywords}

        all_reports = calculate_trend_scores(all_reports, custom_kw)
        trend_summary = get_trend_summary(all_reports)

        Actor.log.info(
            f"Trend analysis: {trend_summary['hot_trends']} hot trends, "
            f"{trend_summary['emerging']} emerging"
        )

        # ── Topic Classification & Persistence Pipeline ──────
        # Uses the data model from schema.sql (7 tables, 3 views).
        # After each run, topics accumulate across runs, enabling:
        #   - Cross-source trend detection
        #   - Time-series momentum tracking
        #   - Priority ranking for PDF generation
        run_id = f"run-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        db_path = "/tmp/trend_report_topics.db"

        Actor.log.info(f"Initializing classification pipeline (run: {run_id})...")
        pipeline = ClassificationPipeline(db_path=db_path)
        pipeline.open()
        pipeline.start_run(run_id, sources_requested=len(selected_sources))

        # Group reports by source for proper attribution
        from collections import defaultdict
        reports_by_source: dict[str, list] = defaultdict(list)
        for r in all_reports:
            # Map report source_name to source_id slug
            source_slug = r.source_name.lower().replace(" ", "_").replace("-", "_")
            reports_by_source[source_slug].append(r)

        # Process each source's reports through the classifier → tracker
        total_detections = 0
        for source_slug, source_reports in reports_by_source.items():
            try:
                result = pipeline.process_source(
                    source_id=source_slug,
                    reports=source_reports,
                    run_id=run_id,
                )
                total_detections += result.keyword_count
            except Exception as e:
                Actor.log.error(
                    f"Classification failed for {source_slug}: {e}"
                )
                pipeline.tracker._run_stats["sources_failed"] += 1

        # Finalize: recalculate metrics, update trend statuses, rank topics
        pipeline_summary = pipeline.finish_run(run_id)

        Actor.log.info(
            f"Classification pipeline: {total_detections} keyword detections, "
            f"{pipeline_summary['hot_topics_count']} hot topics, "
            f"{len(pipeline_summary['new_topics'])} new topics this run"
        )

        if pipeline_summary.get("cross_source_trends"):
            cross_count = len(pipeline_summary["cross_source_trends"])
            Actor.log.info(
                f"Cross-source trends: {cross_count} topics detected in "
                f"multiple sources"
            )

        if pipeline_summary.get("priority_topics"):
            top_3 = pipeline_summary["priority_topics"][:3]
            Actor.log.info(
                "Top priority topics: " +
                ", ".join(
                    f"{p['topic']} ({p['priority']}, score={p['score']})"
                    for p in top_3
                )
            )

        pipeline.close()

        # ── Section/Page Limits ──────────────────────────────
        before_limit = len(all_reports)
        all_reports = limit_reports_per_source(all_reports)
        Actor.log.info(
            f"Section/page limits applied: {len(all_reports)}/{before_limit} "
            f"reports kept (max 3 per source)"
        )

        # ── Push to Dataset ──────────────────────────────────
        for report in all_reports:
            await Actor.push_data(report.to_dict())

        Actor.log.info(f"Pushed {len(all_reports)} reports to dataset")

        # ── Generate PDF ─────────────────────────────────────
        if generate_pdf and all_reports:
            Actor.log.info("Generating PDF report...")
            try:
                builder = PdfBuilder(all_reports, language=output_language)
                pdf_bytes = builder.build()

                # Store PDF in key-value store
                pdf_key = f"trend_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
                await Actor.set_value(pdf_key, pdf_bytes, content_type="application/pdf")
                # Also store as "latest" for easy access
                await Actor.set_value("trend_report_latest.pdf", pdf_bytes,
                                     content_type="application/pdf")

                Actor.log.info(
                    f"PDF generated: {pdf_key} ({len(pdf_bytes) / 1024:.1f} KB)"
                )
            except Exception as e:
                Actor.log.error(f"PDF generation failed: {e}")

        # ── Save state for next monitoring run ───────────────
        if check_new_only or True:  # Always save state for next run
            current_state = {r.report_url: r.scraped_at for r in all_reports}
            # Merge with previous state (don't lose old URLs)
            merged_state = {**previous_state, **current_state}
            await Actor.set_value(LAST_RUN_STATE_KEY, merged_state)
            Actor.log.info(f"Saved state: {len(merged_state)} known report URLs")

        # ── Summary ──────────────────────────────────────────
        summary_message = (
            f"✅ Trend Report — Stay Ahead completed\n"
            f"   📊 {len(all_reports)} reports from "
            f"{trend_summary['total_sources']} sources\n"
            f"   🔥 {trend_summary['hot_trends']} hot trends\n"
            f"   🌱 {trend_summary['emerging']} emerging\n"
        )

        # Add classification pipeline results to summary
        if 'pipeline_summary' in dir():
            hot_topics = pipeline_summary.get('hot_topics_count', 0)
            cross_trends = pipeline_summary.get('cross_source_trends', [])
            priority_topics = pipeline_summary.get('priority_topics', [])
            new_topics = pipeline_summary.get('new_topics', [])

            summary_message += (
                f"   🏷️  {hot_topics} classified hot topics "
                f"({len(new_topics)} new)\n"
            )
            if cross_trends:
                summary_message += (
                    f"   🔗 {len(cross_trends)} cross-source trends\n"
                )
            if priority_topics:
                top_3 = [p['topic'] for p in priority_topics[:3]]
                summary_message += (
                    f"   ⭐ Top: {', '.join(top_3)}\n"
                )

        if generate_pdf:
            summary_message += f"   📄 PDF generated and stored\n"
        summary_message += (
            f"   🔗 View results in Apify Console → Dataset tab"
        )

        Actor.log.info(summary_message)
        await Actor.exit()