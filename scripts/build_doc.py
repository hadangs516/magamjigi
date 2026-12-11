"""docs/설명서.md → docs/마감지기_설명서.pdf (A4, 국문 폰트).

실행: python3 scripts/build_doc.py
"""
from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = Path("/workspace/work/2jo/fonts")
pdfmetrics.registerFont(TTFont("K", str(FONT_DIR / "NanumGothic-Regular.ttf")))
pdfmetrics.registerFont(TTFont("KB", str(FONT_DIR / "NanumGothic-Bold.ttf")))
pdfmetrics.registerFontFamily("K", normal="K", bold="KB", italic="K", boldItalic="KB")
pdfmetrics.registerFontFamily("KB", normal="KB", bold="KB", italic="KB", boldItalic="KB")

NAVY = colors.HexColor("#12233F")
BLUE = colors.HexColor("#1B4F8A")
GRAY = colors.HexColor("#5B6573")
LIGHT = colors.HexColor("#EEF2F7")

styles = {
    "title": ParagraphStyle("title", fontName="KB", fontSize=26, leading=34, textColor=NAVY, spaceAfter=6),
    "sub": ParagraphStyle("sub", fontName="K", fontSize=11.5, leading=18, textColor=GRAY, spaceAfter=4),
    "h2": ParagraphStyle("h2", fontName="KB", fontSize=17, leading=24, textColor=NAVY, spaceBefore=4, spaceAfter=10),
    "h3": ParagraphStyle("h3", fontName="KB", fontSize=12.5, leading=18, textColor=BLUE, spaceBefore=8, spaceAfter=4),
    "p": ParagraphStyle("p", fontName="K", fontSize=10, leading=16.5, textColor=colors.HexColor("#22282F"), alignment=TA_LEFT, spaceAfter=5),
    "li": ParagraphStyle("li", fontName="K", fontSize=10, leading=16.5, textColor=colors.HexColor("#22282F"), leftIndent=12, bulletIndent=2, spaceAfter=2),
    "code": ParagraphStyle("code", fontName="K", fontSize=8.8, leading=13, textColor=colors.HexColor("#23303F"), backColor=LIGHT, borderPadding=6, leftIndent=4, spaceBefore=4, spaceAfter=8),
    "cell": ParagraphStyle("cell", fontName="K", fontSize=8.6, leading=12.5, textColor=colors.HexColor("#22282F")),
    "cellh": ParagraphStyle("cellh", fontName="KB", fontSize=8.6, leading=12.5, textColor=colors.white),
}


def inline(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`(.+?)`", r'<font name="K" backColor="#EEF2F7">\1</font>', text)
    return text


def table_flow(rows: list[list[str]], width: float) -> Table:
    header, body = rows[0], rows[1:]
    data = [[Paragraph(inline(c), styles["cellh"]) for c in header]]
    for r in body:
        r = (r + [""] * len(header))[: len(header)]
        data.append([Paragraph(inline(c), styles["cell"]) for c in r])
    n = len(header)
    if n == 2:
        widths = [width * 0.3, width * 0.7]
    elif n == 3:
        widths = [width * 0.22, width * 0.28, width * 0.5]
    else:
        widths = [width / n] * n
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9D3E0")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return t


def build(md_path: Path, pdf_path: Path) -> None:
    lines = md_path.read_text(encoding="utf-8").split("\n")
    frame_w = A4[0] - 44 * mm
    story: list = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped == "<!-- pagebreak -->":
            story.append(PageBreak())
            i += 1
            continue

        if stripped.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1
            story.append(Paragraph("<br/>".join(inline(b).replace(" ", "&nbsp;") for b in block), styles["code"]))
            continue

        if stripped.startswith("# "):
            story.append(Spacer(1, 40))
            story.append(Paragraph(inline(stripped[2:]), styles["title"]))
            story.append(Spacer(1, 10))
            i += 1
            continue

        if stripped.startswith("## "):
            story.append(Paragraph(inline(stripped[3:]), styles["h2"]))
            i += 1
            continue

        if stripped.startswith("### "):
            story.append(Paragraph(inline(stripped[4:]), styles["h3"]))
            i += 1
            continue

        if stripped.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                if not re.match(r"^[\s\-:|]+$", raw):
                    rows.append([c.strip() for c in raw.split("|")])
                i += 1
            if rows:
                story.append(Spacer(1, 4))
                story.append(table_flow(rows, frame_w))
                story.append(Spacer(1, 8))
            continue

        if stripped.startswith("- "):
            story.append(Paragraph(inline(stripped[2:]), styles["li"], bulletText="·"))
            i += 1
            continue

        if stripped == "":
            i += 1
            continue

        # 문단(연속 줄 병합)
        para = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if nxt == "" or nxt.startswith(("#", "|", "-", "```", "<!--")):
                break
            para.append(nxt)
            i += 1
        text = " ".join(para)
        style = styles["sub"] if len(story) <= 2 else styles["p"]
        story.append(Paragraph(inline(text), style))

    doc = BaseDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=22 * mm,
        rightMargin=22 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title="마감지기 — 설계 설명서",
        author="한지유",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("K", 8)
        canvas.setFillColor(GRAY)
        canvas.drawString(doc.leftMargin, 12 * mm, "마감지기 · 2026 LangChain Personal Agent Hackathon")
        canvas.drawRightString(A4[0] - doc.rightMargin, 12 * mm, str(canvas.getPageNumber()))
        canvas.restoreState()

    doc.addPageTemplates([PageTemplate(id="main", frames=[frame], onPage=footer)])
    doc.build(story)
    print("saved", pdf_path)


if __name__ == "__main__":
    build(ROOT / "docs" / "설명서.md", ROOT / "docs" / "마감지기_설명서.pdf")
