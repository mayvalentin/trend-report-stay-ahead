"""Globo Ads Insights Scraper.

Source: https://globoads.globo.com/conhecimento/globo-ads-insights/tendencias-2026
Brazilian media trends, Portuguese content. High relevance for BR market.
"""

from my_actor.scrapers.base import BaseScraper, TrendReport


class GloboAdsScraper(BaseScraper):
    """Scrape Globo Ads Insights trend reports."""

    @property
    def source_name(self) -> str:
        return "Globo Ads Insights"

    @property
    def base_url(self) -> str:
        return "https://globoads.globo.com/conhecimento/globo-ads-insights/tendencias-2026"

    @property
    def category(self) -> str:
        return "media"

    async def scrape(self) -> list[TrendReport]:
        """Scrape Globo Ads trend reports."""
        reports = []
        page = await self.new_page()

        try:
            await page.goto(self.base_url, wait_until="networkidle", timeout=60000)

            # Globo Ads uses a modern design — look for various card/listing patterns
            selectors = [
                "article",
                "[class*='card']",
                "[class*='post']",
                "[class*='article']",
                "[class*='insight']",
                "[class*='tendencia']",
                "section a[href]",
            ]

            cards = []
            for sel in selectors:
                found = await page.locator(sel).all()
                if len(found) >= 2:
                    cards = found
                    break

            for card in cards[: self.max_reports]:
                try:
                    title_el = card.locator(
                        "h1, h2, h3, h4, [class*='title'], [class*='heading'], strong"
                    ).first
                    title = self._clean_text(await title_el.text_content() or "")

                    link_el = card.locator("a[href]").first
                    link = await link_el.get_attribute("href") or ""

                    if not title or len(title) < 10:
                        continue

                    if link and link.startswith("/"):
                        link = f"https://globoads.globo.com{link}"

                    # Try to get a description paragraph
                    desc_el = card.locator("p").first
                    description = self._clean_text(await desc_el.text_content() or "")

                    report = TrendReport(
                        source_name=self.source_name,
                        source_url=self.base_url,
                        report_title=title,
                        report_url=link or self.base_url,
                        category=self.category,
                        summary=description[:500] if description else "",
                        company_name="Globo Ads",
                        raw_text=f"{title} {description}",
                        report_date=self._extract_date(f"{title} {description}"),
                    )

                    # Check detail page for more info
                    if link:
                        await self._enrich_from_detail(report, link)

                    reports.append(report)

                except Exception as e:
                    import logging
                    logging.getLogger(__name__).warning(
                        f"Globo Ads: failed to extract card: {e}"
                    )
                    continue

        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Globo Ads scraper error: {e}")
        finally:
            await page.close()

        return reports

    async def _enrich_from_detail(self, report: TrendReport, url: str) -> None:
        """Visit detail page to get more metadata."""
        try:
            detail_page = await self.context.new_page()
            await detail_page.goto(url, wait_until="domcontentloaded", timeout=30000)

            # Get better description
            desc_el = detail_page.locator(
                "p, .description, .content p, article p"
            ).first
            better_desc = self._clean_text(await desc_el.text_content() or "")
            if len(better_desc) > len(report.summary):
                report.summary = better_desc[:500]
                report.raw_text = better_desc

            # Check page source for PDF URLs
            import re
            content = await detail_page.content()
            pdf_urls = re.findall(r'https?://[^"\'\\s]+\\.pdf', content)
            if pdf_urls:
                report.download_url = pdf_urls[0]

            await detail_page.close()
        except Exception:
            pass