"""MIT Sloan Review Brasil Scraper.

Source: https://mitsloanreview.com.br/estudos-e-pesquisas/
Academic content, Portuguese. Has cookie banner that must be dismissed first.
"""

import re
from my_actor.scrapers.base import BaseScraper, TrendReport


class MitSloanScraper(BaseScraper):
    """Scrape MIT Sloan Review Brasil research page."""

    @property
    def source_name(self) -> str:
        return "MIT Sloan Review Brasil"

    @property
    def base_url(self) -> str:
        return "https://mitsloanreview.com.br/estudos-e-pesquisas/"

    @property
    def category(self) -> str:
        return "business"

    async def scrape(self) -> list[TrendReport]:
        """Scrape MIT Sloan Review research studies."""
        reports = []
        page = await self.new_page()

        try:
            await page.goto(self.base_url, wait_until="domcontentloaded", timeout=60000)

            # Dismiss cookie banner if present
            await self._dismiss_cookies(page)

            # Wait for dynamic content
            await page.wait_for_timeout(3000)

            # Get all content
            content = await page.content()

            # Find article/research cards
            # MIT Sloan BR typically uses WordPress — look for post entries
            cards = await page.locator(
                "article, .post, .entry, .card, .research-item, .estudo-item, "
                "[class*='post'], [class*='entry'], [class*='item']"
            ).all()

            if not cards:
                # Fallback: find all links with sufficient text
                all_links = await page.locator("a[href]").all()
                cards = [l for l in all_links[:50]]

            seen_urls = set()
            for card in cards[: self.max_reports * 3]:
                try:
                    # Get title from heading or link text
                    title_el = card.locator(
                        "h2, h3, h4, .title, [class*='title'], [class*='heading']"
                    ).first
                    title = self._clean_text(await title_el.text_content() or "")

                    if not title or len(title) < 15:
                        # Try getting text from the link itself
                        link_el = card.locator("a[href]").first
                        title = self._clean_text(await link_el.text_content() or "")

                    if not title or len(title) < 15:
                        continue

                    # Get link
                    link_el = card.locator("a[href]").first
                    link = await link_el.get_attribute("href") or ""

                    if link and link.startswith("/"):
                        link = f"https://mitsloanreview.com.br{link}"

                    if not link or link in seen_urls:
                        continue
                    seen_urls.add(link)

                    # Get summary paragraph
                    summary_el = card.locator("p, .excerpt, .description").first
                    summary = self._clean_text(await summary_el.text_content() or "")

                    # Find PDF links in the page
                    pdf_urls = re.findall(r'https?://[^"\'\\s]+\\.pdf', content)

                    report = TrendReport(
                        source_name=self.source_name,
                        source_url=self.base_url,
                        report_title=title[:200],
                        report_url=link or self.base_url,
                        category=self.category,
                        summary=summary[:500] if summary else "",
                        company_name="MIT Sloan Review Brasil",
                        download_url=pdf_urls[0] if pdf_urls else None,
                        raw_text=f"{title} {summary}",
                        report_date=self._extract_date(f"{title} {summary}"),
                    )
                    reports.append(report)

                    if len(reports) >= self.max_reports:
                        break

                except Exception:
                    continue

        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"MIT Sloan scraper error: {e}")
        finally:
            await page.close()

        return reports

    async def _dismiss_cookies(self, page) -> None:
        """Dismiss cookie consent banner if present."""
        try:
            # Common cookie accept patterns in PT-BR
            for selector in [
                'button:has-text("Ok, entendi")',
                'button:has-text("Aceitar")',
                'button:has-text("Aceitar todos")',
                'button:has-text("Concordo")',
                'a:has-text("Ok, entendi")',
                '.accept-cookies',
                '#accept-cookies',
                '[aria-label="Accept cookies"]',
            ]:
                try:
                    btn = page.locator(selector).first
                    if await btn.count() > 0 and await btn.is_visible():
                        await btn.click()
                        await page.wait_for_timeout(1000)
                        return
                except Exception:
                    continue
        except Exception:
            pass