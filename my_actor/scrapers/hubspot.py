"""HubSpot Scraper (stub)."""
import re, logging
from my_actor.scrapers.base import BaseScraper, TrendReport

class HubspotScraper(BaseScraper):
    @property
    def source_name(self): return "HubSpot"
    @property
    def base_url(self): return "https://br.hubspot.com/ofertas/social-media-trends-report"
    @property
    def category(self): return "marketing"
    async def scrape(self) -> list[TrendReport]:
        reports = []
        page = await self.new_page()
        try:
            await page.goto(self.base_url, wait_until="domcontentloaded", timeout=45000)
            await self._dismiss_cookies(page)
            await page.wait_for_timeout(4000)
            content = await page.content()
            for url in re.findall(r'https?://[^"\'\s]+\.pdf', content)[:self.max_reports]:
                name = url.split("/")[-1].replace(".pdf","").replace("-"," ").replace("_"," ")
                reports.append(TrendReport(source_name=self.source_name,source_url=self.base_url,report_title=name.strip().title(),report_url=url,category=self.category,company_name="HubSpot",download_url=url,raw_text=name))
        except Exception as e: logging.getLogger(__name__).warning(f"HubSpot: {e}")
        finally: await page.close()
        return reports