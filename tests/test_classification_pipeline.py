#!/usr/bin/env python3
"""
Test suite for the Topic Classification Pipeline.

Validates end-to-end: classifier → tracker → prioritization → persistence.

Usage:
    cd /opt/data/trend-report-stay-ahead
    python tests/test_classification_pipeline.py
"""

import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

# Ensure the project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from my_actor.scrapers.base import TrendReport
from my_actor.pipeline.topic_classifier import (
    TopicClassifier,
    ClassificationPipeline,
    TopicMatch,
    ClassificationResult,
)


# ═══════════════════════════════════════════════════════════════════════════════
# Sample Data — realistic TrendReport objects from multiple sources
# ═══════════════════════════════════════════════════════════════════════════════

SAMPLE_REPORTS = [
    # Source 1: UNESCO (education/tech reports, English)
    TrendReport(
        source_name="UNESCO",
        source_url="https://unesco.org/reports",
        report_title="AI and the Future of Education: 2026 Global Report",
        report_url="https://unesco.org/reports/ai-education-2026",
        report_date="January 2026",
        category="business",
        summary="This report examines how artificial intelligence and machine learning "
                "are transforming education systems worldwide. Generative AI tools are "
                "reshaping how students learn and teachers teach. The future of work "
                "requires new skills and hybrid work models.",
        raw_text="Artificial intelligence in education is not just about automation. "
                 "Machine learning algorithms can personalize learning paths. Generative AI "
                 "creates new possibilities for content creation. Hybrid work environments "
                 "are becoming the norm in educational institutions. Cybersecurity and "
                 "data privacy are critical concerns. The subscription economy is "
                 "changing how educational resources are accessed.",
        keywords_found=[],
        trend_score=0.0,
        trend_tags=[],
    ),
    TrendReport(
        source_name="UNESCO",
        source_url="https://unesco.org/reports",
        report_title="Sustainable Development and Digital Inclusion",
        report_url="https://unesco.org/reports/sustainable-digital-2026",
        report_date="March 2026",
        category="business",
        summary="Digital transformation and sustainable design principles are converging. "
                "The circular economy offers new models for technology deployment. "
                "Inclusive design ensures that no one is left behind in the digital age.",
        raw_text="Sustainable design practices are essential for long-term technology "
                 "adoption. Circular economy principles reduce e-waste. Inclusive design "
                 "makes technology accessible to all. Digital transformation in developing "
                 "countries requires innovative approaches to connectivity.",
        keywords_found=[],
        trend_score=0.0,
        trend_tags=[],
    ),

    # Source 2: Globo Ads (media/marketing, Portuguese)
    TrendReport(
        source_name="Globo Ads",
        source_url="https://globoads.globo.com",
        report_title="Tendências de Mídia 2026: O Futuro é Conectado",
        report_url="https://globoads.globo.com/tendencias-2026",
        report_date="Fevereiro 2026",
        category="media",
        summary="A TV conectada (CTV) e o retail media estão transformando o mercado "
                "publicitário brasileiro. A mídia programática e as métricas de atenção "
                "são as grandes apostas para 2026. Short-form video domina o consumo "
                "de conteúdo.",
        raw_text="CTV e TV conectada cresceram 45% no Brasil em 2025. Retail media "
                 "representa a nova fronteira da publicidade digital. Programática "
                 "já responde por 70% dos investimentos em mídia digital. Short-form "
                 "video e conteúdo curto são os formatos preferidos da Geração Z. "
                 "Métricas de atenção substituem impressões como KPI principal.",
        keywords_found=[],
        trend_score=0.0,
        trend_tags=[],
    ),
    TrendReport(
        source_name="Globo Ads",
        source_url="https://globoads.globo.com",
        report_title="Creators Economy: O Poder dos Criadores de Conteúdo",
        report_url="https://globoads.globo.com/creators-2026",
        report_date="Abril 2026",
        category="marketing",
        summary="A economia criadora atinge maturidade no Brasil. Social commerce "
                "e live shopping se consolidam como canais de venda. Influenciadores "
                "digitais migram para modelos de community-led growth.",
        raw_text="Creator economy e economia criadora movimentaram R$ 20 bilhões em 2025. "
                 "Social commerce integra redes sociais e e-commerce. Live shopping "
                 "já é realidade nas principais plataformas. Community-led growth "
                 "substitui o marketing de massa. First-party data é o novo ouro "
                 "do marketing digital.",
        keywords_found=[],
        trend_score=0.0,
        trend_tags=[],
    ),

    # Source 3: MIT Sloan (tech/business, PT-BR)
    TrendReport(
        source_name="MIT Sloan Review Brasil",
        source_url="https://mitsloanreview.com.br",
        report_title="Inteligência Artificial Generativa nas Empresas Brasileiras",
        report_url="https://mitsloanreview.com.br/ia-generativa-2026",
        report_date="Janeiro 2026",
        category="technology",
        summary="A IA generativa está redefinindo modelos de negócio no Brasil. "
                "Machine learning e automação inteligente aumentam produtividade. "
                "O futuro do trabalho exige novas competências em dados e IA.",
        raw_text="Inteligência artificial generativa já é usada por 34% das grandes "
                 "empresas brasileiras. Agentes de IA e AI agents automatizam processos "
                 "complexos. Machine learning e aprendizado de máquina são competências "
                 "essenciais. O trabalho híbrido se consolida como padrão. Cibersegurança "
                 "é prioridade máxima nos investimentos de TI.",
        keywords_found=[],
        trend_score=0.0,
        trend_tags=[],
    ),

    # Source 4: VML (design/marketing)
    TrendReport(
        source_name="VML Future 100",
        source_url="https://vml.com/insight",
        report_title="The Future 100: 2026 Trends Shaping Consumer Behavior",
        report_url="https://vml.com/future-100-2026",
        report_date="December 2025",
        category="marketing",
        summary="AI-powered design and spatial computing are reshaping creative industries. "
                "Sustainable design moves from nice-to-have to mandatory. The metaverse "
                "evolves into practical applications in retail and entertainment.",
        raw_text="Design com IA e AI-powered design aceleram a produção criativa. "
                 "Computação espacial e spatial computing criam novas interfaces. "
                 "Design sustentável é agora exigência regulatória em vários mercados. "
                 "Motion design e animação 3D dominam o conteúdo de marca. No-code "
                 "democratiza a criação digital. Experiências imersivas e immersive "
                 "experience redefinem o entretenimento.",
        keywords_found=[],
        trend_score=0.0,
        trend_tags=[],
    ),

    # Source 5: Deloitte (business)
    TrendReport(
        source_name="Deloitte",
        source_url="https://deloitte.com/br/insights",
        report_title="Global Human Capital Trends 2026",
        report_url="https://deloitte.com/hc-trends-2026",
        report_date="February 2026",
        category="business",
        summary="Employee experience and skills-based hiring are top priorities. "
                "Hybrid work is now permanent. DEI initiatives evolve beyond compliance. "
                "The subscription economy transforms B2B business models.",
        raw_text="Employee experience é o diferencial competitivo. Skills-based hiring "
                 "substitui currículos tradicionais. Trabalho híbrido e hybrid work "
                 "exigem novas práticas de gestão. Diversidade e DEI são fatores de "
                 "inovação comprovados. ESG e economia circular pautam decisões de "
                 "investimento. Resiliência organizacional é a competência do momento.",
        keywords_found=[],
        trend_score=0.0,
        trend_tags=[],
    ),
]


# ═══════════════════════════════════════════════════════════════════════════════
# Test cases
# ═══════════════════════════════════════════════════════════════════════════════

PASS = 0
FAIL = 0


def check(condition: bool, label: str) -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ✅ {label}")
    else:
        FAIL += 1
        print(f"  ❌ FAIL: {label}")


def section(title: str) -> None:
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


# ── Test 1: TopicClassifier — single report ──────────────────────────────────

section("1. TopicClassifier: single report keyword extraction")

classifier = TopicClassifier()
report = SAMPLE_REPORTS[0]  # UNESCO AI report
result = classifier.classify_report(report, source_id="unesco")

check(len(result.matches) > 0, "Found keyword matches")
check(result.keyword_count > 0, "Keyword count > 0")

# Verify specific expected keywords
found_keywords = {m.keyword for m in result.matches}
expected = {"artificial intelligence", "machine learning", "generative ai",
            "hybrid work", "future of work", "cybersecurity",
            "subscription economy"}
overlap = found_keywords & expected
check(len(overlap) >= 3, f"Expected keywords found: {overlap}")

# Check relevance scores
check(all(0.0 <= m.relevance <= 1.0 for m in result.matches),
      "All relevance scores in [0.0, 1.0]")

# Check position attribution
title_matches = [m for m in result.matches if "title" in m.positions]
check(len(title_matches) > 0, "Keywords found in title")

# Check snippets
snippet_matches = [m for m in result.matches if m.context_snippet]
check(len(snippet_matches) > 0, "Context snippets extracted")


# ── Test 2: TopicClassifier — multi-source, multi-language ───────────────────

section("2. TopicClassifier: multi-source, PT/EN keyword matching")

results = []
sources = set()
for report in SAMPLE_REPORTS:
    r = classifier.classify_report(report)
    results.append(r)
    sources.add(report.source_name)

check(len(results) == len(SAMPLE_REPORTS), "All reports classified")
check(len(sources) >= 4, f"Multiple sources represented: {sources}")

# Check Portuguese keyword matching
pt_report = SAMPLE_REPORTS[2]  # Globo Ads — CTV
pt_result = classifier.classify_report(pt_report)
pt_keywords = {m.keyword for m in pt_result.matches}
pt_expected = {"connected tv", "tv conectada", "retail media",
               "programmatic", "programática", "short-form content",
               "attention metrics", "métricas de atenção"}
pt_overlap = pt_keywords & pt_expected
check(len(pt_overlap) >= 3, f"PT-BR keywords matched: {pt_overlap}")

# Check that IA generativa maps to AI
ia_report = SAMPLE_REPORTS[4]  # MIT Sloan
ia_result = classifier.classify_report(ia_report)
ia_keywords = {m.keyword for m in ia_result.matches}
check(any("inteligência artificial" in kw for kw in ia_keywords),
      "PT term 'inteligência artificial' detected")
check(any("generative ai" in kw or "generativa" in kw or "ia gerativa" in kw or "ia generativa" in kw
         for kw in ia_keywords),
      "'generative AI' or 'generativa' detected")


# ── Test 3: ClassificationPipeline — full run ────────────────────────────────

section("3. ClassificationPipeline: full classification + persistence run")

with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
    db_path = f.name

try:
    pipeline = ClassificationPipeline(db_path=db_path)
    pipeline.open()

    run_id = f"run-test-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

    # Start run
    pipeline.start_run(run_id, sources_requested=5)

    # Group reports by source
    from collections import defaultdict
    by_source: dict = defaultdict(list)
    for r in SAMPLE_REPORTS:
        slug = r.source_name.lower().replace(" ", "_").replace("-", "_")
        by_source[slug].append(r)

    check(len(by_source) >= 4, f"Reports from {len(by_source)} distinct sources")

    # Process each source
    total_matches = 0
    for source_id, reports in by_source.items():
        result = pipeline.process_source(source_id, reports, run_id)
        total_matches += result.keyword_count

    check(total_matches > 0, f"Total keyword detections: {total_matches}")

    # Finalize run
    summary = pipeline.finish_run(run_id)

    # Validate run record
    check("run_id" in summary, "Summary contains run_id")
    check("hot_topics_count" in summary, "Summary contains hot_topics_count")
    check("priority_topics" in summary, "Summary contains priority_topics")
    check("cross_source_trends" in summary, "Summary contains cross_source_trends")
    check("source_rankings" in summary, "Summary contains source_rankings")
    check("run_stats" in summary, "Summary contains run_stats")
    check("new_topics" in summary, "Summary contains new_topics")

    # Check run stats
    stats = summary["run_stats"]
    check(stats.get("reports_scraped", 0) > 0, "Run stats: reports scraped > 0")
    check(stats.get("topics_detected", 0) > 0, "Run stats: topics detected > 0")
    check(stats.get("sources_succeeded", 0) > 0, "Run stats: sources succeeded > 0")

    # Check priority topics
    priority = summary["priority_topics"]
    check(len(priority) > 0, f"Priority topics found: {len(priority)}")
    if priority:
        check("topic" in priority[0], "Priority topic has 'topic' field")
        check("category" in priority[0], "Priority topic has 'category' field")
        check("priority" in priority[0], "Priority topic has 'priority' field")
        check("score" in priority[0], "Priority topic has 'score' field")

    # Check cross-source trends
    cross = summary["cross_source_trends"]
    if cross:
        check(len(cross) > 0, f"Cross-source trends: {len(cross)}")
        check("display_name" in cross[0], "Cross trend has display_name")
        check("source_count" in cross[0], "Cross trend has source_count")

    # Check source rankings
    rankings = summary["source_rankings"]
    check(len(rankings) > 0, f"Source rankings: {len(rankings)}")
    if rankings:
        check("source_id" in rankings[0], "Ranking has source_id")
        check("topic_count" in rankings[0], "Ranking has topic_count")
        check("trending_count" in rankings[0], "Ranking has trending_count")

    # Check new topics
    new_topics = summary["new_topics"]
    check(len(new_topics) > 0, f"New topics this run: {len(new_topics)}")

    pipeline.close()

finally:
    try:
        os.unlink(db_path)
    except OSError:
        pass


# ── Test 4: Incremental mode (second run accumulates) ────────────────────────

section("4. Incremental mode: second run accumulates detections")

with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
    db_path2 = f.name

try:
    pipeline2 = ClassificationPipeline(db_path=db_path2)
    pipeline2.open()

    # Run 1
    run1_id = "run-test-001"
    pipeline2.start_run(run1_id, sources_requested=2)
    by_source = defaultdict(list)
    for r in SAMPLE_REPORTS[:3]:  # First 3 reports
        slug = r.source_name.lower().replace(" ", "_").replace("-", "_")
        by_source[slug].append(r)
    for source_id, reports in by_source.items():
        pipeline2.process_source(source_id, reports, run1_id)
    summary1 = pipeline2.finish_run(run1_id)

    topics_after_run1 = summary1["run_stats"].get("topics_detected", 0)
    check(topics_after_run1 > 0, f"Run 1: {topics_after_run1} topics detected")

    # Run 2 (incremental — more reports)
    run2_id = "run-test-002"
    pipeline2.start_run(run2_id, sources_requested=3)
    by_source2 = defaultdict(list)
    for r in SAMPLE_REPORTS[3:]:  # Remaining reports
        slug = r.source_name.lower().replace(" ", "_").replace("-", "_")
        by_source2[slug].append(r)
    for source_id, reports in by_source2.items():
        pipeline2.process_source(source_id, reports, run2_id)
    summary2 = pipeline2.finish_run(run2_id)

    topics_after_run2 = summary2["run_stats"].get("topics_detected", 0)
    check(topics_after_run2 > 0, f"Run 2: {topics_after_run2} topics detected")

    # New topics should appear in run 2
    check(len(summary2["new_topics"]) > 0, "Run 2 found new topics")

    # Cross-source trends should increase or stay the same
    cross1 = len(summary1["cross_source_trends"])
    cross2 = len(summary2["cross_source_trends"])
    check(cross2 >= cross1, f"Cross-source trends: {cross1} → {cross2} (run1→run2)")

    # Hot topics should accumulate
    hot1 = summary1["hot_topics_count"]
    hot2 = summary2["hot_topics_count"]
    check(hot2 >= hot1, f"Hot topics: {hot1} → {hot2} (run1→run2)")

    # Source count should increase across runs
    check(summary2["run_stats"].get("sources_succeeded", 0) > 0,
          "Run 2 succeeded on its sources")

    pipeline2.close()

finally:
    try:
        os.unlink(db_path2)
    except OSError:
        pass


# ── Test 5: JSON Schema validation ───────────────────────────────────────────

section("5. JSON Schema output validation")

schema_path = (PROJECT_ROOT / "my_actor" / "pipeline" /
               "topic_detection_batch.schema.json")
check(schema_path.exists(), f"JSON Schema exists at {schema_path}")

if schema_path.exists():
    schema = json.loads(schema_path.read_text())
    check("$schema" in schema, "Schema has $schema")
    check("detections" in schema["properties"], "Schema has detections property")
    check("summary" in schema["properties"], "Schema has summary property")
    check("hot_topics" in schema["properties"], "Schema has hot_topics property")
    check("priority_topics" in schema["properties"], "Schema has priority_topics property")
    check("source_rankings" in schema["properties"], "Schema has source_rankings")
    check("cross_source_trends" in schema["properties"],
          "Schema has cross_source_trends")


# ── Test 6: TopicClassifier edge cases ───────────────────────────────────────

section("6. Edge cases")

# Empty report
empty_report = TrendReport(
    source_name="Empty",
    source_url="https://empty.example.com",
    report_title="",
    report_url="",
    category="general",
    summary="",
    raw_text="",
    keywords_found=[],
)
empty_result = classifier.classify_report(empty_report)
check(empty_result.keyword_count == 0, "Empty report: 0 keywords detected")
check(len(empty_result.matches) == 0, "Empty report: 0 matches")

# Report with irrelevant content
noise_report = TrendReport(
    source_name="Noise",
    source_url="https://noise.example.com",
    report_title="Weekly Status Update: Q1 2025",
    report_url="https://noise.example.com/status",
    category="general",
    summary="Lorem ipsum dolor sit amet consectetur adipiscing elit sed do "
            "eiusmod tempor incididunt ut labore et dolore magna aliqua.",
    raw_text="Nothing relevant here. Just placeholder text with no trend "
             "keywords whatsoever.",
    keywords_found=[],
)
noise_result = classifier.classify_report(noise_report)
check(noise_result.keyword_count == 0,
      "Irrelevant content: 0 keywords (no false positives)")

# Custom keywords
custom_classifier = TopicClassifier(custom_keywords={
    "custom_test": ["blockchain", "web3", "NFT", "tokenization"],
})
custom_report = TrendReport(
    source_name="Custom",
    source_url="https://custom.example.com",
    report_title="Blockchain and Web3: The Future of Digital Assets",
    report_url="",
    category="technology",
    summary="Blockchain technology and Web3 are transforming finance. "
            "Tokenization of real-world assets is the next frontier.",
    raw_text="NFTs and tokenization create new markets.",
    keywords_found=[],
)
custom_result = custom_classifier.classify_report(custom_report)
custom_kw = {m.keyword for m in custom_result.matches}
check("blockchain" in custom_kw, "Custom keyword 'blockchain' detected")
check("web3" in custom_kw, "Custom keyword 'web3' detected")


# ═══════════════════════════════════════════════════════════════════════════════
# Results
# ═══════════════════════════════════════════════════════════════════════════════

section("RESULTS")
total = PASS + FAIL
print(f"  {PASS}/{total} passed ({'🎉 ALL PASSED!' if FAIL == 0 else '❌ SOME FAILED'})")

if __name__ == '__main__':
    if FAIL > 0:
        sys.exit(1)
    else:
        sys.exit(0)