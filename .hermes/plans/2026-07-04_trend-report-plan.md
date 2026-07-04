# Trend Report — Stay Ahead: Implementation Plan

> **For Hermes:** Use this plan to implement the Actor task-by-task. Each task is self-contained and testable.

**Goal:** Build an Apify Actor that scrapes trend reports from 15+ trusted sources, applies noise filtering and trend scoring, generates a professional PDF with summaries, and monitors for new publications.

**Architecture:** Modular Python Actor using Apify SDK + Playwright + Crawlee. Pipeline: Source Scrapers → Noise Filter → Trend Score Engine → PDF Generator. Separate monitoring mode via `check_new` flag. Output: structured dataset + downloadable PDF in key-value store.

**Tech Stack:** Python 3.13, Apify SDK 3.x, Playwright 1.61, Crawlee 1.8, reportlab (PDF), pypdf (PDF reading), python-dotenv

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────┐
│                    INPUT (JSON)                          │
│  sources[], max_reports_per_source, date_range,          │
│  output_language (pt/en), check_new_only, trend_keywords │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────┐
│                 SOURCE SCRAPERS                          │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────┐ │
│  │ UNESCO   │ │ WGSN/MLP │ │Euromonitr│ │ DNI/G2040  │ │
│  │ Scraper  │ │ Scraper  │ │ Scraper  │ │  Scraper   │ │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └─────┬──────┘ │
│  ┌────┴─────┐ ┌────┴─────┐ ┌────┴──────┐ ┌───┴──────┐  │
│  │Globo Ads │ │MIT Sloan │ │ IQVIA     │ │ HubSpot  │  │
│  └────┬─────┘ └────┬─────┘ └────┬──────┘ └───┬──────┘  │
│  ┌────┴─────┐ ┌────┴─────┐ ┌────┴──────┐ ┌───┴──────┐  │
│  │ Mercer   │ │ Mintel   │ │ VML       │ │  ABES    │  │
│  └────┬─────┘ └────┬─────┘ └────┬──────┘ └───┬──────┘  │
│  ┌────┴─────┐ ┌────┴─────┐ ┌────┴──────┐             │
│  │Manpower  │ │ Deloitte │ │LiveMkt    │             │
│  └────┬─────┘ └────┬─────┘ └────┬──────┘             │
└───────┼────────────┼────────────┼────────────────────┘
        │            │            │
        ▼            ▼            ▼
┌─────────────────────────────────────────────────────────┐
│              NOISE FILTER (Regex + Heuristics)           │
│  Remove: press releases, sponsored content, job postings │
│  Keep: research reports, trend analyses, data studies    │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────┐
│              TREND SCORE ENGINE                          │
│  Cross-reference terms across sources in same period     │
│  Tag: hot_trend (≥2 sources), emerging (1 source)       │
│  Score = (unique_sources / total_sources) * frequency    │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────┐
│              PDF GENERATOR (reportlab)                   │
│  Cover → Table of Contents → Sections (3 pages each)     │
│  → Trend Score Summary → Opportunities Analysis          │
│  → Credits / Sources Appendix                            │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────┐
│              OUTPUT                                      │
│  Dataset: structured report data (JSON/CSV)              │
│  Key-Value Store: trend_report.pdf + trend_report.md     │
└─────────────────────────────────────────────────────────┘
```

---

## Project Structure (final)

```
trend-report-stay-ahead/
├── .actor/
│   ├── actor.json              # Updated metadata
│   ├── input_schema.json       # Full input definition
│   ├── dataset_schema.json     # Output schema for Console UI
│   └── output_schema.json      # Output schema
├── my_actor/
│   ├── __init__.py
│   ├── __main__.py
│   ├── main.py                 # Entry point + orchestrator
│   ├── config.py               # Constants: sources, regex patterns, keywords
│   ├── scrapers/
│   │   ├── __init__.py
│   │   ├── base.py             # Abstract base scraper
│   │   ├── unesco.py           # UNESCO reports
│   │   ├── wgsn.py             # WGSN insights
│   │   ├── euromonitor.py      # Euromonitor
│   │   ├── dni.py              # DNI Global Trends 2040
│   │   ├── globo_ads.py        # Globo Ads Insights
│   │   ├── mit_sloan.py        # MIT Sloan Review
│   │   ├── iqvia.py            # IQVIA Institute
│   │   ├── hubspot.py          # HubSpot reports
│   │   ├── mercer.py           # Mercer Global Talent
│   │   ├── mintel.py           # Mintel downloads
│   │   ├── vml.py              # VML Future 100
│   │   ├── abes.py             # ABES dados do setor
│   │   ├── manpower.py         # ManpowerGroup
│   │   ├── deloitte.py         # Deloitte Brasil
│   │   └── live_mkt.py         # Live Marketing Insights
│   ├── pipeline/
│   │   ├── __init__.py
│   │   ├── noise_filter.py     # Regex + heuristics for spam removal
│   │   ├── trend_score.py      # Cross-source term frequency scoring
│   │   └── pdf_downloader.py   # Download and read PDFs from sources
│   ├── pdf_generator/
│   │   ├── __init__.py
│   │   ├── builder.py          # Main PDF assembly
│   │   ├── cover.py            # Cover page
│   │   ├── section.py          # Report section (3 pages per report)
│   │   ├── toc.py              # Table of contents
│   │   ├── trend_summary.py    # Trend score visualization
│   │   └── opportunities.py    # Opportunities analysis
│   └── monitor.py              # Check-for-new-reports mode
├── storage/                    # Local dev storage (gitignored)
├── Dockerfile
├── requirements.txt
└── README.md
```

---

## Phase 1: Foundation (Tasks 1-6)

### Task 1: Update project metadata and dependencies

**Objective:** Rename the package, update actor.json, add PDF and utility dependencies.

**Files:**
- Modify: `.actor/actor.json`
- Modify: `requirements.txt`
- Create: `my_actor/config.py`

**Details:**

Update `actor.json`:
```json
{
    "actorSpecification": 1,
    "name": "trend-report-stay-ahead",
    "title": "Trend Report — Stay Ahead",
    "description": "Scrapes trend reports from 15+ trusted sources (UNESCO, WGSN, Euromonitor, Deloitte, MIT Sloan, IQVIA, HubSpot, Mercer, Mintel, VML, ABES, ManpowerGroup, Globo Ads, DNI, LiveMkt), filters noise, calculates Trend Score across sources, and generates a professional PDF with summaries and opportunity analysis.",
    "version": "1.0",
    "buildTag": "latest",
    "meta": {
        "templateId": "python-playwright",
        "generatedBy": "Hermes Agent with DeepSeek v4"
    },
    "input": "./input_schema.json",
    "output": "./output_schema.json",
    "storages": {
        "dataset": "./dataset_schema.json"
    },
    "dockerfile": "../Dockerfile"
}
```

Add to `requirements.txt`:
```
apify >= 3.0.0, < 4.0.0
playwright >= 1.58.0, < 2.0.0
reportlab >= 4.0, < 5.0
pypdf >= 5.0, < 6.0
beautifulsoup4 >= 4.12, < 5.0
lxml >= 5.0, < 6.0
httpx >= 0.27, < 1.0
```

Create `my_actor/config.py` with:
- `SOURCES` dict: name, url, category, scraper_class for each of the 16 sources
- `TREND_KEYWORDS`: default keywords for trend detection (marketing, design, tech, entertainment, media)
- `NOISE_PATTERNS`: regex patterns for sponsored content, press releases, job postings
- `CATEGORIES`: marketing, design, technology, entertainment, media, business

**Verification:** `pip install -r requirements.txt` succeeds.

---

### Task 2: Create the input schema

**Objective:** Define all user-configurable inputs for the Actor.

**File:** `.actor/input_schema.json`

```json
{
    "title": "Trend Report — Stay Ahead",
    "type": "object",
    "schemaVersion": 1,
    "properties": {
        "sources": {
            "title": "Sources to scrape",
            "type": "array",
            "description": "Select which sources to scrape for trend reports. Leave empty for all.",
            "editor": "json",
            "default": [],
            "prefill": []
        },
        "maxReportsPerSource": {
            "title": "Max reports per source",
            "type": "integer",
            "description": "Maximum number of reports to extract per source",
            "default": 5,
            "minimum": 1,
            "maximum": 20
        },
        "checkNewOnly": {
            "title": "Check for new reports only",
            "type": "boolean",
            "description": "If true, only reports published since the last run will be included. If false, does a full scrape.",
            "default": false
        },
        "outputLanguage": {
            "title": "Output language",
            "type": "string",
            "description": "Language for the generated PDF report",
            "default": "pt",
            "enum": ["pt", "en"],
            "enumTitles": ["Português", "English"]
        },
        "trendKeywords": {
            "title": "Trend keywords",
            "type": "array",
            "description": "Custom keywords to track for Trend Score calculation. Leave empty for defaults.",
            "editor": "json",
            "default": []
        },
        "categories": {
            "title": "Categories to include",
            "type": "array",
            "description": "Categories to filter reports by. Leave empty for all.",
            "editor": "json",
            "default": ["marketing", "design", "technology", "entertainment", "media", "business"]
        },
        "proxyConfiguration": {
            "title": "Proxy configuration",
            "type": "object",
            "description": "Proxy settings for accessing geo-restricted or anti-bot protected sites",
            "editor": "proxy",
            "default": { "useApifyProxy": false }
        }
    },
    "required": []
}
```

---

### Task 3: Create the dataset schema (output schema for Console UI)

**Objective:** Define how scraped report data appears in Apify Console.

**File:** `.actor/dataset_schema.json`

```json
{
    "actorSpecification": 1,
    "fields": {},
    "views": {
        "overview": {
            "title": "Trend Reports",
            "transformation": {
                "fields": [
                    "source_name", "report_title", "report_url", "report_date",
                    "category", "summary", "download_url", "trend_score",
                    "trend_tags", "company_name"
                ]
            },
            "display": {
                "component": "table",
                "properties": {
                    "source_name": { "label": "Source", "format": "text" },
                    "report_title": { "label": "Report Title", "format": "text" },
                    "report_url": { "label": "URL", "format": "link" },
                    "report_date": { "label": "Date", "format": "date" },
                    "category": { "label": "Category", "format": "text" },
                    "summary": { "label": "Summary", "format": "text" },
                    "download_url": { "label": "Download", "format": "link" },
                    "trend_score": { "label": "Trend Score", "format": "number" },
                    "trend_tags": { "label": "Tags", "format": "array" },
                    "company_name": { "label": "Company", "format": "text" }
                }
            }
        }
    }
}
```

---

### Task 4: Create the base scraper class

**Objective:** Define abstract base class that all source scrapers inherit from.

**File:** `my_actor/scrapers/__init__.py` + `my_actor/scrapers/base.py`

The `BaseScraper` class:
```python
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
    pdf_path: Optional[str] = None
    raw_text: str = ""
    keywords_found: list[str] = field(default_factory=list)
    trend_score: float = 0.0
    trend_tags: list[str] = field(default_factory=list)
    is_sponsored: bool = False


class BaseScraper(ABC):
    """Abstract base for all source-specific scrapers."""
    
    def __init__(self, playwright_context, max_reports: int = 5):
        self.context = playwright_context
        self.max_reports = max_reports
    
    @property
    @abstractmethod
    def source_name(self) -> str:
        ...
    
    @property
    @abstractmethod
    def base_url(self) -> str:
        ...
    
    @property
    def category(self) -> str:
        return "general"
    
    @abstractmethod
    async def scrape(self) -> list[TrendReport]:
        ...
    
    async def open_page(self):
        page = await self.context.new_page()
        return page
```

---

### Task 5: Create the noise filter module

**Objective:** Filter out sponsored content, press releases, and low-value pages.

**File:** `my_actor/pipeline/noise_filter.py`

```python
import re
from my_actor.scrapers.base import TrendReport

# Patterns that indicate sponsored/promotional/noise content
SPONSORED_PATTERNS = [
    r'(?i)press\s*release',
    r'(?i)comunicado\s*(oficial|imprensa)',
    r'(?i)sponsored\s*(content|post|by)',
    r'(?i)patrocinad[oa]',
    r'(?i)anúncio\s*publicitário',
    r'(?i)advertisement',
    r'(?i)job\s*(opening|posting|vacancy)',
    r'(?i)vaga\s*(de\s*emprego|aberta)',
    r'(?i)careers?\s*(at|@)',
    r'(?i)webinar\s*(gratuito|free)',
    r'(?i)inscreva-se\s*(já|agora)',
    r'(?i)subscribe\s*now',
    r'(?i)promoção\s*(exclusiva|limitada)',
    r'(?i)limited\s*(time\s*)?offer',
]

# Patterns that indicate genuine research/trend content
RESEARCH_PATTERNS = [
    r'(?i)(research|pesquisa)\s*(report|relatório)',
    r'(?i)(trend|tendência)\s*(report|relatório|analysis)',
    r'(?i)(global|annual|yearly)\s*(report|study|survey)',
    r'(?i)(insight|forecast|outlook|prediction)',
    r'(?i)(white\s*paper|whitepaper)',
    r'(?i)(market|mercado)\s*(report|analysis|study)',
    r'(?i)(consumer|consumidor)\s*(report|insight|trend)',
    r'(?i)(future|futuro)\s*(of|da|do)\s',
    r'(?i)download\s*(the|o)\s*(full\s*)?(report|relatório)',
]


def is_noise(report: TrendReport) -> bool:
    """Check if a report looks like noise/sponsored content."""
    text = f"{report.report_title} {report.summary} {report.raw_text}"
    
    research_score = sum(1 for p in RESEARCH_PATTERNS if re.search(p, text))
    sponsored_score = sum(1 for p in SPONSORED_PATTERNS if re.search(p, text))
    
    # If sponsored patterns outweigh research patterns, it's noise
    if sponsored_score > 0 and research_score == 0:
        return True
    
    # Very short content with no research indicators is noise
    if len(text) < 200 and research_score == 0:
        return True
    
    return False


def filter_reports(reports: list[TrendReport]) -> list[TrendReport]:
    """Filter out noise reports and mark sponsored ones."""
    clean = []
    for r in reports:
        r.is_sponsored = is_noise(r)
        if not r.is_sponsored:
            clean.append(r)
    return clean
```

---

### Task 6: Create the trend score engine

**Objective:** Cross-reference terms across sources, assign hot_trend tags and scores.

**File:** `my_actor/pipeline/trend_score.py`

```python
from collections import Counter
from my_actor.scrapers.base import TrendReport

DEFAULT_KEYWORDS = {
    "technology": ["AI", "artificial intelligence", "machine learning", "generative AI",
                   "blockchain", "web3", "metaverse", "quantum computing", "5G", "IoT",
                   "automação", "digital twin", "edge computing", "cybersecurity"],
    "marketing": ["personalization", "omnichannel", "social commerce", "influencer",
                  "creator economy", "first-party data", "privacy-first", "short-form video",
                  "live shopping", "community-led growth", "brand purpose"],
    "design": ["sustainable design", "inclusive design", "AI-powered design", "parametric",
               "biophilic", "maximalism", "dopamine dressing", "quiet luxury",
               "design system", "no-code", "motion design", "3D interface"],
    "entertainment": ["streaming wars", "gaming economy", "immersive experience",
                      "virtual concerts", "AI-generated content", "transmedia",
                      "fan economy", "short-form content", "ad-supported streaming"],
    "media": ["CTV", "connected TV", "retail media", "programmatic", "attention metrics",
              "contextual targeting", "zero-party data", "podcast advertising",
              "DOOH", "digital out of home", "addressable TV"],
    "business": ["future of work", "hybrid work", "quiet quitting", "great resignation",
                 "employee experience", "skills-based hiring", "DEI", "ESG",
                 "circular economy", "resilience", "subscription economy"],
}


def calculate_trend_scores(reports: list[TrendReport], 
                           custom_keywords: list[str] | None = None) -> list[TrendReport]:
    """
    Calculate Trend Score for each report by cross-referencing keywords
    across different sources in the same period.
    
    Score = (unique_sources_with_term / total_unique_sources) × frequency_in_report
    
    Tags:
    - hot_trend: term appears in ≥2 different sources
    - emerging: term appears in 1 source only
    """
    all_keywords = DEFAULT_KEYWORDS.copy()
    if custom_keywords:
        all_keywords["custom"] = custom_keywords
    
    # Flatten all keywords
    flat_keywords = []
    for cat, words in all_keywords.items():
        for w in words:
            flat_keywords.append((cat, w.lower()))
    
    # Count keyword occurrences across sources
    term_sources: dict[str, set[str]] = {}
    for kw_cat, kw in flat_keywords:
        term_sources[kw] = set()
    
    for report in reports:
        text = f"{report.report_title} {report.summary} {report.raw_text}".lower()
        found_in_report = []
        for kw_cat, kw in flat_keywords:
            if kw in text:
                term_sources[kw].add(report.source_name)
                found_in_report.append(kw)
        report.keywords_found = found_in_report
    
    total_unique_sources = len({r.source_name for r in reports})
    
    for report in reports:
        score = 0.0
        tags = []
        for kw in report.keywords_found:
            sources_count = len(term_sources.get(kw, set()))
            if sources_count >= 2:
                tags.append("hot_trend")
                score += (sources_count / max(total_unique_sources, 1)) * 2
            else:
                tags.append("emerging")
                score += (1 / max(total_unique_sources, 1))
        
        report.trend_score = round(score, 3)
        report.trend_tags = list(set(tags))
    
    return reports


def get_hot_trends(reports: list[TrendReport]) -> list[dict]:
    """Extract hot trends with source attribution."""
    trends = []
    for r in reports:
        if "hot_trend" in r.trend_tags:
            for kw in r.keywords_found:
                trends.append({
                    "keyword": kw,
                    "source": r.source_name,
                    "report": r.report_title,
                    "score": r.trend_score
                })
    return sorted(trends, key=lambda x: x["score"], reverse=True)
```

---

## Phase 2: Source Scrapers (Tasks 7-22)

Each scraper inherits from BaseScraper and implements `scrape()`. Most follow this pattern:
1. Navigate to source URL
2. Wait for content to load
3. Extract report cards/links
4. Click into each report detail page or download section
5. Extract title, date, summary, download URL
6. Attempt to download PDF (if available)
7. Return list of TrendReport objects

### Task 7: UNESCO Scraper
**Source:** https://www.unesco.org/en/reports  
**Category:** business / education  
**Approach:** Navigate to reports listing, extract report cards with titles and dates, visit each detail page for summary and PDF download link.

### Task 8: WGSN / MLP Insights Scraper
**Source:** https://mlp.wgsn.com/wgsn-insight-download-pt.html  
**Category:** design / fashion / marketing  
**Approach:** Handle the Glide app interface, extract report items, follow download links.

### Task 9: Euromonitor Scraper
**Source:** https://www.euromonitor.com/  
**Category:** business / marketing  
**Approach:** Navigate to reports/research section, handle potential Cloudflare challenge via Playwright stealth.

### Task 10: DNI Global Trends 2040 Scraper
**Source:** https://www.dni.gov/index.php/gt2040-home/gt2040-media-and-downloads  
**Category:** business / technology  
**Approach:** Direct download page, extract PDF links and document descriptions.

### Task 11: Globo Ads Insights Scraper
**Source:** https://globoads.globo.com/conhecimento/globo-ads-insights/tendencias-2026  
**Category:** media / marketing  
**Approach:** Portuguese content, extract trend articles and reports from Globo's insights portal.

### Task 12: MIT Sloan Review Scraper
**Source:** https://mitsloanreview.com.br/estudos-e-pesquisas/  
**Category:** business / technology  
**Approach:** Portuguese, extract research studies with download links.

### Task 13: IQVIA Institute Scraper
**Source:** https://www.iqvia.com/insights/the-iqvia-institute/reports-and-publications/reports/global-r-and-d-trends-2026  
**Category:** technology / business  
**Approach:** Pharmaceutical/healthcare R&D trends, extract report listings and PDFs.

### Task 14: HubSpot Reports Scraper
**Source:** https://br.hubspot.com/ofertas/social-media-trends-report  
**Category:** marketing / media  
**Approach:** Gated content — may need form handling or direct PDF URL extraction.

### Task 15: Mercer Global Talent Trends Scraper
**Source:** https://www.mercer.com/insights/people-strategy/future-of-work/global-talent-trends/  
**Category:** business  
**Approach:** HR/workforce trends, extract report data and download links.

### Task 16: Mintel Downloads Scraper
**Source:** https://www.mintel.com/br/insights/downloads/  
**Category:** marketing / business  
**Approach:** Consumer insights, Portuguese content, extract downloadable reports.

### Task 17: VML Future 100 Scraper
**Source:** https://www.vml.com/pt/insight/the-future-100-2026  
**Category:** marketing / design / technology  
**Approach:** Annual trend report, extract key trends and PDF.

### Task 18: ABES Sector Data Scraper
**Source:** https://abes.org.br/dados-do-setor/  
**Category:** technology / business  
**Approach:** Brazilian software market data, Portuguese, extract reports.

### Task 19: ManpowerGroup Trends Scraper
**Source:** https://www.manpowergroup.com.br/insights/estudos/relatorio-de-tendencias-globais-2025  
**Category:** business  
**Approach:** Workforce trends, Portuguese, extract report data.

### Task 20: Deloitte Brasil Scraper
**Source:** https://www.deloitte.com/br/pt.html  
**Category:** business / technology  
**Approach:** Navigate to research/insights section, extract reports and studies.

### Task 21: Live Marketing Insights Scraper
**Source:** https://livemktinsights.glideapp.io/dl/de6ccd  
**Category:** marketing / media  
**Approach:** Glide app, extract marketing insights reports.

---

## Phase 3: PDF Pipeline (Tasks 22-27)

### Task 22: PDF Downloader
**File:** `my_actor/pipeline/pdf_downloader.py`  
**Objective:** Download PDF files from report download URLs using httpx, save to temp, read with pypdf, extract text. Handle gated forms and redirects gracefully.

### Task 23: PDF Builder — Main Assembly
**File:** `my_actor/pdf_generator/builder.py`  
**Objective:** Orchestrate the full PDF generation. Call cover → toc → sections → trend summary → opportunities → save to key-value store.

### Task 24: PDF Cover Page
**File:** `my_actor/pdf_generator/cover.py`  
**Objective:** Professional cover with title "Trend Report — Stay Ahead", date, source count, report count. Dark theme with accent color.

### Task 25: PDF Table of Contents
**File:** `my_actor/pdf_generator/toc.py`  
**Objective:** Auto-generated TOC with page numbers, grouped by category.

### Task 26: PDF Report Sections (3 pages each)
**File:** `my_actor/pdf_generator/section.py`  
**Objective:** Per report: page 1 = title + company + summary + metadata; page 2 = key findings + extracted text; page 3 = charts/data visualization + source links + download CTA. Credit original source.

### Task 27: PDF Trend Summary + Opportunities
**File:** `my_actor/pdf_generator/trend_summary.py` + `my_actor/pdf_generator/opportunities.py`  
**Objective:** Hot trends visualization (simple bar chart using reportlab drawing), and a narrative section on how to explore reported trends as business opportunities.

---

## Phase 4: Orchestration & Monitoring (Tasks 28-31)

### Task 28: Main Orchestrator
**File:** `my_actor/main.py` (rewrite)  
**Objective:** Read input → initialize scraper instances → run all selected scrapers → apply noise filter → calculate trend scores → generate PDF → push to dataset and key-value store. Handle graceful aborting.

### Task 29: Monitoring Mode
**File:** `my_actor/monitor.py`  
**Objective:** When `checkNewOnly: true`, compare scraped reports against previously stored data (key-value store `last_run_state.json`). Only include genuinely new reports. Push notification via Actor status message if new reports found.

### Task 30: Input Schema for Console UI
**File:** `.actor/input_schema.json` (update)  
**Objective:** Ensure the Console UI form is polished with proper field types, prefill values, descriptions, and tooltips.

### Task 31: README + Documentation
**File:** `README.md`  
**Objective:** Bilingual (PT/EN) README with: what the Actor does, all sources, input parameters, output format, example usage, pricing model suggestion (Pay Per Event: per report scraped + per PDF generated).

---

## Phase 5: Testing & Deploy (Tasks 32-34)

### Task 32: Local Testing
**Commands:**  
```bash
cd /opt/data/trend-report-stay-ahead
source .venv/bin/activate
apify run
```
Test with 1-2 sources, low maxReportsPerSource.

### Task 33: Validate Schemas
```bash
apify validate-schema
```

### Task 34: Deploy to Apify
```bash
apify push
```
Then run in Console and verify output.

---

## Risks & Tradeoffs

| Risk | Mitigation |
|------|-----------|
| Sites change HTML structure | Use semantic selectors with fallbacks; log warnings |
| PDF downloads behind forms | Attempt direct URL; if blocked, log the download link for manual access |
| Cloudflare / anti-bot on Euromonitor | Use Apify proxy + Playwright stealth |
| GlideApp dynamic content | Wait for network idle + retry logic |
| PDF text extraction quality | Fall back to metadata-only if pypdf fails |
| Duplicate reports across sources | Dedup by normalized title similarity |
| Large PDF generation (memory) | Stream sections, use Actor RAM config |

---

## Open Questions for Mayara

1. **Frequência ideal de execução?** Semanal? Quinzenal? Mensal?
2. **Modelo de monetização:** Pay Per Event (cobra por relatório extraído) ou Rental (assinatura mensal)?
3. **O PDF deve ser em português (BR) como padrão?** O sumário e análises seriam em PT-BR.
4. **Quer que o Actor também envie o PDF por email automaticamente?** (via Resend ou similar)
5. **Prioridade das fontes:** Quais das 16 fontes são as mais importantes para começar? Sugiro começar com 5-6 e expandir.