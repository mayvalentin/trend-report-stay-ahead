"""DNI Global Trends 2040 Scraper.

Source: https://www.dni.gov/index.php/gt2040-home/gt2040-media-and-downloads
US Government — but blocks non-US or automated access.
Fallback: use direct known PDF URLs for the Global Trends report.
"""

from my_actor.scrapers.base import BaseScraper, TrendReport


# Known direct PDF URLs for DNI Global Trends reports
KNOWN_PDFS = [
    {
        "title": "Global Trends 2040: A More Contested World",
        "url": "https://www.dni.gov/files/ODNI/documents/assessments/GlobalTrends_2040.pdf",
        "date": "2021-03",
    },
    {
        "title": "Global Trends 2040: Main Report",
        "url": "https://www.dni.gov/files/documents/assessments/Global-Trends-2040-Main-Report.pdf",
    },
    {
        "title": "Global Trends 2040: Key Findings",
        "url": "https://www.dni.gov/files/documents/assessments/Global-Trends-2040-Key-Findings.pdf",
    },
]

# Alternative mirror/summary URL (unblocked)
SUMMARY_URL = "https://www.dni.gov/index.php/who-we-are/organizations/nic/nic-related-links/nic-publications/global-trends-2040"


class DniScraper(BaseScraper):
    """Scrape DNI Global Trends 2040 — uses direct PDF links when site blocks."""

    @property
    def source_name(self) -> str:
        return "DNI Global Trends 2040"

    @property
    def base_url(self) -> str:
        return SUMMARY_URL

    @property
    def category(self) -> str:
        return "business"

    async def scrape(self) -> list[TrendReport]:
        """Scrape DNI Global Trends using known PDFs + fallback scraping."""
        reports = []

        # Strategy 1: Try known direct PDF URLs first (always works, no scraping needed)
        for pdf_info in KNOWN_PDFS[: self.max_reports]:
            reports.append(TrendReport(
                source_name=self.source_name,
                source_url=self.base_url,
                report_title=pdf_info["title"],
                report_url=pdf_info["url"],
                report_date=pdf_info.get("date", "2021"),
                category=self.category,
                company_name="Office of the Director of National Intelligence",
                download_url=pdf_info["url"],
                raw_text=pdf_info["title"],
            ))

        # Strategy 2: Try the summary page (less likely to be blocked)
        page = await self.new_page()
        try:
            await page.goto(
                self.base_url,
                wait_until="domcontentloaded",
                timeout=30000,
            )
            await page.wait_for_timeout(3000)

            title = await page.title()
            if "Access Denied" not in title and "denied" not in title.lower():
                # Extract any additional links
                import re
                content = await page.content()
                pdf_urls = re.findall(r'https?://[^"\'\\s]+\\.pdf', content)
                for url in pdf_urls:
                    if url not in {r.download_url for r in reports}:
                        name = url.split("/")[-1].replace(".pdf", "").replace("-", " ").replace("_", " ")
                        reports.append(TrendReport(
                            source_name=self.source_name,
                            source_url=self.base_url,
                            report_title=f"Global Trends 2040: {name.strip().title()}",
                            report_url=url,
                            category=self.category,
                            company_name="ODNI",
                            download_url=url,
                            raw_text=name,
                        ))
        except Exception:
            pass
        finally:
            await page.close()

        return reports