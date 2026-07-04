"""Unit tests for all 9 newly implemented scrapers.

Tests verify class structure, properties, importability, and that scrapers
are correctly wired. Scrape logic requires real browser (integration tests
separate), but we verify the class contract and mock-based fallback paths.
"""

import sys
import os

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from my_actor.scrapers.base import BaseScraper, TrendReport
from my_actor.config import FAKE_PROFILES

from conftest import make_mock_context, make_mock_page


# ── Generic scraper property test helper ───────────────────────────────────────


def _assert_scraper_properties(scraper_cls, expected_name, expected_category, expected_base_url_substr):
    """Verify a scraper class has the correct properties instantiated with a mock context."""
    ctx = make_mock_context()
    scraper = scraper_cls(ctx, max_reports=5)

    assert scraper.source_name == expected_name, f"{scraper_cls.__name__}: wrong source_name"
    assert scraper.category == expected_category, f"{scraper_cls.__name__}: wrong category"
    assert expected_base_url_substr in scraper.base_url, (
        f"{scraper_cls.__name__}: base_url should contain '{expected_base_url_substr}'"
    )
    assert scraper.max_reports == 5

    # It's a BaseScraper subclass
    assert isinstance(scraper, BaseScraper)


# ── WGSN ───────────────────────────────────────────────────────────────────────


class TestWgsnScraper:
    def test_properties(self):
        from my_actor.scrapers.wgsn import WgsnScraper
        _assert_scraper_properties(WgsnScraper, "WGSN Insights", "design", "wgsn.com")

    def test_importable_and_registered(self):
        from my_actor.scrapers.wgsn import WgsnScraper
        from my_actor.main import SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["wgsn"] is WgsnScraper

    def test_scrape_returns_list(self):
        from my_actor.scrapers.wgsn import WgsnScraper
        import asyncio

        async def run():
            ctx = make_mock_context()
            scraper = WgsnScraper(ctx, max_reports=5)
            result = await scraper.scrape()
            assert isinstance(result, list)
            # Each item should be TrendReport (or empty if no data was found)
            for r in result:
                assert isinstance(r, TrendReport)
                assert r.source_name == "WGSN Insights"
                assert r.category == "design"
                assert r.company_name == "WGSN"

        asyncio.run(run())


# ── LiveMkt ────────────────────────────────────────────────────────────────────


class TestLiveMktScraper:
    def test_properties(self):
        from my_actor.scrapers.livemkt import LiveMktScraper
        _assert_scraper_properties(LiveMktScraper, "LiveMkt Insights", "marketing", "livemktinsights")

    def test_importable_and_registered(self):
        from my_actor.scrapers.livemkt import LiveMktScraper
        from my_actor.main import SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["livemkt"] is LiveMktScraper

    def test_scrape_returns_list(self):
        from my_actor.scrapers.livemkt import LiveMktScraper
        import asyncio

        async def run():
            ctx = make_mock_context()
            scraper = LiveMktScraper(ctx, max_reports=5)
            result = await scraper.scrape()
            assert isinstance(result, list)
            for r in result:
                assert isinstance(r, TrendReport)
                assert r.source_name == "LiveMkt Insights"
                assert r.category == "marketing"

        asyncio.run(run())


# ── Euromonitor ────────────────────────────────────────────────────────────────


class TestEuromonitorScraper:
    def test_properties(self):
        from my_actor.scrapers.euromonitor import EuromonitorScraper
        _assert_scraper_properties(EuromonitorScraper, "Euromonitor International", "business", "euromonitor.com")

    def test_importable_and_registered(self):
        from my_actor.scrapers.euromonitor import EuromonitorScraper
        from my_actor.main import SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["euromonitor"] is EuromonitorScraper

    def test_scrape_returns_list(self):
        from my_actor.scrapers.euromonitor import EuromonitorScraper
        import asyncio

        async def run():
            ctx = make_mock_context()
            scraper = EuromonitorScraper(ctx, max_reports=5)
            result = await scraper.scrape()
            assert isinstance(result, list)
            for r in result:
                assert isinstance(r, TrendReport)
                assert r.source_name == "Euromonitor International"
                assert r.category == "business"

        asyncio.run(run())


# ── IQVIA ──────────────────────────────────────────────────────────────────────


class TestIqviaScraper:
    def test_properties(self):
        from my_actor.scrapers.iqvia import IqviaScraper
        _assert_scraper_properties(IqviaScraper, "IQVIA Institute", "technology", "iqvia.com")

    def test_importable_and_registered(self):
        from my_actor.scrapers.iqvia import IqviaScraper
        from my_actor.main import SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["iqvia"] is IqviaScraper

    def test_scrape_returns_list(self):
        from my_actor.scrapers.iqvia import IqviaScraper
        import asyncio

        async def run():
            ctx = make_mock_context()
            scraper = IqviaScraper(ctx, max_reports=5)
            result = await scraper.scrape()
            assert isinstance(result, list)
            for r in result:
                assert isinstance(r, TrendReport)
                assert r.source_name == "IQVIA"
                assert "IQVIA" in r.company_name

        asyncio.run(run())


# ── HubSpot ────────────────────────────────────────────────────────────────────


class TestHubspotScraper:
    def test_properties(self):
        from my_actor.scrapers.hubspot import HubspotScraper
        _assert_scraper_properties(HubspotScraper, "HubSpot", "marketing", "hubspot.com")

    def test_importable_and_registered(self):
        from my_actor.scrapers.hubspot import HubspotScraper
        from my_actor.main import SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["hubspot"] is HubspotScraper

    def test_scrape_returns_list(self):
        from my_actor.scrapers.hubspot import HubspotScraper
        import asyncio

        async def run():
            ctx = make_mock_context()
            scraper = HubspotScraper(ctx, max_reports=5)
            result = await scraper.scrape()
            assert isinstance(result, list)
            for r in result:
                assert isinstance(r, TrendReport)
                assert r.source_name == "HubSpot"
                assert r.category == "marketing"

        asyncio.run(run())


# ── Mercer ─────────────────────────────────────────────────────────────────────


class TestMercerScraper:
    def test_properties(self):
        from my_actor.scrapers.mercer import MercerScraper
        _assert_scraper_properties(MercerScraper, "Mercer", "business", "mercer.com")

    def test_importable_and_registered(self):
        from my_actor.scrapers.mercer import MercerScraper
        from my_actor.main import SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["mercer"] is MercerScraper

    def test_scrape_returns_list(self):
        from my_actor.scrapers.mercer import MercerScraper
        import asyncio

        async def run():
            ctx = make_mock_context()
            scraper = MercerScraper(ctx, max_reports=5)
            result = await scraper.scrape()
            assert isinstance(result, list)
            for r in result:
                assert isinstance(r, TrendReport)
                assert r.source_name == "Mercer"

        asyncio.run(run())


# ── Mintel ─────────────────────────────────────────────────────────────────────


class TestMintelScraper:
    def test_properties(self):
        from my_actor.scrapers.mintel import MintelScraper
        _assert_scraper_properties(MintelScraper, "Mintel", "marketing", "mintel.com")

    def test_importable_and_registered(self):
        from my_actor.scrapers.mintel import MintelScraper
        from my_actor.main import SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["mintel"] is MintelScraper

    def test_scrape_returns_list(self):
        from my_actor.scrapers.mintel import MintelScraper
        import asyncio

        async def run():
            ctx = make_mock_context()
            scraper = MintelScraper(ctx, max_reports=5)
            result = await scraper.scrape()
            assert isinstance(result, list)
            for r in result:
                assert isinstance(r, TrendReport)
                assert r.source_name == "Mintel"
                assert r.category == "marketing"

        asyncio.run(run())


# ── ManpowerGroup ──────────────────────────────────────────────────────────────


class TestManpowerGroupScraper:
    def test_properties(self):
        from my_actor.scrapers.manpowergroup import ManpowerGroupScraper
        _assert_scraper_properties(ManpowerGroupScraper, "ManpowerGroup", "business", "manpowergroup")

    def test_importable_and_registered(self):
        from my_actor.scrapers.manpowergroup import ManpowerGroupScraper
        from my_actor.main import SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["manpowergroup"] is ManpowerGroupScraper

    def test_scrape_returns_list(self):
        from my_actor.scrapers.manpowergroup import ManpowerGroupScraper
        import asyncio

        async def run():
            ctx = make_mock_context()
            scraper = ManpowerGroupScraper(ctx, max_reports=5)
            result = await scraper.scrape()
            assert isinstance(result, list)
            for r in result:
                assert isinstance(r, TrendReport)
                assert r.source_name == "ManpowerGroup"
                assert r.category == "business"

        asyncio.run(run())


# ── Deloitte ───────────────────────────────────────────────────────────────────


class TestDeloitteScraper:
    def test_properties(self):
        from my_actor.scrapers.deloitte import DeloitteScraper
        _assert_scraper_properties(DeloitteScraper, "Deloitte Brasil", "business", "deloitte.com")

    def test_importable_and_registered(self):
        from my_actor.scrapers.deloitte import DeloitteScraper
        from my_actor.main import SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["deloitte"] is DeloitteScraper

    def test_scrape_returns_list(self):
        from my_actor.scrapers.deloitte import DeloitteScraper
        import asyncio

        async def run():
            ctx = make_mock_context()
            scraper = DeloitteScraper(ctx, max_reports=5)
            result = await scraper.scrape()
            assert isinstance(result, list)
            for r in result:
                assert isinstance(r, TrendReport)
                assert r.source_name == "Deloitte Brasil"
                assert r.category == "business"

        asyncio.run(run())


# ── Form-bypass scrapers use FAKE_PROFILES ─────────────────────────────────────


class TestFormBypassScrapers:
    """Verify scrapers with requires_bypass=True reference FAKE_PROFILES correctly."""

    def test_wgsn_requires_bypass(self):
        from my_actor.config import SOURCES
        assert SOURCES["wgsn"].requires_bypass is True

    def test_iqvia_requires_bypass(self):
        from my_actor.config import SOURCES
        assert SOURCES["iqvia"].requires_bypass is True

    def test_hubspot_requires_bypass(self):
        from my_actor.config import SOURCES
        assert SOURCES["hubspot"].requires_bypass is True

    def test_mercer_requires_bypass(self):
        from my_actor.config import SOURCES
        assert SOURCES["mercer"].requires_bypass is True

    def test_mintel_requires_bypass(self):
        from my_actor.config import SOURCES
        assert SOURCES["mintel"].requires_bypass is True

    def test_fake_profiles_have_required_fields(self):
        for profile in FAKE_PROFILES:
            assert "first_name" in profile
            assert "last_name" in profile
            assert "email_domain" in profile
            assert "company" in profile
            assert "role" in profile


# ── All new scrapers are in config ─────────────────────────────────────────────


class TestConfigSync:
    """Verify config SOURCES and SCRAPER_REGISTRY are in sync."""

    def test_all_config_sources_have_registry_entry(self):
        from my_actor.config import SOURCES
        from my_actor.main import SCRAPER_REGISTRY

        for key in SOURCES:
            assert key in SCRAPER_REGISTRY, f"Source '{key}' in config but not in SCRAPER_REGISTRY"

    def test_all_registry_entries_have_config(self):
        from my_actor.config import SOURCES
        from my_actor.main import SCRAPER_REGISTRY

        for key in SCRAPER_REGISTRY:
            assert key in SOURCES, f"Source '{key}' in SCRAPER_REGISTRY but not in config"

    def test_total_sources_count(self):
        from my_actor.config import SOURCES
        from my_actor.main import SCRAPER_REGISTRY

        assert len(SOURCES) == 15, f"Expected 15 sources, got {len(SOURCES)}"
        assert len(SCRAPER_REGISTRY) == 15, f"Expected 15 registry entries, got {len(SCRAPER_REGISTRY)}"

    def test_scraper_class_matches_config_key(self):
        """Each config entry's scraper_class matches the class in the registry."""
        from my_actor.config import SOURCES
        from my_actor.main import SCRAPER_REGISTRY

        for key, config in SOURCES.items():
            cls = SCRAPER_REGISTRY[key]
            assert cls.__name__ == config.scraper_class, (
                f"Source '{key}': config.scraper_class='{config.scraper_class}' "
                f"but registry has '{cls.__name__}'"
            )

    def test_categories_in_known_list(self):
        from my_actor.config import SOURCES, CATEGORIES

        for key, config in SOURCES.items():
            assert config.category in CATEGORIES, (
                f"Source '{key}' has unknown category '{config.category}'"
            )

    def test_language_is_valid(self):
        from my_actor.config import SOURCES

        for key, config in SOURCES.items():
            assert config.language in ("pt", "en"), (
                f"Source '{key}' has invalid language '{config.language}'"
            )


# ── Old scrapers still here ────────────────────────────────────────────────────


class TestLegacyScrapers:
    """Verify the 6 original scrapers are still correctly configured."""

    def test_unesco(self):
        from my_actor.scrapers.unesco import UnescoScraper
        _assert_scraper_properties(UnescoScraper, "UNESCO", "business", "unesco.org")

    def test_dni(self):
        from my_actor.scrapers.dni import DniScraper
        _assert_scraper_properties(DniScraper, "DNI Global Trends 2040", "business", "dni.gov")

    def test_mit_sloan(self):
        from my_actor.scrapers.mit_sloan import MitSloanScraper
        _assert_scraper_properties(MitSloanScraper, "MIT Sloan Review Brasil", "business", "mitsloanreview")

    def test_globo_ads(self):
        from my_actor.scrapers.globo_ads import GloboAdsScraper
        _assert_scraper_properties(GloboAdsScraper, "Globo Ads Insights", "media", "globoads")

    def test_abes(self):
        from my_actor.scrapers.abes import AbesScraper
        _assert_scraper_properties(AbesScraper, "ABES", "technology", "abes.org.br")

    def test_vml(self):
        from my_actor.scrapers.vml import VmlScraper
        _assert_scraper_properties(VmlScraper, "VML", "marketing", "vml.com")