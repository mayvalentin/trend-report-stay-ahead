# Trend Report Generator — Automated Market Intelligence PDF

[![Apify Actor](https://img.shields.io/badge/Apify-Actor-blue?logo=apify)](https://apify.com)
[![Python](https://img.shields.io/badge/Python-3.13+-3776AB?logo=python)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green)](./LICENSE)

Turn research reports from the world's leading institutions into actionable market intelligence — automatically.

This actor scrapes trend reports, industry forecasts, and consumer insights from **15+ premier research sources** (UNESCO, Deloitte, MIT Sloan, Euromonitor, WGSN, Mintel, and more), filters out noise, calculates a **cross-source Trend Score**, and generates a **professional PDF report** ready to share with your team or clients.

---

## Who is this for?

- **Market researchers & analysts** who monitor multiple research institutions and need a consolidated view without manual aggregation
- **Content marketers & strategists** looking for data-backed trend stories and report summaries for blogs, newsletters, and social media
- **Product managers & innovation leads** tracking emerging technologies, consumer behavior shifts, and competitive moves across industries
- **Strategy consultants & agencies** delivering trend reports to clients faster and with cross-referenced data points
- **Business intelligence teams** that want an automated competitive intelligence pipeline without building scrapers from scratch
- **Profissionais brasileiros e latino-americanos** que precisam de inteligência de mercado com cobertura de fontes em português (ABES, Globo Ads, MIT Sloan Brasil, VML, LiveMkt)

---

## What you get

### 📄 Professional PDF Report
A ready-to-distribute PDF with executive summary, trend rankings by category, cross-source analysis, and opportunity highlights — all automatically generated.

### 🔍 Trend Scores (cross-source intelligence)
Each trend receives a **Trend Score** based on how many sources mention it, how recently it appeared, and its relevance weight. Multi-source trends are ranked higher — if UNESCO, Deloitte, and MIT Sloan all flag "generative AI," it's a stronger signal than a single-source mention.

### 🏷️ Topic Classification (bilingual PT/EN)
Reports are classified across 6 categories — **marketing, design, technology, entertainment, media, business** — using a bilingual keyword engine that works in English and Portuguese. Topics flow through a lifecycle: `emerging → trending → established → declining`.

### 🔇 Noise Filtering
Sponsored content, press releases, job postings, webinar promos, and client testimonials are automatically filtered out so your trend report only contains genuine research.

### 🎯 Interest Filtering
Tell the actor which topics matter to you (e.g. "AI, sustainability, retail media") and it will surface only the reports and trends that match your interests — no more scrolling through irrelevant data.

### 🔄 Monitoring Mode
Run the actor on a schedule (daily, weekly) with `checkNewOnly: true` and it processes only newly published reports since your last run. Set it and forget it — fresh market intelligence delivered on autopilot.

---

## Data sources (15+ institutions)

| Source | Category | Language |
|---|---|---|
| UNESCO | Business | EN |
| DNI Global Trends 2040 | Business | EN |
| MIT Sloan Review Brasil | Business | PT |
| Globo Ads Insights | Media | PT |
| ABES (software market) | Technology | PT |
| VML Future 100 | Marketing | PT |
| WGSN | Design | EN |
| LiveMkt Insights | Marketing | PT |
| Euromonitor International | Business | EN |
| IQVIA | Technology | EN |
| HubSpot Research | Marketing | EN |
| Mercer | Business | EN |
| Mintel | Marketing | EN |
| ManpowerGroup | Business | EN |
| Deloitte Insights | Business | EN |

---

## 🚀 Quick Start

```bash
# Login to Apify
apify login

# Run locally (uses local storage)
apify run

# Push to Apify Cloud
apify push
```

---

## Use cases

| Scenario | How Trend Report Generator helps |
|---|---|
| **Weekly competitive intelligence briefing** | Schedule the actor every Monday → get a PDF with the week's most important trend signals across your industry |
| **Content marketing research** | Extract insights from Deloitte, Mintel, and WGSN reports → feed data-backed stories into your blog, newsletter, or LinkedIn strategy |
| **Product roadmap planning** | Track emerging technology trends across UNESCO, MIT Sloan, and IQVIA → identify which tech shifts to bet on for Q3/Q4 |
| **Client pitch preparation** | Generate a polished PDF with multi-source trend validation → walk into client meetings with research that took 2 minutes, not 2 weeks |
| **Monitoramento de tendências no Brasil** | Fontes como ABES, Globo Ads e MIT Sloan Brasil garantem cobertura do mercado brasileiro com palavras-chave em português |
| **Cross-source trend validation** | When 3+ institutions report the same trend independently, you have a verified signal — not a single-source opinion |

---

## How it works

```
1. Scrape        2. Filter           3. Classify         4. Score          5. Generate
  15+ sources →    Remove noise →     6 categories →      Cross-source →    Professional
  (Playwright)    (spam, PR, jobs)    (PT/EN keywords)    Trend Score       PDF report
```

1. **Scrape** — Playwright-powered scrapers extract reports, summaries, and PDFs from each institution's research hub. Includes form-fill bypass for gated content.
2. **Filter** — Noise detection removes sponsored posts, press releases, job listings, and webinar promos (23 regex patterns in PT and EN).
3. **Classify** — Bilingual keyword engine (200+ keywords across 6 categories) classifies each report and extracts relevant topics.
4. **Score** — Cross-source Trend Score aggregates mentions across institutions. Multi-source trends rank higher. Optional interest filter surfaces only your topics.
5. **Generate** — A professional A4 PDF is assembled with executive summary, trend rankings, source analysis, and opportunity highlights.

### Pipeline architecture

```
Input → Source Scrapers (Playwright) → Noise Filter
  → Interest Filter → Category Filter → Trend Score
  → Section/Page Limits → PDF Generator → Dataset + KV Store
```

---

## 🏗️ Code architecture

```
my_actor/
├── main.py           # Actor entry point + pipeline orchestration
├── config.py         # Sources, keywords, noise patterns, form profiles
├── __main__.py       # asyncio.run(main())
├── scrapers/
│   ├── base.py       # BaseScraper + TrendReport dataclass
│   ├── unesco.py     # ... 15 scraper implementations
│   └── deloitte.py
├── pipeline/
│   ├── noise_filter.py       # Sponsored/press/job posting detection
│   ├── interest_filter.py    # User-defined interest matching
│   ├── topic_classifier.py   # Bilingual PT/EN keyword classification
│   ├── topic_tracker.py      # Lifecycle tracking (emerging → established)
│   ├── trend_score.py        # Cross-source keyword analysis
│   ├── section_limits.py     # 1 section / 3 pages per source
│   └── pdf_downloader.py     # Download + extract source PDFs
└── pdf_generator/
    └── __init__.py   # reportlab-based PDF with cover/TOC/sections
```

Built with Python 3.13 + Apify SDK + Playwright + reportlab + BeautifulSoup4 + PyPDF.

---

## Why Trend Report Generator vs alternatives

| Capability | Trend Report Generator | Google Trends Scrapers | Manual Research | DIY Scrapers |
|---|---|---|---|---|
| Aggregates research reports from institutions | ✅ 15+ sources | ❌ | ⚠️ Hours of work | ⚠️ Build & maintain |
| Cross-source trend validation | ✅ Trend Score | ❌ | ⚠️ Manual correlation | ❌ |
| Professional PDF output | ✅ Auto-generated | ❌ | ⚠️ Manual layout | ❌ |
| Bilingual PT/EN | ✅ | ❌ | ⚠️ | ⚠️ |
| Noise filtering | ✅ Built-in | ❌ | ✅ | ⚠️ |
| Monitoring mode (auto-schedule) | ✅ | ✅ | ❌ | ⚠️ |
| Portuguese-language sources | ✅ 7 of 15 | ❌ | ✅ | ⚠️ |
| Setup time | ⏱ 2 minutes | ⏱ 2 minutes | ⏱ Days | ⏱ Weeks |

**The bottom line:** Google Trends scrapers tell you *what people are searching for*. Trend Report Generator tells you *what the world's leading research institutions are saying*. Different data, different audience, different value.

---

## Input parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `sources` | string[] | all 15 | Which sources to scrape (e.g. `["unesco", "deloitte", "mintel"]`) |
| `maxReportsPerSource` | number | 5 | Max reports to fetch per source per run |
| `categories` | string[] | all | Filter by category: `marketing`, `technology`, `business`, `design`, `media`, `entertainment` |
| `interests` | string[] | none | Only include trends matching these keywords (e.g. `["AI", "sustainability"]`) |
| `checkNewOnly` | boolean | false | Monitoring mode: skip previously seen report URLs |
| `generatePdf` | boolean | true | Whether to produce the PDF output |
| `minTrendScore` | number | 0.3 | Minimum score for a trend to appear in the report (0.0–1.0+) |
| `language` | string | "both" | Report language: `en`, `pt`, or `both` |
| `downloadPdfs` | boolean | true | Download and extract text from source PDFs |
| `trendKeywords` | string[] | [] | Custom keywords for Trend Score calculation |

---

## 📈 Output

- **Dataset**: Structured report data (JSON/CSV/Excel)
- **Key-Value Store**: `trend_report_latest.pdf` + timestamped copies

### Report fields

| Field | Description |
|---|---|
| `source_name` | Source organization |
| `report_title` | Report title |
| `report_url` | Link to original report |
| `category` | Category (marketing, design, technology, etc.) |
| `trend_score` | Cross-source relevance score |
| `trend_tags` | `hot_trend` or `emerging` |
| `download_url` | Direct PDF download link |
| `summary` | Extracted summary |

### PDF structure

- **Cover page** with report date, covered sources, and trend summary
- **Executive Summary** — top 5 trends with Trend Scores and source count
- **Category Breakdown** — trends organized by marketing, technology, business, design, media
- **Cross-Source Signals** — trends confirmed by 2+ independent sources (strongest signals)
- **Source Rankings** — which research institutions generated the most trend signals this run
- **Opportunity Radar** — emerging trends with momentum (rising detection frequency)
- **Full Report Index** — every scraped report with title, source, date, summary, and URL

---

## FAQ

**Q: What makes this different from a Google Trends scraper?**
A: Google Trends shows you search volume for keywords — useful for SEO. Trend Report Generator extracts actual research from institutions like UNESCO, Deloitte, and MIT Sloan — useful for market research, competitive intelligence, and strategic planning. They complement each other; they don't compete.

**Q: Can I run this automatically on a schedule?**
A: Yes. Set up an Apify schedule (daily, weekly) with `checkNewOnly: true` and you'll get fresh reports whenever new research is published — zero manual work after setup.

**Q: Does it work for the Brazilian market?**
A: Absolutely. 7 of the 15 sources are in Portuguese or cover the Brazilian market specifically (ABES, Globo Ads, MIT Sloan Brasil, VML, LiveMkt, and more). The keyword classification engine works bilingually — Portuguese-language reports are classified with the same accuracy as English ones.

**Q: What if I only care about specific topics?**
A: Use the `interests` parameter. Pass `["AI", "sustainability", "retail media"]` and the actor filters everything — reports, trends, and PDF output — to only show what matches your interests.

**Q: How is the Trend Score calculated?**
A: Each trend receives a score based on: how many sources mention it (cross-source weight), how recently (recency decay), how many times the keyword appears per report (frequency), and whether it comes from a premium source (authority boost). Trends confirmed by 3+ independent sources score highest.

**Q: Can I customize the PDF layout?**
A: The PDF uses a professional purple-on-white theme optimized for readability. For full white-label customization (logos, colors, fonts), contact the developer at the repository linked below.

**Q: Is there a free tier?**
A: The actor runs on Apify's standard pricing — you pay per event (PDF generated). The $5 free monthly credit on Apify covers several reports for evaluation.

---

## Pricing

This actor charges per PDF generated. Each run costs approximately:

- Quick run (3–5 sources, ~10 reports): ~$0.04–$0.08
- Full run (15 sources, ~50 reports): ~$0.15–$0.25

Apify's $5 monthly free credit covers 20–30 full runs per month.

---

## Integrations

Use Apify's built-in integrations to connect Trend Report Generator to your workflow:

- **Google Sheets** — push trend data to a spreadsheet for team collaboration
- **Slack** — receive PDF reports directly in a channel every Monday morning
- **Zapier / Make** — connect to Notion, Airtable, or your CRM
- **API** — trigger runs programmatically from your own applications

---

## 🧪 Tests

```bash
python -m pytest tests/ test_section_limits.py -v
# 200 tests covering: scrapers, noise filter, interest filter, section limits,
# topic classification, trend score, PDF generation, and pipeline integration
```

---

## 📝 License

MIT

---

**Start scraping research reports today — turn weeks of manual research into a 2-minute automated PDF.**