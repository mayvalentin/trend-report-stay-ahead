"""VML Future 100 Scraper.

Source: https://www.vml.com/pt/insight/the-future-100-2026
Annual trend report covering design, marketing, technology, and culture.
High production value. Portuguese + English versions available.
"""

import re
from my_actor.scrapers.base import BaseScraper, TrendReport


class VmlScraper(BaseScraper):
    """Scrape VML Future 100 trend report page."""

    @property
    def source_name(self) -> str:
        return "VML"

    @property
    def base_url(self) -> str:
        return "https://www.vml.com/pt/insight/the-future-100-2026"

    @property
    def category(self) -> str:
        return "marketing"

    async def scrape(self) -> list[TrendReport]:
        """Scrape VML Future 100 report."""
        reports = []
        page = await self.new_page()

        try:
            await page.goto(self.base_url, wait_until="networkidle", timeout=60000)

            content = await page.content()
            page_title = self._clean_text(await page.title() or "")

            # Try to find the main report download link
            download_links = await page.locator(
                'a[href$=".pdf"], a[download], '
                'a:has-text("download"), a:has-text("baixar"), '
                'a:has-text("PDF"), a:has-text("relatório completo"), '
                'a:has-text("full report")'
            ).all()

            if not download_links:
                # Fallback: find any prominent CTA button
                download_links = await page.locator(
                    '.cta a, .button a, [class*="btn"] a, '
                    '[class*="download"] a, [class*="cta"]'
                ).all()

            if download_links:
                for link_el in download_links[: self.max_reports]:
                    try:
                        href = await link_el.get_attribute("href")
                        text = self._clean_text(await link_el.text_content() or "")

                        if not href:
                            continue

                        if href.startswith("/"):
                            href = f"https://www.vml.com{href}"

                        report = TrendReport(
                            source_name=self.source_name,
                            source_url=self.base_url,
                            report_title=text or page_title or "The Future 100: 2026",
                            report_url=href,
                            category=self.category,
                            company_name="VML",
                            download_url=href if href.endswith(".pdf") else None,
                            raw_text=text or page_title,
                            report_date="2026",
                        )

                        # Try to get summary from page content
                        summary = await self._get_page_summary(page)
                        if summary:
                            report.summary = summary[:500]
                            report.raw_text = f"{report.raw_text} {summary}"

                        reports.append(report)

                    except Exception:
                        continue

            # Also extract any PDF URLs from the page source
            pdf_urls = re.findall(r'https?://[^"\'\\s]+\\.pdf', content)
            for url in pdf_urls:
                if not any(r.download_url == url for r in reports):
                    name = url.split("/")[-1].replace(".pdf", "").replace("-", " ").replace("_", " ")
                    reports.append(TrendReport(
                        source_name=self.source_name,
                        source_url=self.base_url,
                        report_title=f"VML Future 100: {name.strip().title()}",
                        report_url=url,
                        category=self.category,
                        company_name="VML",
                        download_url=url,
                        raw_text=name,
                        report_date="2026",
                    ))

            # If still nothing, create a report from the page content itself
            if not reports:
                summary = await self._get_page_summary(page)
                reports.append(TrendReport(
                    source_name=self.source_name,
                    source_url=self.base_url,
                    report_title=page_title or "The Future 100: 2026",
                    report_url=self.base_url,
                    category=self.category,
                    company_name="VML",
                    summary=summary[:500] if summary else "",
                    raw_text=summary or page_title,
                    report_date="2026",
                ))

        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"VML scraper error: {e}")
        finally:
            await page.close()

        return reports

    async def _get_page_summary(self, page) -> str:
        """Extract summary/description from the page content."""
        try:
            # Try meta description first
            meta = page.locator('meta[name="description"]')
            if await meta.count() > 0:
                desc = await meta.first.get_attribute("content")
                if desc:
                    return self._clean_text(desc)

            # Try main content paragraphs
            for selector in [
                "article p", "main p", ".content p",
                ".insight-content p", "[class*='content'] p",
            ]:
                paragraphs = await page.locator(selector).all()
                if paragraphs:
                    texts = []
                    for p in paragraphs[:5]:
                        t = self._clean_text(await p.text_content() or "")
                        if len(t) > 30:
                            texts.append(t)
                    if texts:
                        return " ".join(texts)

            return ""
        except Exception:
            return ""