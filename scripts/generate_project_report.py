"""Generate the project presentation PDF from docs/rapport_projet.md.

Run from the project root with: .venv/bin/python scripts/generate_project_report.py
Only the report and its existing screenshots are read; application data is not used.
"""

from pathlib import Path
import re
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    PageBreak,
    PageTemplate,
    Paragraph,
    Preformatted,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/rapport_projet.md"
OUTPUT = ROOT / "docs/rapport_projet.pdf"
GREEN = colors.HexColor("#173d33")
TEXT = colors.HexColor("#293b34")
MUTED = colors.HexColor("#66766c")
PALE = colors.HexColor("#f0f5ed")
RULE = colors.HexColor("#dde5dc")
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 1.9 * cm
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN


def register_fonts():
    directory = Path(reportlab.__file__).parent / "fonts"
    for name, filename in (
        ("ReportSans", "Vera.ttf"),
        ("ReportSansBold", "VeraBd.ttf"),
        ("ReportSansItalic", "VeraIt.ttf"),
        ("ReportSansBoldItalic", "VeraBI.ttf"),
    ):
        pdfmetrics.registerFont(TTFont(name, str(directory / filename)))
    pdfmetrics.registerFontFamily(
        "ReportSans",
        normal="ReportSans",
        bold="ReportSansBold",
        italic="ReportSansItalic",
        boldItalic="ReportSansBoldItalic",
    )


def make_styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            "ReportBody",
            fontName="ReportSans",
            fontSize=10,
            leading=15.6,
            textColor=TEXT,
            spaceAfter=9,
            allowWidows=0,
            allowOrphans=0,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportH1",
            parent=styles["ReportBody"],
            fontName="ReportSansBold",
            fontSize=15.2,
            leading=21,
            textColor=GREEN,
            spaceBefore=20,
            spaceAfter=12,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportH2",
            parent=styles["ReportBody"],
            fontName="ReportSansBold",
            fontSize=11.5,
            leading=17,
            textColor=GREEN,
            spaceBefore=12,
            spaceAfter=7,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportBullet",
            parent=styles["ReportBody"],
            leftIndent=12,
            bulletIndent=1,
            spaceAfter=7,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportCode",
            fontName="Courier",
            fontSize=8.1,
            leading=12,
            textColor=GREEN,
            backColor=PALE,
            borderPadding=12,
            spaceBefore=5,
            spaceAfter=15,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportCell",
            parent=styles["ReportBody"],
            fontSize=8.2,
            leading=12.1,
            spaceAfter=0,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportCellHeader",
            parent=styles["ReportCell"],
            fontName="ReportSansBold",
            textColor=colors.white,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportCaption",
            parent=styles["ReportBody"],
            fontSize=8.5,
            leading=12.5,
            textColor=MUTED,
            alignment=TA_CENTER,
            spaceBefore=10,
            spaceAfter=12,
        )
    )
    return styles


def inline(value):
    value = escape(value)
    value = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", value)
    value = re.sub(r"`([^`]+)`", r'<font name="Courier" size="8.8">\1</font>', value)
    # Local source references remain readable when the PDF is shared separately.
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    return value


def draw_page(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(colors.white)
    canvas.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT, fill=1, stroke=0)
    if doc.page > 1:
        canvas.setFont("ReportSansBold", 11)
        canvas.setFillColor(GREEN)
        canvas.drawString(MARGIN, PAGE_HEIGHT - 1.05 * cm, "résidia.")
        canvas.setFont("ReportSans", 8)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(
            PAGE_WIDTH - MARGIN,
            PAGE_HEIGHT - 1.05 * cm,
            "Rapport de présentation du projet",
        )
        canvas.setStrokeColor(RULE)
        canvas.line(
            MARGIN,
            PAGE_HEIGHT - 1.32 * cm,
            PAGE_WIDTH - MARGIN,
            PAGE_HEIGHT - 1.32 * cm,
        )
    canvas.setStrokeColor(RULE)
    canvas.line(MARGIN, 1.4 * cm, PAGE_WIDTH - MARGIN, 1.4 * cm)
    canvas.setFont("ReportSans", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, 0.97 * cm, "Résidia · Version web 1.0 · Novembre 2026")
    canvas.drawRightString(PAGE_WIDTH - MARGIN, 0.97 * cm, f"Page {doc.page}")
    canvas.restoreState()


class ReportDocument(BaseDocTemplate):
    def __init__(self, filename):
        super().__init__(
            str(filename),
            pagesize=A4,
            title="Résidia — Rapport fonctionnel et technique",
            author="Projet Résidia",
            subject="Description des fonctionnalités et de l’architecture de la version web",
            leftMargin=MARGIN,
            rightMargin=MARGIN,
            topMargin=1.9 * cm,
            bottomMargin=1.9 * cm,
        )
        frame = Frame(
            MARGIN,
            1.9 * cm,
            CONTENT_WIDTH,
            PAGE_HEIGHT - 3.8 * cm,
            id="content",
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
        )
        self.addPageTemplates(PageTemplate(id="report", frames=frame, onPage=draw_page))

    def beforeDocument(self):
        self.heading_counter = 0

    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph) and flowable.style.name == "ReportH1":
            self.heading_counter += 1
            key = f"section-{self.heading_counter}"
            title = flowable.getPlainText()
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(title, key, level=0, closed=False)
            self.notify("TOCEntry", (0, title, self.page, key))


def cover(styles):
    brand = ParagraphStyle(
        "CoverBrand",
        fontName="ReportSansBold",
        fontSize=44,
        leading=55,
        textColor=GREEN,
    )
    title = ParagraphStyle(
        "CoverTitle",
        fontName="ReportSansBold",
        fontSize=27,
        leading=37,
        textColor=GREEN,
    )
    subtitle = ParagraphStyle(
        "CoverSubtitle",
        parent=styles["ReportBody"],
        fontSize=14,
        leading=22,
        textColor=MUTED,
    )
    tag = ParagraphStyle(
        "CoverTag",
        parent=styles["ReportBody"],
        fontSize=9.5,
        leading=16,
        textColor=MUTED,
    )
    return [
        Spacer(1, 1.45 * cm),
        Paragraph("résidia.", brand),
        Spacer(1, 1.1 * cm),
        Paragraph("Rapport de présentation<br/>fonctionnelle et technique", title),
        Spacer(1, 0.6 * cm),
        Paragraph("Gestion immobilière et maintenance après-vente", subtitle),
        Spacer(1, 1 * cm),
        Paragraph(
            "Patrimoine · Achats · Inspections manuelles<br/>Signalements · Interventions · Rapports · Sécurité",
            tag,
        ),
        Spacer(1, 1.5 * cm),
        Paragraph("<b>Version décrite :</b> archive de l’application web V1", styles["ReportBody"]),
        Paragraph("<b>Date :</b> 1er novembre 2026", styles["ReportBody"]),
        Paragraph(
            "<b>Base documentaire :</b> code source, architecture et résultats de vérification du projet.",
            styles["ReportBody"],
        ),
        Spacer(1, 0.7 * cm),
        Paragraph(
            "Depuis le 2 novembre 2026, les règles actuelles sont décrites dans docs/regles_metier_v2.md et "
            "docs/verification_v2.md. V2 remplace notamment la résolution automatique et les rapports recalculés décrits ici.",
            tag,
        ),
        Paragraph(
            "Les fonctionnalités de V1 et les évolutions envisagées sont distinguées dans ce document. "
            "Les utilisateurs, biens et situations de démonstration sont fictifs.",
            tag,
        ),
        PageBreak(),
    ]


def make_table(lines, styles):
    rows = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        style = styles["ReportCellHeader"] if not rows else styles["ReportCell"]
        rows.append([Paragraph(inline(cell), style) for cell in cells])
    columns = len(rows[0])
    ratios = {2: [0.31, 0.69], 3: [0.26, 0.37, 0.37], 4: [0.18, 0.29, 0.27, 0.26]}
    widths = [
        CONTENT_WIDTH * ratio for ratio in ratios.get(columns, [1 / columns] * columns)
    ]
    table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), GREEN),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, GREEN),
                ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
            ]
        )
    )
    return [Spacer(1, 4), table, Spacer(1, 12)]


def parse_markdown(text, styles):
    lines = text.splitlines()
    index = 0
    # The PDF cover replaces the source title and its introductory metadata.
    while index < len(lines) and not lines[index].startswith("## "):
        index += 1
    content = []
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.startswith("```"):
            block = []
            index += 1
            while index < len(lines) and not lines[index].startswith("```"):
                block.append(lines[index])
                index += 1
            content.append(Preformatted("\n".join(block), styles["ReportCode"]))
            index += 1
            continue
        if line.startswith("|"):
            block = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                block.append(lines[index])
                index += 1
            content.extend(make_table(block, styles))
            continue
        if line.startswith("### "):
            content.append(Paragraph(inline(line[4:]), styles["ReportH2"]))
            index += 1
            continue
        if line.startswith("## "):
            content.append(Paragraph(inline(line[3:]), styles["ReportH1"]))
            index += 1
            continue
        if line.startswith("- "):
            content.append(
                Paragraph(inline(line[2:]), styles["ReportBullet"], bulletText="•")
            )
            index += 1
            continue
        paragraph = [line]
        index += 1
        while (
            index < len(lines)
            and lines[index].strip()
            and not lines[index].startswith(("#", "|", "- ", "```"))
        ):
            paragraph.append(lines[index].strip())
            index += 1
        content.append(Paragraph(inline(" ".join(paragraph)), styles["ReportBody"]))
    return content


def illustrations(styles):
    content = [
        PageBreak(),
        Paragraph("Annexe — Illustrations de l’application", styles["ReportH1"]),
    ]
    for index, (filename, title) in enumerate(
        (
            (
                "dashboard-desktop.png",
                "Tableau de bord administrateur — données fictives",
            ),
            ("dashboard-mobile.png", "Espace client sur mobile — données fictives"),
        )
    ):
        path = SOURCE.parent / filename
        if not path.is_file():
            continue
        if index:
            content.append(PageBreak())
        content.append(Paragraph(title, styles["ReportH2"]))
        photo = Image(str(path))
        photo._restrictSize(CONTENT_WIDTH, 20 * cm)
        photo.hAlign = "CENTER"
        content.append(photo)
        content.append(
            Paragraph(
                "Capture de l’interface de démonstration de Résidia.",
                styles["ReportCaption"],
            )
        )
    return content


def main():
    register_fonts()
    styles = make_styles()
    document = ReportDocument(OUTPUT)
    contents = TableOfContents()
    contents.levelStyles = [
        ParagraphStyle(
            "ReportTOC",
            fontName="ReportSans",
            fontSize=9.3,
            leading=14.2,
            leftIndent=0,
            firstLineIndent=0,
            textColor=GREEN,
            spaceBefore=0,
        )
    ]
    story = cover(styles)
    story.extend(
        [
            Paragraph(
                "Sommaire",
                ParagraphStyle(
                    "TOCTitle", parent=styles["ReportH1"], fontSize=23, leading=30
                ),
            ),
            Spacer(1, 12),
            contents,
            PageBreak(),
        ]
    )
    story.extend(parse_markdown(SOURCE.read_text(), styles))
    story.extend(illustrations(styles))
    document.multiBuild(story)
    print(f"PDF généré : {OUTPUT}")


if __name__ == "__main__":
    main()
