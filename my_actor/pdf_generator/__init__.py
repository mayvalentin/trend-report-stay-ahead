"""PDF Generator — Builds the final Trend Report PDF.

Uses reportlab to create a professional PDF with:
- Cover page
- Table of contents
- One section per report (with summary and metadata)
- Trend Score summary
- Opportunities analysis
"""

import io
import os
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm, mm
from reportlab.lib.colors import HexColor, white, black
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak,
    Table, TableStyle, Image, HRFlowable,
)
from my_actor.config import PDF_CONFIG
from my_actor.scrapers.base import TrendReport
from my_actor.pipeline.section_limits import group_by_source, MAX_PAGES_PER_SECTION


class PdfBuilder:
    """Build the complete Trend Report PDF."""

    def __init__(self, reports: list[TrendReport], language: str = "pt"):
        self.reports = reports
        self.lang = language
        self.accent = HexColor(PDF_CONFIG["accent_color"])
        self.dark = HexColor(PDF_CONFIG["dark_bg"])
        self.light = HexColor(PDF_CONFIG["light_bg"])
        self.width, self.height = A4
        self.story = []
        self._setup_styles()

    def _setup_styles(self):
        """Configure paragraph styles."""
        styles = getSampleStyleSheet()

        self.style_title = ParagraphStyle(
            "CoverTitle", parent=styles["Title"],
            fontSize=PDF_CONFIG["font_size_title"],
            textColor=white,
            alignment=TA_CENTER,
            spaceAfter=12,
        )
        self.style_subtitle = ParagraphStyle(
            "CoverSubtitle", parent=styles["Normal"],
            fontSize=14,
            textColor=HexColor("#B8B5E0"),
            alignment=TA_CENTER,
        )
        self.style_h1 = ParagraphStyle(
            "H1", parent=styles["Heading1"],
            fontSize=PDF_CONFIG["font_size_heading"],
            textColor=self.accent,
            spaceBefore=20,
            spaceAfter=10,
        )
        self.style_h2 = ParagraphStyle(
            "H2", parent=styles["Heading2"],
            fontSize=12,
            textColor=self.dark,
            spaceBefore=15,
            spaceAfter=8,
        )
        self.style_body = ParagraphStyle(
            "Body", parent=styles["Normal"],
            fontSize=PDF_CONFIG["font_size_body"],
            leading=14,
            alignment=TA_JUSTIFY,
            spaceAfter=8,
        )
        self.style_meta = ParagraphStyle(
            "Meta", parent=styles["Normal"],
            fontSize=8,
            textColor=HexColor("#888888"),
            spaceAfter=4,
        )
        self.style_small = ParagraphStyle(
            "Small", parent=styles["Normal"],
            fontSize=8,
            textColor=HexColor("#666666"),
        )

    def _t(self, pt_text: str, en_text: str = "") -> str:
        """Return text in the selected language."""
        if self.lang == "pt":
            return pt_text
        return en_text or pt_text

    def build(self) -> bytes:
        """Build the PDF and return as bytes."""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=2 * cm,
            rightMargin=2 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm,
            title=PDF_CONFIG["title"],
            author=PDF_CONFIG["author"],
        )

        self._add_cover()
        self._add_toc()
        self._add_report_sections()
        self._add_trend_summary()
        self._add_opportunities()

        doc.build(self.story)
        buffer.seek(0)
        return buffer.read()

    def _add_cover(self):
        """Add cover page."""
        # Background rectangle (simulated with a spacer + colored table)
        cover_data = [
            [Paragraph(f"<b>{PDF_CONFIG['title']}</b>", self.style_title)],
            [Paragraph(PDF_CONFIG["subtitle"], self.style_subtitle)],
            [Spacer(1, 20)],
            [Paragraph(self._t(
                f"Gerado em {datetime.now().strftime('%d/%m/%Y')}",
                f"Generated on {datetime.now().strftime('%B %d, %Y')}",
            ), ParagraphStyle("CoverDate", parent=self.style_subtitle, fontSize=10))],
            [Spacer(1, 10)],
            [Paragraph(self._t(
                f"{len(self.reports)} relatórios analisados • "
                f"{len(set(r.source_name for r in self.reports))} fontes",
                f"{len(self.reports)} reports analyzed • "
                f"{len(set(r.source_name for r in self.reports))} sources",
            ), ParagraphStyle("CoverStats", parent=self.style_subtitle, fontSize=9))],
        ]
        cover_table = Table(cover_data, colWidths=[self.width - 4 * cm])
        cover_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), self.dark),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        self.story.append(cover_table)
        self.story.append(PageBreak())

    def _add_toc(self):
        """Add table of contents, grouped by source (one section per source)."""
        title = self._t("## Sumário", "## Table of Contents")
        self.story.append(Paragraph(title, self.style_h1))
        self.story.append(Spacer(1, 10))

        grouped = group_by_source(self.reports)

        for source_name in sorted(grouped.keys()):
            source_reports = grouped[source_name]
            kept_count = min(len(source_reports), MAX_PAGES_PER_SECTION)
            total_count = len(source_reports)

            source_label = f"<b>{source_name}</b>"
            if total_count > MAX_PAGES_PER_SECTION:
                source_label += (
                    f" ({kept_count}/{total_count} "
                    f"{self._t('relatórios', 'reports')})"
                )
            else:
                source_label += f" ({total_count} {self._t('relatórios', 'reports')})"

            self.story.append(Paragraph(source_label, self.style_h2))
            for r in source_reports[:MAX_PAGES_PER_SECTION]:
                self.story.append(Paragraph(
                    f"• {r.report_title[:100]}", self.style_body
                ))

        self.story.append(PageBreak())

    def _add_report_sections(self):
        """Add one section per source, each with at most 3 pages of reports."""
        grouped = group_by_source(self.reports)

        for source_name in sorted(grouped.keys()):
            source_reports = grouped[source_name]
            kept_reports = source_reports[:MAX_PAGES_PER_SECTION]
            omitted_count = len(source_reports) - len(kept_reports)

            # Source section header
            section_title = self._t(
                f"## {source_name}",
                f"## {source_name}",
            )
            self.story.append(Paragraph(section_title, self.style_h1))

            if omitted_count > 0:
                note = self._t(
                    f"({len(kept_reports)} de {len(source_reports)} "
                    f"relatórios exibidos — limite de {MAX_PAGES_PER_SECTION} "
                    f"páginas por fonte)",
                    f"({len(kept_reports)} of {len(source_reports)} "
                    f"reports shown — {MAX_PAGES_PER_SECTION} page limit "
                    f"per source)",
                )
                self.story.append(Paragraph(
                    f"<i>{note}</i>", self.style_meta
                ))
                self.story.append(Spacer(1, 8))

            for report in kept_reports:
                # Report sub-heading within the source section
                report_title = self._t(
                    f"### {report.report_title}",
                    f"### {report.report_title}",
                )
                self.story.append(Paragraph(report_title, self.style_h2))

                # Metadata block
                meta_lines = [
                    f"<b>{self._t('Empresa', 'Company')}:</b> {report.company_name}",
                ]
                if report.report_date:
                    meta_lines.append(
                        f"<b>{self._t('Data', 'Date')}:</b> {report.report_date}"
                    )
                if report.category:
                    cat_label = {
                        "marketing": "Marketing", "design": "Design",
                        "technology": "Tecnologia", "entertainment": "Entretenimento",
                        "media": "Mídia", "business": "Negócios", "general": "Geral",
                    }.get(report.category, report.category)
                    meta_lines.append(
                        f"<b>{self._t('Categoria', 'Category')}:</b> {cat_label}"
                    )
                if report.trend_tags:
                    tags_str = ", ".join(t for t in report.trend_tags if t != "omitted")
                    if tags_str:
                        meta_lines.append(f"<b>Tags:</b> {tags_str}")
                if report.trend_score > 0:
                    meta_lines.append(
                        f"<b>Trend Score:</b> {report.trend_score:.2f}"
                    )

                for line in meta_lines:
                    self.story.append(Paragraph(line, self.style_meta))

                self.story.append(Spacer(1, 6))

                # Summary
                summary_label = self._t("Resumo", "Summary")
                self.story.append(Paragraph(
                    f"<b>{summary_label}:</b>", self.style_body
                ))

                summary_text = report.summary or report.raw_text[:1000] or self._t(
                    "Resumo não disponível para este relatório.",
                    "Summary not available for this report.",
                )
                self.story.append(Paragraph(summary_text[:2000], self.style_body))

                # Source link
                self.story.append(Spacer(1, 6))
                self.story.append(Paragraph(
                    f"<b>{self._t('Link original', 'Original link')}:</b> "
                    f"<font color='{PDF_CONFIG['accent_color']}'>"
                    f"{report.report_url}</font>",
                    self.style_small,
                ))

                if report.download_url:
                    self.story.append(Paragraph(
                        f"<b>{self._t('Download do PDF', 'PDF Download')}:</b> "
                        f"<font color='{PDF_CONFIG['accent_color']}'>"
                        f"{report.download_url}</font>",
                        self.style_small,
                    ))

                # Small separator between reports within the same source
                self.story.append(Spacer(1, 10))
                self.story.append(HRFlowable(
                    width="100%", thickness=0.5,
                    color=HexColor("#e0e0e0"),
                    spaceAfter=6,
                ))

            self.story.append(PageBreak())

    def _add_trend_summary(self):
        """Add trend score summary section."""
        title = self._t("## Resumo de Tendências", "## Trend Summary")
        self.story.append(Paragraph(title, self.style_h1))

        hot = [r for r in self.reports if "hot_trend" in r.trend_tags]
        emerging = [r for r in self.reports if "emerging" in r.trend_tags and "hot_trend" not in r.trend_tags]

        intro = self._t(
            f"Foram analisados {len(self.reports)} relatórios de "
            f"{len(set(r.source_name for r in self.reports))} fontes diferentes. "
            f"{len(hot)} tendências foram classificadas como <b>hot_trend</b> "
            f"(presentes em 2 ou mais fontes no mesmo período) e "
            f"{len(emerging)} como <b>emerging</b>.",
            f"Analyzed {len(self.reports)} reports from "
            f"{len(set(r.source_name for r in self.reports))} different sources. "
            f"{len(hot)} trends classified as <b>hot_trend</b> "
            f"(present in 2+ sources in the same period) and "
            f"{len(emerging)} as <b>emerging</b>.",
        )
        self.story.append(Paragraph(intro, self.style_body))
        self.story.append(Spacer(1, 15))

        # Top hot trends
        if hot:
            hot_label = self._t("### 🔥 Hot Trends", "### 🔥 Hot Trends")
            self.story.append(Paragraph(hot_label, self.style_h2))
            for r in sorted(hot, key=lambda x: x.trend_score, reverse=True)[:10]:
                kw_str = ", ".join(r.keywords_found[:5])
                self.story.append(Paragraph(
                    f"• <b>{r.report_title[:80]}</b> ({r.source_name}) — "
                    f"Score: {r.trend_score:.2f} | Keywords: {kw_str}",
                    self.style_body,
                ))
            self.story.append(Spacer(1, 15))

        # Emerging trends
        if emerging:
            em_label = self._t("### 🌱 Tendências Emergentes", "### 🌱 Emerging Trends")
            self.story.append(Paragraph(em_label, self.style_h2))
            for r in sorted(emerging, key=lambda x: x.trend_score, reverse=True)[:10]:
                kw_str = ", ".join(r.keywords_found[:3])
                self.story.append(Paragraph(
                    f"• <b>{r.report_title[:80]}</b> ({r.source_name}) — "
                    f"Keywords: {kw_str}",
                    self.style_body,
                ))

        self.story.append(PageBreak())

    def _add_opportunities(self):
        """Add opportunities analysis section."""
        title = self._t(
            "## Como Explorar Estas Tendências",
            "## How to Explore These Trends",
        )
        self.story.append(Paragraph(title, self.style_h1))

        intro = self._t(
            "Esta seção apresenta uma análise de como as tendências identificadas "
            "podem ser transformadas em oportunidades de negócio, inovação e "
            "desenvolvimento de novos produtos digitais.",
            "This section presents an analysis of how the identified trends "
            "can be transformed into business opportunities, innovation, and "
            "new digital product development.",
        )
        self.story.append(Paragraph(intro, self.style_body))
        self.story.append(Spacer(1, 12))

        opportunities = self._generate_opportunities()

        for opp in opportunities:
            self.story.append(Paragraph(
                f"<b>{opp['title']}</b>", self.style_h2
            ))
            self.story.append(Paragraph(opp['description'], self.style_body))
            self.story.append(Spacer(1, 8))

    def _generate_opportunities(self) -> list[dict]:
        """Generate opportunity insights based on trend data."""
        hot_keywords = set()
        for r in self.reports:
            if "hot_trend" in r.trend_tags:
                hot_keywords.update(r.keywords_found)

        opportunities = []

        # AI / Generative AI
        ai_keywords = {"ai", "artificial intelligence", "generative ai", "inteligência artificial",
                       "generativa", "ai agents", "agentes", "agentic"}
        if hot_keywords & ai_keywords:
            opportunities.append({
                "title": self._t(
                    "🤖 IA Generativa como Motor de Novos Produtos",
                    "🤖 Generative AI as a New Product Engine",
                ),
                "description": self._t(
                    "A convergência de múltiplas fontes apontando para IA generativa "
                    "indica que este é o momento de criar ferramentas que apliquem "
                    "LLMs e agentes de IA a domínios específicos (saúde, educação, "
                    "finanças, criação de conteúdo). Oportunidades incluem: agentes "
                    "autônomos para tarefas empresariais, ferramentas de criação de "
                    "conteúdo com IA, e plataformas de personalização em massa.",
                    "The convergence of multiple sources pointing to generative AI "
                    "indicates this is the time to build tools applying LLMs and AI "
                    "agents to specific domains (health, education, finance, content "
                    "creation). Opportunities include: autonomous agents for enterprise "
                    "tasks, AI-powered content creation tools, and mass personalization "
                    "platforms.",
                ),
            })

        # Creator Economy / Short-form
        creator_keywords = {"creator economy", "influencer", "short-form video",
                            "economia criadora", "influenciador", "short-form content",
                            "vídeos curtos", "conteúdo curto"}
        if hot_keywords & creator_keywords:
            opportunities.append({
                "title": self._t(
                    "📱 Economia dos Criadores e Conteúdo Short-Form",
                    "📱 Creator Economy and Short-Form Content",
                ),
                "description": self._t(
                    "O crescimento da economia de criadores e do conteúdo de curta "
                    "duração abre espaço para plataformas que conectem marcas a "
                    "criadores, ferramentas de edição e publicação otimizadas para "
                    "short-form, e analytics especializado para este formato.",
                    "The growth of the creator economy and short-form content opens "
                    "space for platforms connecting brands to creators, editing and "
                    "publishing tools optimized for short-form, and specialized "
                    "analytics for this format.",
                ),
            })

        # Sustainability
        sus_keywords = {"sustainable design", "design sustentável", "circular economy",
                        "economia circular", "esg"}
        if hot_keywords & sus_keywords:
            opportunities.append({
                "title": self._t(
                    "🌱 Sustentabilidade como Diferencial Competitivo",
                    "🌱 Sustainability as Competitive Advantage",
                ),
                "description": self._t(
                    "Relatórios de múltiplas fontes confirmam que sustentabilidade "
                    "e ESG deixaram de ser opcionais. Ferramentas de medição de "
                    "impacto ambiental, plataformas de economia circular, e soluções "
                    "de transparência na cadeia de suprimentos são oportunidades "
                    "concretas para novos produtos digitais.",
                    "Reports from multiple sources confirm that sustainability and "
                    "ESG are no longer optional. Environmental impact measurement "
                    "tools, circular economy platforms, and supply chain transparency "
                    "solutions are concrete opportunities for new digital products.",
                ),
            })

        # Privacy / Data
        privacy_keywords = {"privacy-first", "first-party data", "zero-party data",
                            "dados proprietários"}
        if hot_keywords & privacy_keywords:
            opportunities.append({
                "title": self._t(
                    "🔐 Privacidade e Dados First-Party",
                    "🔐 Privacy and First-Party Data",
                ),
                "description": self._t(
                    "Com o fim dos third-party cookies, ferramentas que ajudem "
                    "empresas a coletar, organizar e ativar dados first-party e "
                    "zero-party são altamente demandadas. CDPs acessíveis, soluções "
                    "de consentimento, e analytics privacy-first são oportunidades claras.",
                    "With the end of third-party cookies, tools that help companies "
                    "collect, organize, and activate first-party and zero-party data "
                    "are in high demand. Accessible CDPs, consent solutions, and "
                    "privacy-first analytics are clear opportunities.",
                ),
            })

        # Future of Work
        work_keywords = {"future of work", "futuro do trabalho", "hybrid work",
                         "trabalho híbrido", "employee experience"}
        if hot_keywords & work_keywords:
            opportunities.append({
                "title": self._t(
                    "💼 Futuro do Trabalho e Experiência do Colaborador",
                    "💼 Future of Work and Employee Experience",
                ),
                "description": self._t(
                    "Ferramentas de gestão de equipes híbridas, plataformas de "
                    "employee experience, e soluções de people analytics continuam "
                    "em alta. A tendência aponta para produtos que combinem "
                    "automação com inteligência emocional e bem-estar.",
                    "Hybrid team management tools, employee experience platforms, "
                    "and people analytics solutions remain in high demand. The trend "
                    "points to products combining automation with emotional "
                    "intelligence and well-being.",
                ),
            })

        # Default if no specific opportunities identified
        if not opportunities:
            opportunities.append({
                "title": self._t(
                    "🔍 Explore as Tendências Identificadas",
                    "🔍 Explore the Identified Trends",
                ),
                "description": self._t(
                    "As tendências identificadas neste relatório representam "
                    "oportunidades em potencial. Recomendamos aprofundar a análise "
                    "dos relatórios com maior Trend Score para identificar nichos "
                    "específicos de mercado. Consulte os links originais de cada "
                    "relatório para obter dados completos.",
                    "The trends identified in this report represent potential "
                    "opportunities. We recommend deeper analysis of reports with "
                    "higher Trend Scores to identify specific market niches. See "
                    "the original links for each report for complete data.",
                ),
            })

        return opportunities