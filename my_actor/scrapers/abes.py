"""ABES Sector Data Scraper.

Source: https://abes.org.br/dados-do-setor/
Brazilian software/tech market data. Always free and open access. Portuguese.
"""

import re
from my_actor.scrapers.base import BaseScraper, TrendReport


class AbesScraper(BaseScraper):
    """Scrape ABES Brazilian software market reports."""

    @property
    def source_name(self) -> str:
        return "ABES"

    @property
    def base_url(self) -> str:
        return "https://abes.org.br/dados-do-setor/"

    @property
    def category(self) -> str:
        return "technology"

    async def scrape(self) -> list[TrendReport]:
        """Scrape ABES sector data page."""
        reports = []
        page = await self.new_page()

        try:
            await page.goto(self.base_url, wait_until="networkidle", timeout=60000)

            # ABES likely has a page with links to reports/PDFs
            # Strategy: find all links, filter for report-like content
            content = await page.content()

            # Get the main content area
            main_text = await page.locator(
                "main, article, .content, .entry-content, #content"
            ).first.text_content() or ""

            # Extract PDF links directly
            pdf_urls = re.findall(r'https?://[^"\'\\s]+\\.pdf', content)

            # Find all download/report links
            all_links = await page.locator(
                'a[href$=".pdf"], a[download], '
                'a:has-text("download"), a:has-text("baixar"), '
                'a:has-text("relatório"), a:has-text("estudo"), '
                'a:has-text("dados"), a:has-text("pesquisa")'
            ).all()

            for link_el in all_links[: self.max_reports]:
                try:
                    href = await link_el.get_attribute("href")
                    text = self._clean_text(await link_el.text_content() or "")

                    if not href:
                        continue

                    if href.startswith("/"):
                        href = f"https://abes.org.br{href}"

                    report = TrendReport(
                        source_name=self.source_name,
                        source_url=self.base_url,
                        report_title=text or "Dados do Setor — ABES",
                        report_url=href,
                        category=self.category,
                        company_name="ABES — Associação Brasileira das Empresas de Software",
                        download_url=href if href.endswith(".pdf") else None,
                        raw_text=text,
                        report_date=self._extract_date(f"{text} {main_text[:200]}"),
                    )
                    reports.append(report)

                except Exception:
                    continue

            # If no structured links found, use raw PDF URLs
            if not reports and pdf_urls:
                for url in pdf_urls[: self.max_reports]:
                    name = url.split("/")[-1]
                    name = re.sub(r'\.pdf$', '', name, flags=re.IGNORECASE)
                    name = name.replace("-", " ").replace("_", " ").replace(".", " ")
                    reports.append(TrendReport(
                        source_name=self.source_name,
                        source_url=self.base_url,
                        report_title=f"ABES: {name.strip().title()}",
                        report_url=url,
                        category=self.category,
                        company_name="ABES",
                        download_url=url,
                        raw_text=name,
                    ))

        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"ABES scraper error: {e}")
        finally:
            await page.close()

        return reports