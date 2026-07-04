#!/usr/bin/env python3
"""
Diagnóstico: todos os temas abordados por todas as fontes.

Usa o ClassificationPipeline para criar um DB populado com dados de teste
representativos e depois faz dump completo de source_topic_cache +
prioritize_sources_by_interests para mostrar o que cada fonte cobre.

Uso:
    cd /opt/data/trend-report-stay-ahead
    python scripts/diagnostico_temas_por_fonte.py
"""

import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from my_actor.pipeline.topic_classifier import ClassificationPipeline
from my_actor.pipeline.models import TrendStatus


def criar_pipeline_teste() -> ClassificationPipeline:
    """Cria pipeline com dados de teste representativos das 15 fontes."""
    db_path = tempfile.mktemp(suffix=".db")
    pipeline = ClassificationPipeline(db_path=db_path)
    pipeline.open()

    # ── 15 fontes (todas do SCRAPER_REGISTRY) ──
    sources = [
        ("unesco", "UNESCO", "https://unesco.org", "business", "en"),
        ("dni", "DNI Global Trends", "https://dni.gov", "business", "en"),
        ("mit_sloan", "MIT Sloan Review", "https://sloanreview.mit.edu", "technology", "en"),
        ("globo_ads", "Globo Ads", "https://globoads.globo.com", "media", "pt"),
        ("abes", "ABES", "https://abes.org.br", "technology", "pt"),
        ("vml", "VML Future 100", "https://vml.com", "marketing", "pt"),
        ("wgsn", "WGSN", "https://wgsn.com", "design", "en"),
        ("livemkt", "LiveMkt", "https://livemkt.com.br", "marketing", "pt"),
        ("euromonitor", "Euromonitor", "https://euromonitor.com", "business", "en"),
        ("iqvia", "IQVIA", "https://iqvia.com", "health", "en"),
        ("hubspot", "HubSpot", "https://hubspot.com", "marketing", "en"),
        ("mercer", "Mercer", "https://mercer.com", "business", "en"),
        ("mintel", "Mintel", "https://mintel.com", "marketing", "pt"),
        ("manpowergroup", "ManpowerGroup", "https://manpowergroup.com", "business", "en"),
        ("deloitte", "Deloitte", "https://deloitte.com", "business", "en"),
    ]
    for sid, name, url, cat, lang in sources:
        pipeline.tracker.conn.execute(
            "INSERT OR IGNORE INTO source (id, name, url, category, language) VALUES (?, ?, ?, ?, ?)",
            (sid, name, url, cat, lang),
        )

    # ── Tópicos com distribuição realista por fonte ──
    topics = [
        ("artificial intelligence", "Artificial Intelligence", "technology"),
        ("machine learning", "Machine Learning", "technology"),
        ("generative ai", "Generative AI", "technology"),
        ("deep learning", "Deep Learning", "technology"),
        ("natural language processing", "NLP", "technology"),
        ("esg", "ESG", "business"),
        ("sustainability", "Sustainability", "business"),
        ("hybrid work", "Hybrid Work", "business"),
        ("future of work", "Future of Work", "business"),
        ("digital transformation", "Digital Transformation", "business"),
        ("supply chain resilience", "Supply Chain Resilience", "business"),
        ("social commerce", "Social Commerce", "marketing"),
        ("influencer marketing", "Influencer Marketing", "marketing"),
        ("short-form content", "Short-Form Content", "media"),
        ("streaming wars", "Streaming Wars", "entertainment"),
        ("sustainable design", "Sustainable Design", "design"),
        ("inclusive design", "Inclusive Design", "design"),
        ("generative design", "Generative Design", "design"),
        ("health equity", "Health Equity", "health"),
        ("telemedicine", "Telemedicine", "health"),
        ("mental health at work", "Mental Health at Work", "health"),
        ("data privacy", "Data Privacy", "technology"),
        ("cybersecurity", "Cybersecurity", "technology"),
        ("blockchain applications", "Blockchain Applications", "technology"),
        ("augmented reality", "Augmented Reality", "technology"),
    ]
    topic_ids = {}
    for name, display, cat in topics:
        cur = pipeline.tracker.conn.execute(
            "INSERT INTO topic (name, display_name, category, source_count, run_count, detection_count, trend_score, trend_status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (name, display, cat, 1, 1, 5, 0.7, "trending"),
        )
        topic_ids[name] = cur.lastrowid

    # ── Detecções: distribuição realista de tópicos por fonte ──
    # Cada par (topic_name, source_id, frequency, relevance)
    detections = [
        # UNESCO — business, tech, education
        ("artificial intelligence", "unesco", 9, 0.90),
        ("digital transformation", "unesco", 7, 0.75),
        ("esg", "unesco", 5, 0.65),
        ("sustainability", "unesco", 6, 0.70),
        ("data privacy", "unesco", 4, 0.55),
        ("future of work", "unesco", 5, 0.60),
        ("hybrid work", "unesco", 3, 0.50),

        # DNI — business, geopolitics, tech
        ("artificial intelligence", "dni", 8, 0.85),
        ("cybersecurity", "dni", 7, 0.80),
        ("supply chain resilience", "dni", 6, 0.70),
        ("digital transformation", "dni", 5, 0.60),
        ("future of work", "dni", 4, 0.55),

        # MIT Sloan — technology, management
        ("artificial intelligence", "mit_sloan", 10, 0.90),
        ("machine learning", "mit_sloan", 8, 0.85),
        ("generative ai", "mit_sloan", 9, 0.88),
        ("deep learning", "mit_sloan", 6, 0.70),
        ("digital transformation", "mit_sloan", 5, 0.65),
        ("data privacy", "mit_sloan", 4, 0.55),

        # Globo Ads — media, marketing, entretenimento (BR)
        ("streaming wars", "globo_ads", 8, 0.80),
        ("short-form content", "globo_ads", 7, 0.75),
        ("social commerce", "globo_ads", 5, 0.60),
        ("influencer marketing", "globo_ads", 6, 0.65),
        ("augmented reality", "globo_ads", 3, 0.45),

        # ABES — tecnologia (BR)
        ("artificial intelligence", "abes", 7, 0.75),
        ("cybersecurity", "abes", 6, 0.70),
        ("data privacy", "abes", 5, 0.65),
        ("blockchain applications", "abes", 4, 0.55),
        ("digital transformation", "abes", 5, 0.60),

        # VML — marketing, design
        ("social commerce", "vml", 8, 0.80),
        ("sustainable design", "vml", 7, 0.75),
        ("influencer marketing", "vml", 6, 0.70),
        ("short-form content", "vml", 5, 0.60),
        ("inclusive design", "vml", 4, 0.55),
        ("generative design", "vml", 3, 0.45),

        # WGSN — design, tendências
        ("sustainable design", "wgsn", 9, 0.85),
        ("inclusive design", "wgsn", 8, 0.80),
        ("generative design", "wgsn", 7, 0.75),
        ("augmented reality", "wgsn", 5, 0.60),
        ("social commerce", "wgsn", 4, 0.55),

        # LiveMkt — marketing digital (BR)
        ("social commerce", "livemkt", 8, 0.80),
        ("influencer marketing", "livemkt", 7, 0.75),
        ("short-form content", "livemkt", 6, 0.70),
        ("augmented reality", "livemkt", 3, 0.45),

        # Euromonitor — business, consumo
        ("social commerce", "euromonitor", 7, 0.75),
        ("sustainability", "euromonitor", 8, 0.80),
        ("esg", "euromonitor", 6, 0.70),
        ("supply chain resilience", "euromonitor", 5, 0.60),
        ("digital transformation", "euromonitor", 4, 0.55),

        # IQVIA — saúde
        ("health equity", "iqvia", 9, 0.85),
        ("telemedicine", "iqvia", 8, 0.80),
        ("mental health at work", "iqvia", 6, 0.65),
        ("artificial intelligence", "iqvia", 5, 0.55),

        # HubSpot — marketing
        ("social commerce", "hubspot", 8, 0.80),
        ("influencer marketing", "hubspot", 7, 0.75),
        ("short-form content", "hubspot", 5, 0.60),
        ("digital transformation", "hubspot", 4, 0.55),

        # Mercer — business, RH
        ("future of work", "mercer", 9, 0.85),
        ("hybrid work", "mercer", 8, 0.80),
        ("mental health at work", "mercer", 6, 0.65),
        ("esg", "mercer", 4, 0.55),
        ("digital transformation", "mercer", 5, 0.60),

        # Mintel — marketing, consumo (BR)
        ("social commerce", "mintel", 7, 0.75),
        ("esg", "mintel", 6, 0.70),
        ("sustainability", "mintel", 5, 0.65),
        ("sustainable design", "mintel", 4, 0.55),

        # ManpowerGroup — trabalho, RH
        ("future of work", "manpowergroup", 8, 0.80),
        ("hybrid work", "manpowergroup", 7, 0.75),
        ("digital transformation", "manpowergroup", 5, 0.60),
        ("mental health at work", "manpowergroup", 4, 0.55),

        # Deloitte — business, consultoria
        ("digital transformation", "deloitte", 9, 0.85),
        ("esg", "deloitte", 8, 0.80),
        ("artificial intelligence", "deloitte", 7, 0.75),
        ("supply chain resilience", "deloitte", 6, 0.70),
        ("cybersecurity", "deloitte", 5, 0.65),
        ("future of work", "deloitte", 4, 0.55),
    ]

    run_id = "diag-run-001"
    pipeline.tracker.conn.execute(
        "INSERT INTO run (id, started_at, status) VALUES (?, datetime('now'), 'completed')",
        (run_id,),
    )
    for topic_name, source_id, freq, rel in detections:
        tid = topic_ids[topic_name]
        pipeline.tracker.conn.execute(
            "INSERT INTO topic_detection "
            "(topic_id, source_id, run_id, report_title, report_url, matched_keyword, frequency, relevance) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, source_id, run_id,
             f"Report: {topic_name}", f"https://example.com/{source_id}/{topic_name}",
             topic_name, freq, rel),
        )

    # Atualiza métricas reais dos tópicos
    pipeline.tracker._refresh_source_topic_cache()
    # Atualiza contadores dos tópicos manualmente para refletir dados reais
    pipeline.tracker.conn.execute("""
        UPDATE topic SET
            detection_count = (SELECT COUNT(*) FROM topic_detection WHERE topic_id = topic.id),
            source_count = (SELECT COUNT(DISTINCT source_id) FROM topic_detection WHERE topic_id = topic.id),
            run_count = (SELECT COUNT(DISTINCT run_id) FROM topic_detection WHERE topic_id = topic.id)
    """)
    pipeline.tracker._update_trend_statuses()

    pipeline.tracker.conn.commit()
    return pipeline


def formatar_tabela(headers, rows, col_widths=None):
    """Formata tabela ASCII."""
    if not rows:
        return "(sem dados)"
    if not col_widths:
        col_widths = [max(len(str(h)), max((len(str(r[i])) for r in rows), default=0)) for i, h in enumerate(headers)]
    sep = "+" + "+".join("-" * (w + 2) for w in col_widths) + "+"

    lines = [sep]
    header_line = "|" + "|".join(f" {h:<{w}} " for h, w in zip(headers, col_widths)) + "|"
    lines.append(header_line)
    lines.append(sep)
    for row in rows:
        line = "|" + "|".join(f" {str(row[i]):<{w}} " for i, w in enumerate(col_widths)) + "|"
        lines.append(line)
    lines.append(sep)
    return "\n".join(lines)


def main():
    print()
    print("=" * 85)
    print("  DIAGNÓSTICO: TEMAS ABORDADOS POR FONTE")
    print("  Trend Report — Stay Ahead")
    print("=" * 85)

    pipeline = criar_pipeline_teste()
    tracker = pipeline.tracker
    engine = pipeline.engine

    try:
        # ── 1. Visão Geral ──
        print("\n📊 VISÃO GERAL")
        print("-" * 85)
        total_topics = tracker.conn.execute("SELECT COUNT(*) FROM topic").fetchone()[0]
        total_detections = tracker.conn.execute("SELECT COUNT(*) FROM topic_detection").fetchone()[0]
        total_sources = tracker.conn.execute("SELECT COUNT(*) FROM source").fetchone()[0]
        cache_rows = tracker.conn.execute("SELECT COUNT(*) FROM source_topic_cache").fetchone()[0]

        print(f"  Total de fontes:    {total_sources}")
        print(f"  Total de tópicos:   {total_topics}")
        print(f"  Total de detecções: {total_detections}")
        print(f"  Cache fonte-tópico: {cache_rows} entradas")

        # ── 2. Tópicos por fonte (tabela detalhada) ──
        print("\n📋 TODOS OS TÓPICOS POR FONTE (source_topic_cache)")
        print("-" * 85)

        fonte_rows = tracker.conn.execute("""
            SELECT
                s.name AS fonte,
                stc.topic_name AS topico,
                stc.topic_category AS categoria,
                stc.topic_status AS status,
                stc.trend_score AS score,
                stc.detection_count AS deteccoes,
                stc.last_detected AS ultima_detec
            FROM source_topic_cache stc
            JOIN source s ON s.id = stc.source_id
            ORDER BY s.name, stc.trend_score DESC
        """).fetchall()

        headers = ["Fonte", "Tópico", "Categoria", "Status", "Score", "Dets", "Última"]
        col_widths = [22, 28, 14, 13, 7, 5, 20]
        rows = []
        for r in fonte_rows:
            rows.append([
                r["fonte"][:20],
                r["topico"][:26],
                r["categoria"][:12],
                r["status"][:11],
                f"{r['score']:.2f}",
                str(r["deteccoes"]),
                r["ultima_detec"][:18] if r["ultima_detec"] else "—",
            ])

        print(formatar_tabela(headers, rows, col_widths))

        # ── 3. Resumo por fonte ──
        print("\n📊 RESUMO POR FONTE")
        print("-" * 85)

        resumo_rows = tracker.conn.execute("""
            SELECT
                s.name,
                s.category,
                s.language,
                COUNT(stc.topic_id) AS total_topicos,
                SUM(CASE WHEN stc.topic_status IN ('trending','established') THEN 1 ELSE 0 END) AS hot,
                SUM(CASE WHEN stc.topic_status = 'emerging' THEN 1 ELSE 0 END) AS emerging,
                GROUP_CONCAT(stc.topic_name, ', ') AS topicos_lista
            FROM source s
            LEFT JOIN source_topic_cache stc ON stc.source_id = s.id
            GROUP BY s.id
            ORDER BY total_topicos DESC, hot DESC
        """).fetchall()

        r_headers = ["Fonte", "Cat", "Lang", "Total", "Hot", "Emerg", "Tópicos"]
        r_widths = [22, 12, 4, 6, 4, 6, 60]
        r_data = []
        for r in resumo_rows:
            topicos = r["topicos_lista"] if r["topicos_lista"] else "—"
            r_data.append([
                r["name"][:20],
                r["category"][:10],
                r["language"],
                str(r["total_topicos"]),
                str(r["hot"]),
                str(r["emerging"]),
                topicos[:58],
            ])

        print(formatar_tabela(r_headers, r_data, r_widths))

        # ── 4. Cobertura cruzada (tópicos multi-fonte) ──
        print("\n🔗 TÓPICOS COM MAIOR COBERTURA (multi-fonte)")
        print("-" * 85)

        cross_rows = tracker.conn.execute("""
            WITH source_counts AS (
                SELECT topic_id, COUNT(DISTINCT source_id) AS num_fontes
                FROM topic_detection
                GROUP BY topic_id
                HAVING num_fontes >= 2
            )
            SELECT
                t.display_name AS topico,
                t.category,
                sc.num_fontes,
                GROUP_CONCAT(s.name, ', ') AS fontes
            FROM topic t
            JOIN source_counts sc ON sc.topic_id = t.id
            JOIN topic_detection td ON td.topic_id = t.id
            JOIN source s ON s.id = td.source_id
            GROUP BY t.id
            ORDER BY sc.num_fontes DESC, t.display_name
        """).fetchall()

        c_headers = ["Tópico", "Categoria", "Fontes", "Cobertura"]
        c_widths = [30, 14, 8, 50]
        c_data = []
        for r in cross_rows:
            c_data.append([
                r["topico"][:28],
                r["category"][:12],
                str(r["num_fontes"]),
                r["fontes"][:48] if r["fontes"] else "—",
            ])
        print(formatar_tabela(c_headers, c_data, c_widths))

        # ── 5. Tópicos exclusivos por fonte (diferencial) ──
        print("\n🎯 TÓPICOS EXCLUSIVOS POR FONTE (diferencial)")
        print("-" * 85)

        excl_rows = tracker.conn.execute("""
            SELECT t.display_name, t.category, s.name AS fonte
            FROM topic t
            JOIN topic_detection td ON td.topic_id = t.id
            JOIN source s ON s.id = td.source_id
            WHERE t.id IN (
                SELECT topic_id FROM topic_detection
                GROUP BY topic_id HAVING COUNT(DISTINCT source_id) = 1
            )
            GROUP BY t.id, s.name
            ORDER BY s.name, t.display_name
        """).fetchall()

        if excl_rows:
            current_fonte = ""
            for r in excl_rows:
                if r["fonte"] != current_fonte:
                    current_fonte = r["fonte"]
                    print(f"\n  {current_fonte}:")
                print(f"    • {r['display_name']} ({r['category']})")
        else:
            print("  (nenhum tópico exclusivo — todos aparecem em ≥2 fontes)")

        # ── 6. Ranking de fontes por assunto (exemplo de priorização) ──
        print("\n⭐ PRIORIZAÇÃO POR ASSUNTO (exemplos)")
        print("-" * 85)

        exemplos = [
            (["artificial intelligence"], "Artificial Intelligence"),
            (["esg", "sustainability"], "ESG + Sustainability"),
            (["social commerce", "influencer marketing"], "Social Commerce + Influencer"),
            (["sustainable design", "inclusive design"], "Design Sustentável"),
            (["future of work", "hybrid work"], "Future of Work"),
            (["health equity", "mental health at work"], "Saúde"),
        ]

        for interesses, label in exemplos:
            resultado = engine.prioritize_sources_by_interests(interesses)
            top_3 = [r for r in resultado if r["match_score"] > 0][:3]
            print(f"\n  🔍 \"{label}\":")
            if top_3:
                for i, r in enumerate(top_3, 1):
                    print(f"    {i}. {r['source_name']:<20} score={r['match_score']:.1f}  "
                          f"({r['matched_count']} tópicos: {', '.join(r['matched_topics'][:3])})")
            else:
                print("    (nenhuma fonte com match)")

        # ── 7. Categorias cobertas ──
        print("\n📂 DISTRIBUIÇÃO POR CATEGORIA")
        print("-" * 85)
        cat_rows = tracker.conn.execute("""
            SELECT category, COUNT(*) AS n
            FROM topic
            GROUP BY category
            ORDER BY n DESC
        """).fetchall()
        for r in cat_rows:
            bar = "█" * r["n"]
            print(f"  {r['category']:<15} {r['n']:>2} tópicos  {bar}")

    finally:
        pipeline.close()

    print()
    print("=" * 85)
    print("  Diagnóstico concluído.")
    print("=" * 85)
    print()


if __name__ == "__main__":
    main()