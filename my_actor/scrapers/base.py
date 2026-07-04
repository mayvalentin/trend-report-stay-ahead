"""Abstract base scraper and TrendReport dataclass."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class TrendReport:
    """Structured data for a single trend report."""
    source_name: str
    source_url: str
    report_title: str
    report_url: str
    report_date: Optional[str] = None
    category: str = "general"
    summary: str = ""
    company_name: str = ""
    download_url: Optional[str] = None
    pdf_local_path: Optional[str] = None
    pdf_text: str = ""
    raw_text: str = ""
    keywords_found: list[str] = field(default_factory=list)
    trend_score: float = 0.0
    trend_tags: list[str] = field(default_factory=list)
    is_sponsored: bool = False
    scraped_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict:
        """Convert to dict for Apify dataset."""
        return {
            "source_name": self.source_name,
            "source_url": self.source_url,
            "report_title": self.report_title,
            "report_url": self.report_url,
            "report_date": self.report_date,
            "category": self.category,
            "summary": self.summary,
            "company_name": self.company_name,
            "download_url": self.download_url,
            "pdf_local_path": self.pdf_local_path,
            "keywords_found": self.keywords_found,
            "trend_score": self.trend_score,
            "trend_tags": self.trend_tags,
            "scraped_at": self.scraped_at,
        }


class BaseScraper(ABC):
    """Abstract base for all source-specific scrapers."""

    def __init__(self, browser_context, max_reports: int = 5):
        self.context = browser_context
        self.max_reports = max_reports

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Human-readable source name."""
        ...

    @property
    @abstractmethod
    def base_url(self) -> str:
        """Starting URL for this source."""
        ...

    @property
    def category(self) -> str:
        """Default category for reports from this source."""
        return "general"

    @abstractmethod
    async def scrape(self) -> list[TrendReport]:
        """Scrape reports from the source. Returns list of TrendReport."""
        ...

    async def new_page(self):
        """Create a new page from the browser context."""
        page = await self.context.new_page()
        return page

    async def _dismiss_cookies(self, page) -> None:
        """Dismiss common cookie/GDPR consent banners."""
        try:
            for selector in [
                'button:has-text("Ok, entendi")',
                'button:has-text("Aceitar")',
                'button:has-text("Aceitar todos")',
                'button:has-text("Accept")',
                'button:has-text("Accept all")',
                'button:has-text("Concordo")',
                'a:has-text("Ok, entendi")',
                'button:has-text("I agree")',
                '.accept-cookies', '#accept-cookies',
                '[aria-label="Accept cookies"]',
                '[data-testid="cookie-accept"]',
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

    @staticmethod
    def _clean_text(text: str) -> str:
        """Clean and normalize extracted text."""
        if not text:
            return ""
        return " ".join(text.split()).strip()

    @staticmethod
    def _extract_date(text: str) -> Optional[str]:
        """Try to extract a date from text. Returns ISO format string or None."""
        import re
        patterns = [
            # "January 2026", "Dezembro 2025"
            r'(?i)(jan(?:uary|eiro)|fev(?:ereiro|ruary)|mar(?:ch|ço)|apr(?:il|il)'
            r'|abr(?:il)|apr(?:il)|ma(?:y|io)|jun(?:e|ho)|jul(?:y|ho)|aug(?:ust)|ag(?:osto)|set(?:embro)|sep(?:tember)'
                        r'|out(?:ubro)|oct(?:ober)|nov(?:ember|embro)|dec(?:ember)|dez(?:embro))\s+(\d{4})',
            # "2026-01-15" or "15/01/2026"
            r'(\d{4}-\d{2}-\d{2})',
            r'(\d{2}/\d{2}/\d{4})',
        ]
        for pat in patterns:
            m = re.search(pat, text)
            if m:
                return m.group(0)
        return None