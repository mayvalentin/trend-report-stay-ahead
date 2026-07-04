"""ManpowerGroup Scraper (stub)."""
import re, logging
from my_actor.scrapers.base import BaseScraper, TrendReport

class ManpowerGroupScraper(BaseScraper):
    @property
    def source_name(self): return "ManpowerGroup"
    @property
    def base_url(self): return "https://www.manpowergroup.com.br/insights/estudos/relatorio-de-tendencias-globais-2025"
    @property
    def category(self): return "business"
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
                reports.append(TrendReport(source_name=self.source_name,source_url=self.base_url,report_title=name.strip().title(),report_url=url,category=self.category,company_name="ManpowerGroup",download_url=url,raw_text=name))
        except Exception as e: logging.getLogger(__name__).warning(f"ManpowerGroup: {e}")
        finally: await page.close()
        return reports