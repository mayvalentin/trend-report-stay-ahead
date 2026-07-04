"""Shared fixtures for Trend Report test suite."""

import sys
import os
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from my_actor.scrapers.base import TrendReport


def make_report(
    source_name: str = "Test Source",
    title: str = "Test Report",
    summary: str = "",
    raw_text: str = "",
    category: str = "general",
    keywords_found: list[str] | None = None,
    trend_score: float = 0.0,
    download_url: str | None = None,
) -> TrendReport:
    """Factory for creating TrendReport instances for testing."""
    return TrendReport(
        source_name=source_name,
        source_url=f"https://{source_name.lower().replace(' ', '-')}.com",
        report_title=title,
        report_url=f"https://{source_name.lower().replace(' ', '-')}.com/report",
        category=category,
        summary=summary,
        raw_text=raw_text,
        keywords_found=keywords_found or [],
        trend_score=trend_score,
        scraped_at=datetime.now().isoformat(),
        download_url=download_url,
    )


def make_mock_page(title: str = "Test Page", content: str = "<html><body><p>Test</p></body></html>"):
    """Create a mock Playwright Page for scraper testing."""
    mock = AsyncMock()
    mock.title = AsyncMock(return_value=title)
    mock.content = AsyncMock(return_value=content)
    mock.close = AsyncMock()
    mock.wait_for_timeout = AsyncMock()
    mock.wait_for_selector = AsyncMock()
    mock.goto = AsyncMock()

    # Mock locator
    mock_locator = AsyncMock()
    mock_locator.first = mock_locator
    mock_locator.count = AsyncMock(return_value=0)
    mock_locator.text_content = AsyncMock(return_value="")
    mock_locator.get_attribute = AsyncMock(return_value=None)
    mock_locator.is_visible = AsyncMock(return_value=False)
    mock_locator.is_checked = AsyncMock(return_value=False)
    mock_locator.all = AsyncMock(return_value=[])
    mock_locator.check = AsyncMock()
    mock_locator.fill = AsyncMock()
    mock_locator.click = AsyncMock()

    mock.locator = MagicMock(return_value=mock_locator)
    return mock


def make_mock_context():
    """Create a mock Playwright BrowserContext."""
    mock = AsyncMock()

    async def new_page():
        return make_mock_page()

    mock.new_page = new_page
    return mock