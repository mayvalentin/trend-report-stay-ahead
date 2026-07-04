"""UNESCO Reports Scraper.

Source: https://www.unesco.org/en/reports
Open access — uses dynamic React rendering. Must wait for report cards to load.
"""

import re
from typing import Optional
from my_actor.scrapers.base import BaseScraper, TrendReport


class UnescoScraper(BaseScraper):
    """Scrape UNESCO reports listing."""

    @property
    def source_name(self) -> str:
        return "UNESCO"

    @property
    def base_url(self) -> str:
        return "https://www.unesco.org/en/reports"

    @property
    def category(self) -> str:
        return "business"

    async def scrape(self) -> list[TrendReport]:
        """Scrape UNESCO reports."""
        reports = []
        page = await self.new_page()

        try:
            await page.goto(self.base_url, wait_until="domcontentloaded", timeout=60000)

            # Wait for dynamic content to render (React-based site)
            # UNESCO renders report cards with article tags or card-like elements
            await page.wait_for_timeout(5000)  # 5s for React to hydrate

            # Try to find report cards — UNESCO uses article/list patterns
            content = await page.content()

            # Extract all links that could be reports
            links = await page.locator(
                'a[href*="/reports/"], a[href*="/document/"], '
                'a[href*="unesdoc"], '
                'article a[href], .card a[href], [class*="card"] a[href], '
                '[class*="listing"] a[href], [class*="item"] a[href]'
            ).all()

            seen_urls = set()
            for link_el in links[: self.max_reports * 3]:
                try:
                    href = await link_el.get_attribute("href") or ""
                    text = self._clean_text(await link_el.text_content() or "")

                    if not href or not text or len(text) < 15:
                        continue

                    # Normalize URL
                    if href.startswith("/"):
                        href = f"https://www.unesco.org{href}"
                    elif not href.startswith("http"):
                        continue

                    # Skip non-report URLs
                    skip_patterns = ["javascript:", "#", "mailto:", "twitter.com", "facebook.com"]
                    if any(p in href for p in skip_patterns):
                        continue

                    if href in seen_urls:
                        continue
                    seen_urls.add(href)

                    # Try to find PDF link
                    pdf_url = re.findall(r'https?://[^"\'\\s]+\\.pdf', content)

                    report = TrendReport(
                        source_name=self.source_name,
                        source_url=self.base_url,
                        report_title=text[:200],
                        report_url=href,
                        category=self.category,
                        company_name="UNESCO",
                        download_url=pdf_url[0] if pdf_url else None,
                        raw_text=text,
                        report_date=self._extract_date(text),
                    )
                    reports.append(report)

                    if len(reports) >= self.max_reports:
                        break

                except Exception:
                    continue

        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"UNESCO scraper error: {e}")
        finally:
            await page.close()

        return reports