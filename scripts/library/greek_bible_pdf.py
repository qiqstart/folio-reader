#!/usr/bin/env python3
"""
Greek New Testament PDF builder for the Folio library pipeline (qiqstart/folio-reader#6).

Uses ReportLab with embedded subset Noto Serif (Regular, Bold, Italic; SIL OFL 1.1),
which covers the full polytonic Greek Extended Unicode block cleanly. Produces compact,
fully searchable LTR PDFs with nested book and chapter bookmarks (287 entries total,
within Folio's 400-entry outline limit).
"""

from __future__ import annotations

import json
import sys
import os
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import punctuation as punct  # noqa: E402

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
)

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / "fonts"

PAGE_W = 5.5 * 72  # 396 pt
PAGE_H = 8.5 * 72  # 612 pt
MARGIN_L = 44
MARGIN_R = 44
MARGIN_T = 50
MARGIN_B = 46

INK_COLOR = HexColor("#1e1a16")
MUTED_COLOR = HexColor("#5e5347")
RULE_COLOR = HexColor("#b9aa96")
ACCENT_COLOR = HexColor("#6b2d22")

NT_BOOKS = [
    ("Matt", "Κατὰ Ματθαῖον", "Matthew"),
    ("Mark", "Κατὰ Μᾶρκον", "Mark"),
    ("Luke", "Κατὰ Λουκᾶν", "Luke"),
    ("John", "Κατὰ Ἰωάννην", "John"),
    ("Acts", "Πράξεις Ἀποστόλων", "Acts"),
    ("Rom", "Πρὸς Ῥωμαίους", "Romans"),
    ("1Cor", "Πρὸς Κορινθίους Αʹ", "1 Corinthians"),
    ("2Cor", "Πρὸς Κορινθίους Βʹ", "2 Corinthians"),
    ("Gal", "Πρὸς Γαλάτας", "Galatians"),
    ("Eph", "Πρὸς Ἐφεσίους", "Ephesians"),
    ("Phil", "Πρὸς Φιλιππησίους", "Philippians"),
    ("Col", "Πρὸς Κολοσσαεῖς", "Colossians"),
    ("1Thess", "Πρὸς Θεσσαλονικεῖς Αʹ", "1 Thessalonians"),
    ("2Thess", "Πρὸς Θεσσαλονικεῖς Βʹ", "2 Thessalonians"),
    ("1Tim", "Πρὸς Τιμόθεον Αʹ", "1 Timothy"),
    ("2Tim", "Πρὸς Τιμόθεον Βʹ", "2 Timothy"),
    ("Titus", "Πρὸς Τίτον", "Titus"),
    ("Phlm", "Πρὸς Φιλήμονα", "Philemon"),
    ("Heb", "Πρὸς Ἑβραίους", "Hebrews"),
    ("Jas", "Ἰακώβου", "James"),
    ("1Pet", "Πέτρου Αʹ", "1 Peter"),
    ("2Pet", "Πέτρου Βʹ", "2 Peter"),
    ("1John", "Ἰωάννου Αʹ", "1 John"),
    ("2John", "Ἰωάννου Βʹ", "2 John"),
    ("3John", "Ἰωάννου Γʹ", "3 John"),
    ("Jude", "Ἰούδα", "Jude"),
    ("Rev", "Ἀποκάλυψις Ἰωάννου", "Revelation"),
]

_FONTS_REGISTERED = False


def register_fonts():
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    pdfmetrics.registerFont(TTFont("NotoSerif", str(FONT_DIR / "NotoSerif-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("NotoSerif-Bold", str(FONT_DIR / "NotoSerif-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("NotoSerif-Italic", str(FONT_DIR / "NotoSerif-Italic.ttf")))
    pdfmetrics.registerFontFamily(
        "NotoSerif",
        normal="NotoSerif",
        bold="NotoSerif-Bold",
        italic="NotoSerif-Italic",
        boldItalic="NotoSerif-Bold",
    )
    _FONTS_REGISTERED = True


def find_study_engine_canon(rel_path: str) -> Path:
    env_root = os.environ.get("STUDY_ENGINE_ROOT")
    candidates = []
    if env_root:
        candidates.append(Path(env_root) / rel_path)
    for d in ("/workspace/study-engine-kd", "/workspace/study-engine-merge", "/workspace/study-engine"):
        candidates.append(Path(d) / rel_path)
    for c in candidates:
        if c.is_dir():
            return c
    raise SystemExit(f"Study Engine bundled canon not found at {rel_path}; set STUDY_ENGINE_ROOT")


class ThinRule(Flowable):
    def __init__(self, width: float, color=RULE_COLOR, thickness: float = 0.6):
        super().__init__()
        self.width = width
        self.height = thickness + 6
        self.color = color
        self.thickness = thickness

    def draw(self):
        self.canv.saveState()
        self.canv.setStrokeColor(self.color)
        self.canv.setLineWidth(self.thickness)
        self.canv.line(0, 3, self.width, 3)
        self.canv.restoreState()


class BookmarkMarker(Flowable):
    def __init__(self, key: str, title: str, level: int = 0):
        super().__init__()
        self.key = key
        self.title = title
        self.level = level
        self.width = 0
        self.height = 0

    def draw(self):
        self.canv.bookmarkPage(self.key)
        self.canv.addOutlineEntry(self.title, self.key, level=self.level, closed=(self.level == 0))


class HeaderFooterDoc(BaseDocTemplate):
    def __init__(self, filename, **kwargs):
        self.running_book = ""
        super().__init__(filename, **kwargs)

    def afterFlowable(self, flowable):
        if hasattr(flowable, "_running_book"):
            self.running_book = flowable._running_book


def draw_body_chrome(canvas, doc):
    canvas.saveState()
    if doc.running_book:
        canvas.setFont("NotoSerif-Italic", 8.5)
        canvas.setFillColor(MUTED_COLOR)
        canvas.drawCentredString(PAGE_W / 2, PAGE_H - 30, doc.running_book)
        canvas.setStrokeColor(RULE_COLOR)
        canvas.setLineWidth(0.4)
        canvas.line(MARGIN_L, PAGE_H - 35, PAGE_W - MARGIN_R, PAGE_H - 35)
    canvas.setFont("NotoSerif", 9)
    canvas.setFillColor(MUTED_COLOR)
    canvas.drawCentredString(PAGE_W / 2, 24, str(doc.page))
    canvas.restoreState()


def build_greek_bible_pdf(out_path: Path, spec: dict) -> tuple[int, int]:
    register_fonts()
    canon_dir = find_study_engine_canon(spec["path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)

    st_cover_title = ParagraphStyle(
        "CoverTitle", fontName="NotoSerif-Bold", fontSize=24, leading=30,
        alignment=TA_CENTER, textColor=INK_COLOR, spaceAfter=10,
    )
    st_cover_sub = ParagraphStyle(
        "CoverSub", fontName="NotoSerif-Italic", fontSize=12.5, leading=17,
        alignment=TA_CENTER, textColor=MUTED_COLOR, spaceAfter=18,
    )
    st_cover_attr = ParagraphStyle(
        "CoverAttr", fontName="NotoSerif", fontSize=9, leading=13.5,
        alignment=TA_CENTER, textColor=MUTED_COLOR,
    )
    st_book = ParagraphStyle(
        "BookTitle", fontName="NotoSerif-Bold", fontSize=19, leading=24,
        alignment=TA_CENTER, textColor=ACCENT_COLOR, spaceBefore=6, spaceAfter=8, keepWithNext=True,
    )
    st_book_en = ParagraphStyle(
        "BookEn", fontName="NotoSerif-Italic", fontSize=10.5, leading=14,
        alignment=TA_CENTER, textColor=MUTED_COLOR, spaceAfter=10, keepWithNext=True,
    )
    st_ch = ParagraphStyle(
        "Chapter", fontName="NotoSerif-Bold", fontSize=13.5, leading=18,
        alignment=TA_LEFT, textColor=ACCENT_COLOR, spaceBefore=12, spaceAfter=4, keepWithNext=True,
    )
    st_body = ParagraphStyle(
        "Body", fontName="NotoSerif", fontSize=13.5, leading=19.5,
        alignment=TA_JUSTIFY, textColor=INK_COLOR, spaceAfter=5,
    )

    body_w = PAGE_W - MARGIN_L - MARGIN_R
    story = [
        Spacer(1, 105),
        Paragraph(xml_escape(spec["cover_title"]), st_cover_title),
        ThinRule(110),
        Spacer(1, 8),
        Paragraph(xml_escape(spec["cover_sub"]), st_cover_sub),
        Spacer(1, 130),
        Paragraph(spec["cover_attr_html"], st_cover_attr),
        NextPageTemplate("body"),
        PageBreak(),
    ]

    for b_idx, (code, gr_name, en_name) in enumerate(NT_BOOKS):
        f = canon_dir / f"{code}.json"
        if not f.exists():
            continue
        data = json.loads(f.read_text("utf-8"))
        if b_idx > 0:
            story.append(PageBreak())
        story.append(BookmarkMarker(f"bk_{code}", f"{gr_name} ({en_name})", level=0))
        p_book = Paragraph(xml_escape(gr_name), st_book)
        p_book._running_book = gr_name
        story.append(p_book)
        story.append(Paragraph(xml_escape(en_name), st_book_en))
        story.append(ThinRule(body_w))
        story.append(Spacer(1, 4))

        for ch_idx, verses in enumerate(data["chapters"], start=1):
            story.append(BookmarkMarker(f"ch_{code}_{ch_idx}", f"{gr_name} {ch_idx}", level=1))
            story.append(Paragraph(f"{xml_escape(gr_name)} {ch_idx}", st_ch))
            v_parts = []
            for v_idx, raw_txt in enumerate(verses, start=1):
                txt = " ".join(raw_txt.split())
                if not txt:
                    continue
                v_parts.append(
                    f'<super><font name="NotoSerif-Bold" size="8.5" color="#6b5d4d">{v_idx}</font></super>&nbsp;{xml_escape(punct.bind_latin(txt))}'
                )
            for i in range(0, len(v_parts), 5):
                story.append(Paragraph(" ".join(v_parts[i : i + 5]), st_body))

    doc = HeaderFooterDoc(
        str(out_path),
        pagesize=(PAGE_W, PAGE_H),
        leftMargin=MARGIN_L,
        rightMargin=MARGIN_R,
        topMargin=MARGIN_T,
        bottomMargin=MARGIN_B,
        title=spec["pdf_title"],
        author=spec["pdf_author"],
    )
    frame = Frame(MARGIN_L, MARGIN_B, body_w, PAGE_H - MARGIN_T - MARGIN_B, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([
        PageTemplate(id="cover", frames=[frame]),
        PageTemplate(id="body", frames=[frame], onPage=draw_body_chrome),
    ])
    doc.build(story)
    return doc.page, out_path.stat().st_size
