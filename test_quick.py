"""Quick test — runs all scrapers and shows results."""
import asyncio
import json
from playwright.async_api import async_playwright
from my_actor.scrapers.unesco import UnescoScraper
from my_actor.scrapers.dni import DniScraper
from my_actor.scrapers.mit_sloan import MitSloanScraper
from my_actor.pipeline.noise_filter import filter_reports
from my_actor.pipeline.trend_score import calculate_trend_scores, get_trend_summary


async def test():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--disable-gpu", "--no-sandbox"])
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})

        scrapers = [
            ("DNI", DniScraper(context, max_reports=3)),
            ("UNESCO", UnescoScraper(context, max_reports=3)),
            ("MIT Sloan", MitSloanScraper(context, max_reports=3)),
        ]

        all_reports = []
        for label, scraper in scrapers:
            print(f"\n--- {label}: {scraper.source_name} ---")
            try:
                reports = await scraper.scrape()
                print(f"  Found: {len(reports)} reports")
                for r in reports:
                    print(f"  • {r.report_title[:80]}")
                    if r.download_url:
                        print(f"    ↳ PDF: {r.download_url[:80]}")
            except Exception as e:
                print(f"  ERROR: {e}")

            all_reports.extend(reports)

        # Pipeline
        clean = filter_reports(all_reports)
        scored = calculate_trend_scores(clean)
        summary = get_trend_summary(scored)

        print(f"\n{'='*50}")
        print(f"TOTAL: {len(clean)} reports from {summary['total_sources']} sources")
        print(f"Hot trends: {summary['hot_trends']}")
        print(f"Top keywords: {json.dumps(summary['top_keywords'][:5], indent=2)}")

        await context.close()

asyncio.run(test())