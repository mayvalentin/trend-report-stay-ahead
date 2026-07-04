"""Constants and configuration for Trend Report — Stay Ahead."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class SourceConfig:
    """Configuration for a single trend report source."""
    name: str
    url: str
    category: str
    scraper_class: str
    language: str  # 'pt' or 'en'
    requires_bypass: bool = False  # Needs form-filling bypass


# === SOURCES ==================================================================

SOURCES: dict[str, SourceConfig] = {
    "unesco": SourceConfig(
        name="UNESCO",
        url="https://www.unesco.org/en/reports",
        category="business",
        scraper_class="UnescoScraper",
        language="en",
    ),
    "dni": SourceConfig(
        name="DNI Global Trends 2040",
        url="https://www.dni.gov/index.php/gt2040-home/gt2040-media-and-downloads",
        category="business",
        scraper_class="DniScraper",
        language="en",
    ),
    "mit_sloan": SourceConfig(
        name="MIT Sloan Review Brasil",
        url="https://mitsloanreview.com.br/estudos-e-pesquisas/",
        category="business",
        scraper_class="MitSloanScraper",
        language="pt",
    ),
    "globo_ads": SourceConfig(
        name="Globo Ads Insights",
        url="https://globoads.globo.com/conhecimento/globo-ads-insights/tendencias-2026",
        category="media",
        scraper_class="GloboAdsScraper",
        language="pt",
    ),
    "abes": SourceConfig(
        name="ABES",
        url="https://abes.org.br/dados-do-setor/",
        category="technology",
        scraper_class="AbesScraper",
        language="pt",
    ),
    "vml": SourceConfig(
        name="VML Future 100",
        url="https://www.vml.com/pt/insight/the-future-100-2026",
        category="marketing",
        scraper_class="VmlScraper",
        language="pt",
    ),
    "wgsn": SourceConfig(
        name="WGSN",
        url="https://mlp.wgsn.com/wgsn-insight-download-pt.html",
        category="design",
        scraper_class="WgsnScraper",
        language="pt",
        requires_bypass=True,
    ),
    "livemkt": SourceConfig(
        name="LiveMkt Insights",
        url="https://livemktinsights.glideapp.io/dl/de6ccd",
        category="marketing",
        scraper_class="LiveMktScraper",
        language="pt",
    ),
    "euromonitor": SourceConfig(
        name="Euromonitor",
        url="https://www.euromonitor.com/insights",
        category="business",
        scraper_class="EuromonitorScraper",
        language="en",
    ),
    "iqvia": SourceConfig(
        name="IQVIA",
        url="https://www.iqvia.com/insights/the-iqvia-institute/reports-and-publications/reports/global-r-and-d-trends-2026",
        category="technology",
        scraper_class="IqviaScraper",
        language="en",
        requires_bypass=True,
    ),
    "hubspot": SourceConfig(
        name="HubSpot",
        url="https://br.hubspot.com/ofertas/social-media-trends-report",
        category="marketing",
        scraper_class="HubspotScraper",
        language="pt",
        requires_bypass=True,
    ),
    "mercer": SourceConfig(
        name="Mercer",
        url="https://www.mercer.com/insights/people-strategy/future-of-work/global-talent-trends/",
        category="business",
        scraper_class="MercerScraper",
        language="en",
        requires_bypass=True,
    ),
    "mintel": SourceConfig(
        name="Mintel",
        url="https://www.mintel.com/br/insights/downloads/",
        category="marketing",
        scraper_class="MintelScraper",
        language="pt",
        requires_bypass=True,
    ),
    "manpowergroup": SourceConfig(
        name="ManpowerGroup",
        url="https://www.manpowergroup.com.br/insights/estudos/relatorio-de-tendencias-globais-2025",
        category="business",
        scraper_class="ManpowerGroupScraper",
        language="pt",
    ),
    "deloitte": SourceConfig(
        name="Deloitte",
        url="https://www.deloitte.com/br/pt/insights.html",
        category="business",
        scraper_class="DeloitteScraper",
        language="pt",
    ),
}

# === CATEGORIES ===============================================================

CATEGORIES = [
    "marketing",
    "design",
    "technology",
    "entertainment",
    "media",
    "business",
]

# === TREND KEYWORDS ===========================================================

DEFAULT_KEYWORDS: dict[str, list[str]] = {
    "technology": [
        "AI", "artificial intelligence", "machine learning", "generative AI",
        "generativa", "inteligência artificial", "blockchain", "web3",
        "metaverso", "metaverse", "quantum computing", "computação quântica",
        "5G", "IoT", "internet das coisas", "automação", "automation",
        "digital twin", "gêmeo digital", "edge computing", "cybersecurity",
        "cibersegurança", "spatial computing", "computação espacial",
        "agentes", "AI agents", "agentic",
    ],
    "marketing": [
        "personalização", "personalization", "omnichannel", "omnicanal",
        "social commerce", "influenciador", "influencer", "creator economy",
        "economia criadora", "first-party data", "dados proprietários",
        "privacy-first", "short-form video", "vídeos curtos", "live shopping",
        "community-led growth", "brand purpose", "retail media", "mídia retail",
    ],
    "design": [
        "design sustentável", "sustainable design", "design inclusivo",
        "inclusive design", "AI-powered design", "design com IA",
        "biophilic", "biofílico", "maximalism", "maximalismo",
        "quiet luxury", "luxo silencioso", "design system",
        "no-code", "motion design", "3D interface", "interface 3D",
    ],
    "entertainment": [
        "streaming", "gaming economy", "economia de games",
        "experiência imersiva", "immersive experience",
        "virtual concerts", "shows virtuais", "AI-generated content",
        "conteúdo gerado por IA", "transmedia", "transmídia",
        "fan economy", "short-form content", "conteúdo curto",
    ],
    "media": [
        "CTV", "connected TV", "TV conectada", "retail media",
        "programmatic", "programática", "attention metrics",
        "métricas de atenção", "contextual targeting",
        "zero-party data", "podcast", "DOOH", "addressable TV",
    ],
    "business": [
        "futuro do trabalho", "future of work", "trabalho híbrido",
        "hybrid work", "employee experience", "experiência do colaborador",
        "skills-based hiring", "DEI", "diversidade", "ESG",
        "economia circular", "circular economy", "resiliência",
        "resilience", "subscription economy", "economia de assinatura",
    ],
}

# === NOISE FILTER PATTERNS ====================================================

SPONSORED_PATTERNS = [
    r'(?i)press\s*release',
    r'(?i)comunicado\s*(oficial|imprensa|à imprensa)',
    r'(?i)sponsored\s*(content|post|by|article)',
    r'(?i)patrocinad[oa]',
    r'(?i)anúncio\s*publicitário',
    r'(?i)advertisement',
    r'(?i)job\s*(opening|posting|vacancy)',
    r'(?i)vaga\s*(de\s*emprego|aberta)',
    r'(?i)careers?\s*(at|@|na|no)',
    r'(?i)webinar\s*(gratuito|free|ao vivo)',
    r'(?i)inscreva-se\s*(já|agora|grátis)',
    r'(?i)subscribe\s*now',
    r'(?i)promoção\s*(exclusiva|limitada|imperdível)',
    r'(?i)limited\s*(time\s*)?offer',
    r'(?i)baixe\s*(agora|grátis|já)',
    r'(?i)download\s*(now|free)\s*(ebook|whitepaper)',
    r'(?i)case\s*(de\s*)?sucesso',
    r'(?i)depoimento\s*(de\s*)?cliente',
    r'(?i)solicite\s*(uma\s*)?demo',
    r'(?i)request\s*(a\s*)?demo',
    r'(?i)agende\s*(uma\s*)?(consulta|reunião|demo)',
    r'(?i)schedule\s*(a\s*)?(call|demo|meeting)',
]

RESEARCH_PATTERNS = [
    r'(?i)(research|pesquisa)\s*(report|relatório)',
    r'(?i)(trend|tendência)\s*(report|relatório|analysis|análise)',
    r'(?i)(global|annual|yearly|anual)\s*(report|study|survey|estudo)',
    r'(?i)(insight|forecast|outlook|prediction|previsão)',
    r'(?i)(white\s*paper|whitepaper)',
    r'(?i)(market|mercado)\s*(report|analysis|study|estudo)',
    r'(?i)(consumer|consumidor)\s*(report|insight|trend)',
    r'(?i)(future|futuro)\s*(of|da|do)\s',
    r'(?i)download\s*(the|o)\s*(full\s*)?(report|relatório)',
    r'(?i)relatório\s*(completo|global|anual|de tendências)',
    r'(?i)estudo\s*(global|anual|setorial|de mercado)',
    r'(?i)\b(dados|data)\s*(do setor|setoriais|de mercado)',
]

# === FORM BYPASS CONFIG =======================================================

# Fake profile data for form auto-fill (generated, not real people)
FAKE_PROFILES = [
    {
        "first_name": "Marina", "last_name": "Oliveira",
        "email_domain": "guerrillamail.com",
        "company": "Insight Consulting", "role": "Research Analyst",
        "phone_prefix": "+55 11",
    },
    {
        "first_name": "Rafael", "last_name": "Santos",
        "email_domain": "guerrillamail.com",
        "company": "TrendLab", "role": "Strategy Director",
        "phone_prefix": "+55 21",
    },
    {
        "first_name": "Carolina", "last_name": "Costa",
        "email_domain": "guerrillamail.com",
        "company": "Nova Digital", "role": "Innovation Manager",
        "phone_prefix": "+55 31",
    },
]

# === HTTP HEADERS =============================================================

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}

# === OUTPUT CONFIG ============================================================

PDF_CONFIG = {
    "title": "Trend Report — Stay Ahead",
    "subtitle": "Relatório de Tendências Globais",
    "author": "Trend Report Actor",
    "page_size": "A4",
    "font_size_body": 10,
    "font_size_heading": 14,
    "font_size_title": 24,
    "accent_color": "#6C5CE7",  # Purple
    "dark_bg": "#2D2B55",
    "light_bg": "#F8F7FF",
}