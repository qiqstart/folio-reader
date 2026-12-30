#!/usr/bin/env python3
"""
Build starter PDFs for qiqstart/folio-reader:
  1. starter/holy-bible-bsb.pdf       — Full 66-book Berean Standard Bible (CC0 1.0 Public Domain)
  2. starter/morning-and-evening.pdf  — C. H. Spurgeon's Morning and Evening (Public Domain / CC0 1.0)

Run with:
  uv run --with reportlab python3 scripts/build-starter-pdfs.py
"""

from __future__ import annotations

import concurrent.futures
import html
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

sys.path.insert(0, str(Path(__file__).resolve().parent / "library"))
import punctuation as punct  # noqa: E402

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Flowable,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
STARTER_DIR = REPO_ROOT / "starter"
BSB_CACHE_DIR = Path("/tmp/bsb-cache")
SPURGEON_DIR = Path("/tmp/chspurgeon-mae")

# Classic octavo Bible / devotional trim: 5.5 x 8.5 inches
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

# Characters outside WinAnsi (cp1252) that might appear in texts -> clean ASCII/Latin-1 equivalents
UNICODE_MAP = {
    "\u2018": "\u2018",  # WinAnsi supports curly quotes, em/en dashes, ellipsis
    "\u2019": "\u2019",
    "\u201c": "\u201c",
    "\u201d": "\u201d",
    "\u2013": "\u2013",
    "\u2014": "\u2014",
    "\u2026": "\u2026",
    "\u00a0": " ",
    "\u2009": " ",
    "\u2002": " ",
    "\u2003": " ",
    "\u200b": "",
    "\ufeff": "",
    "\u2011": "-",
    "\u2212": "-",
    # Hebrew acrostic letters (Psalm 119 headings in BSB)
    "\u05d0": "Aleph",
    "\u05d1": "Beth",
    "\u05d2": "Gimel",
    "\u05d3": "Daleth",
    "\u05d4": "He",
    "\u05d5": "Waw",
    "\u05d6": "Zayin",
    "\u05d7": "Heth",
    "\u05d8": "Teth",
    "\u05d9": "Yodh",
    "\u05db": "Kaph",
    "\u05dc": "Lamedh",
    "\u05de": "Mem",
    "\u05e0": "Nun",
    "\u05e1": "Samekh",
    "\u05e2": "Ayin",
    "\u05e4": "Pe",
    "\u05e6": "Tsadhe",
    "\u05e7": "Qoph",
    "\u05e8": "Resh",
    "\u05e9": "Shin",
    "\u05ea": "Taw",
}


def sanitize_winansi(text: str) -> str:
    """Keep text 100% safe for PDF Type1 Times-Roman (cp1252 / WinAnsi)."""
    if not text:
        return ""
    out = []
    for ch in text:
        if ch in UNICODE_MAP:
            out.append(UNICODE_MAP[ch])
            continue
        try:
            ch.encode("cp1252")
            out.append(ch)
        except UnicodeEncodeError:
            pass
    return "".join(out)


def esc(text: str) -> str:
    return xml_escape(sanitize_winansi(text))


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


class Marker(Flowable):
    """Zero-height flowable that updates running header and optionally registers a PDF outline bookmark."""

    def __init__(self, header: str | None = None, bookmark: tuple[str, str, int] | None = None):
        super().__init__()
        self.width = 0
        self.height = 0
        self.header = header
        self.bookmark = bookmark  # (key, title, level)

    def draw(self):
        pass


class BookDocTemplate(BaseDocTemplate):
    def __init__(self, filename: str, title: str, author: str, **kwargs):
        super().__init__(
            filename,
            pagesize=(PAGE_W, PAGE_H),
            leftMargin=MARGIN_L,
            rightMargin=MARGIN_R,
            topMargin=MARGIN_T,
            bottomMargin=MARGIN_B,
            title=title,
            author=author,
            pageCompression=1,
            **kwargs,
        )
        self.current_header = ""
        self._seen_bookmarks: set[str] = set()

        frame = Frame(
            MARGIN_L,
            MARGIN_B,
            PAGE_W - MARGIN_L - MARGIN_R,
            PAGE_H - MARGIN_T - MARGIN_B,
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
            id="body",
        )
        self.addPageTemplates([
            PageTemplate(id="cover", frames=[frame], onPage=self._draw_cover_page),
            PageTemplate(id="body", frames=[frame], onPage=self._draw_body_page),
        ])

    def _draw_cover_page(self, canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(RULE_COLOR)
        canvas.setLineWidth(0.8)
        canvas.rect(22, 22, PAGE_W - 44, PAGE_H - 44, stroke=1, fill=0)
        canvas.setLineWidth(0.4)
        canvas.rect(26, 26, PAGE_W - 52, PAGE_H - 52, stroke=1, fill=0)
        canvas.restoreState()

    def _draw_body_page(self, canvas, doc):
        canvas.saveState()
        if self.current_header:
            canvas.setFont("Times-Italic", 9.5)
            canvas.setFillColor(MUTED_COLOR)
            canvas.drawCentredString(PAGE_W / 2, PAGE_H - 32, self.current_header)
        canvas.setFont("Times-Roman", 9.5)
        canvas.setFillColor(MUTED_COLOR)
        canvas.drawCentredString(PAGE_W / 2, 24, str(doc.page))
        canvas.restoreState()

    def afterFlowable(self, flowable):
        if isinstance(flowable, Marker):
            if flowable.header is not None:
                self.current_header = flowable.header
            if flowable.bookmark is not None:
                key, title, level = flowable.bookmark
                if key not in self._seen_bookmarks:
                    self._seen_bookmarks.add(key)
                    self.canv.bookmarkPage(key)
                    self.canv.addOutlineEntry(title, key, level=level, closed=(level == 0))


# ---------------------------------------------------------------------------
# 1. Berean Standard Bible (BSB) — Full 66 Books
# ---------------------------------------------------------------------------

def fetch_json(url: str, cache_path: Path) -> dict:
    if cache_path.exists():
        return json.loads(cache_path.read_text("utf-8"))
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "folio-reader-builder/1.0"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                raw = resp.read().decode("utf-8")
            data = json.loads(raw)
            cache_path.write_text(raw, "utf-8")
            return data
        except Exception as e:
            if attempt == 3:
                raise RuntimeError(f"Failed fetching {url}: {e}") from e
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"Unreachable: {url}")


def download_all_bsb() -> tuple[list[dict], dict[tuple[str, int], dict]]:
    t0 = time.time()
    books_data = fetch_json(
        "https://bible.helloao.org/api/BSB/books.json",
        BSB_CACHE_DIR / "books.json",
    )
    books = books_data["books"]
    tasks = []
    for b in books:
        bid = b["id"]
        for ch in range(1, b["numberOfChapters"] + 1):
            tasks.append((bid, ch))

    chapters: dict[tuple[str, int], dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        futs = {
            pool.submit(
                fetch_json,
                f"https://bible.helloao.org/api/BSB/{bid}/{ch}.json",
                BSB_CACHE_DIR / bid / f"{ch}.json",
            ): (bid, ch)
            for bid, ch in tasks
        }
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            key = futs[fut]
            chapters[key] = fut.result()
            done += 1
            if done % 250 == 0 or done == len(tasks):
                print(f"  [BSB] fetched/cached {done}/{len(tasks)} chapters ({time.time() - t0:.1f}s)", flush=True)
    return books, chapters


def build_bsb_pdf(out_path: Path):
    books, chapters = download_all_bsb()
    t0 = time.time()

    # Styles — larger readable 13.5pt serif body with 18.5pt leading
    st_cover_kicker = ParagraphStyle(
        "CoverKicker", fontName="Times-Roman", fontSize=11, leading=15,
        alignment=TA_CENTER, textColor=MUTED_COLOR, spaceAfter=10,
    )
    st_cover_title = ParagraphStyle(
        "CoverTitle", fontName="Times-Bold", fontSize=28, leading=34,
        alignment=TA_CENTER, textColor=INK_COLOR, spaceAfter=8,
    )
    st_cover_sub = ParagraphStyle(
        "CoverSub", fontName="Times-Italic", fontSize=15, leading=20,
        alignment=TA_CENTER, textColor=ACCENT_COLOR, spaceAfter=18,
    )
    st_cover_attr = ParagraphStyle(
        "CoverAttr", fontName="Times-Roman", fontSize=10.5, leading=15,
        alignment=TA_CENTER, textColor=MUTED_COLOR, spaceBefore=6,
    )
    st_testament = ParagraphStyle(
        "Testament", fontName="Times-Bold", fontSize=24, leading=30,
        alignment=TA_CENTER, textColor=INK_COLOR, spaceBefore=140, spaceAfter=12,
    )
    st_book = ParagraphStyle(
        "BookTitle", fontName="Times-Bold", fontSize=21, leading=26,
        alignment=TA_CENTER, textColor=INK_COLOR, spaceBefore=6, spaceAfter=10,
    )
    st_chapter = ParagraphStyle(
        "ChapterTitle", fontName="Times-Bold", fontSize=15, leading=20,
        alignment=TA_LEFT, textColor=ACCENT_COLOR, spaceBefore=13, spaceAfter=4,
        keepWithNext=True,
    )
    st_heading = ParagraphStyle(
        "SectionHeading", fontName="Times-BoldItalic", fontSize=13, leading=17,
        alignment=TA_LEFT, textColor=INK_COLOR, spaceBefore=9, spaceAfter=3,
        keepWithNext=True,
    )
    st_subtitle = ParagraphStyle(
        "HebrewSubtitle", fontName="Times-Italic", fontSize=12, leading=16,
        alignment=TA_LEFT, textColor=MUTED_COLOR, spaceBefore=2, spaceAfter=5,
        keepWithNext=True,
    )
    st_prose = ParagraphStyle(
        "Prose", fontName="Times-Roman", fontSize=13.5, leading=18.5,
        alignment=TA_JUSTIFY, textColor=INK_COLOR, firstLineIndent=14,
        spaceBefore=0, spaceAfter=4,
    )
    st_prose_first = ParagraphStyle(
        "ProseFirst", parent=st_prose, firstLineIndent=0,
    )
    # Poetic line styles by indent level (1, 2, 3) — each poetic line on its own line!
    st_poem = {
        1: ParagraphStyle(
            "Poem1", fontName="Times-Roman", fontSize=13.5, leading=18,
            alignment=TA_LEFT, textColor=INK_COLOR,
            leftIndent=22, firstLineIndent=-10, spaceBefore=0, spaceAfter=1.5,
        ),
        2: ParagraphStyle(
            "Poem2", fontName="Times-Roman", fontSize=13.5, leading=18,
            alignment=TA_LEFT, textColor=INK_COLOR,
            leftIndent=38, firstLineIndent=-10, spaceBefore=0, spaceAfter=1.5,
        ),
        3: ParagraphStyle(
            "Poem3", fontName="Times-Roman", fontSize=13.5, leading=18,
            alignment=TA_LEFT, textColor=INK_COLOR,
            leftIndent=52, firstLineIndent=-10, spaceBefore=0, spaceAfter=1.5,
        ),
    }

    def verse_num_markup(num: int) -> str:
        return f'<super><font size="8.5" name="Times-Bold" color="#6b5d4d">{num}</font></super>&nbsp;'

    story = []

    # --- Cover / Title Page ---
    story.append(Spacer(1, 130))
    story.append(Paragraph("THE HOLY BIBLE", st_cover_title))
    story.append(Paragraph("Berean Standard Bible (BSB)", st_cover_sub))
    story.append(ThinRule(PAGE_W - MARGIN_L - MARGIN_R))
    story.append(Spacer(1, 14))
    story.append(Paragraph("Old and New Testaments · Complete 66 Books", st_cover_kicker))
    story.append(Spacer(1, 160))
    story.append(Paragraph(
        "Berean Standard Bible (BSB) · Public Domain (CC0 1.0 Universal).<br/>"
        "Text courtesy of Berean Bible (berean.bible) via Free Use Bible API (bible.helloao.org).<br/>"
        "Typeset for Folio Reader.",
        st_cover_attr,
    ))
    story.append(NextPageTemplate("body"))
    story.append(PageBreak())

    # Key Psalm landmarks for quick TOC jumping (keeps total outline well under Folio's 400-entry limit)
    PSALM_LANDMARKS = {1, 23, 51, 91, 103, 119, 121, 139}

    ot_done = False
    nt_done = False

    for b_idx, book in enumerate(books):
        bid = book["id"]
        bname = book.get("commonName") or book["name"]
        num_ch = book["numberOfChapters"]
        is_nt = book["order"] >= 40

        if not ot_done and not is_nt:
            ot_done = True
            story.append(Marker(header="Old Testament", bookmark=("testament-ot", "Old Testament", 0)))
            story.append(Paragraph("OLD TESTAMENT", st_testament))
            story.append(ThinRule(PAGE_W - MARGIN_L - MARGIN_R))
            story.append(PageBreak())
        elif not nt_done and is_nt:
            nt_done = True
            story.append(PageBreak())
            story.append(Marker(header="New Testament", bookmark=("testament-nt", "New Testament", 0)))
            story.append(Paragraph("NEW TESTAMENT", st_testament))
            story.append(ThinRule(PAGE_W - MARGIN_L - MARGIN_R))
            story.append(PageBreak())
        else:
            story.append(PageBreak())

        story.append(Marker(header=f"{bname} 1", bookmark=(f"book-{bid}", bname, 1)))
        story.append(Paragraph(esc(bname.upper()), st_book))
        story.append(ThinRule(PAGE_W - MARGIN_L - MARGIN_R))
        story.append(Spacer(1, 6))

        for ch_num in range(1, num_ch + 1):
            ch_data = chapters[(bid, ch_num)]
            ch_content = ch_data["chapter"]["content"]

            ch_label = f"Psalm {ch_num}" if bid == "PSA" else (f"Chapter {ch_num}" if num_ch > 1 else "")
            bm = (f"psa-{ch_num}", f"Psalm {ch_num}", 2) if (bid == "PSA" and ch_num in PSALM_LANDMARKS) else None
            story.append(Marker(header=f"{bname} {ch_num}", bookmark=bm))
            if ch_label:
                story.append(Paragraph(esc(ch_label), st_chapter))

            prose_buf: list[str] = []
            first_para_in_section = True
            in_poetry = False

            def flush_prose():
                nonlocal prose_buf, first_para_in_section
                if prose_buf:
                    joined = " ".join(p.strip() for p in prose_buf if p.strip())
                    if joined:
                        st = st_prose_first if first_para_in_section else st_prose
                        story.append(Paragraph(joined, st))
                        first_para_in_section = False
                    prose_buf = []

            for item in ch_content:
                itype = item.get("type")

                if itype == "heading":
                    flush_prose()
                    in_poetry = False
                    parts = []
                    for c in item.get("content", []):
                        if isinstance(c, str):
                            parts.append(c)
                        elif isinstance(c, dict) and "text" in c:
                            parts.append(c["text"])
                    htxt = " ".join(parts).strip()
                    if htxt:
                        story.append(Paragraph(esc(htxt), st_heading))
                        first_para_in_section = True

                elif itype == "hebrew_subtitle":
                    flush_prose()
                    in_poetry = False
                    parts = []
                    for c in item.get("content", []):
                        if isinstance(c, str):
                            parts.append(c)
                        elif isinstance(c, dict) and "text" in c:
                            parts.append(c["text"])
                    stxt = " ".join(parts).strip()
                    if stxt:
                        story.append(Paragraph(esc(stxt), st_subtitle))
                        first_para_in_section = True

                elif itype == "line_break":
                    flush_prose()
                    if in_poetry:
                        story.append(Spacer(1, 6))

                elif itype == "verse":
                    vnum = item.get("number")
                    vcontent = item.get("content", [])
                    has_poem = any(
                        isinstance(c, dict) and ("poem" in c or c.get("lineBreak"))
                        for c in vcontent
                    )

                    if has_poem:
                        flush_prose()
                        in_poetry = True
                        vnum_emitted = False
                        cur_level = 1
                        cur_parts: list[str] = []

                        def flush_poem_line():
                            nonlocal cur_parts, vnum_emitted
                            txt = " ".join(p.strip() for p in cur_parts if p.strip()).strip()
                            if txt:
                                prefix = ""
                                if not vnum_emitted and vnum is not None:
                                    prefix = verse_num_markup(vnum)
                                    vnum_emitted = True
                                lvl = min(3, max(1, cur_level))
                                story.append(Paragraph(prefix + txt, st_poem[lvl]))
                            cur_parts = []

                        for c in vcontent:
                            if isinstance(c, str):
                                if c.strip():
                                    cur_parts.append(esc(c))
                            elif isinstance(c, dict):
                                if c.get("lineBreak"):
                                    flush_poem_line()
                                elif "text" in c:
                                    if "poem" in c:
                                        flush_poem_line()
                                        cur_level = int(c["poem"])
                                    cur_parts.append(esc(c["text"]))
                        flush_poem_line()
                        first_para_in_section = True
                    else:
                        if in_poetry:
                            story.append(Spacer(1, 4))
                            in_poetry = False
                        vparts = []
                        for c in vcontent:
                            if isinstance(c, str):
                                vparts.append(esc(c))
                            elif isinstance(c, dict) and "text" in c:
                                vparts.append(esc(c["text"]))
                        vtxt = " ".join(p.strip() for p in vparts if p.strip()).strip()
                        if vtxt:
                            prefix = verse_num_markup(vnum) if vnum is not None else ""
                            prose_buf.append(prefix + vtxt)

            flush_prose()

    print(f"  [BSB] building PDF with {len(story)} flowables...", flush=True)
    doc = BookDocTemplate(
        str(out_path),
        title="The Holy Bible (BSB)",
        author="Berean Standard Bible",
    )
    doc.build(story)
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"  [BSB] DONE: {out_path.name} — {doc.page} pages, {size_mb:.2f} MB ({time.time() - t0:.1f}s)", flush=True)
    return doc.page, out_path.stat().st_size


# ---------------------------------------------------------------------------
# 2. C. H. Spurgeon — Morning and Evening (366 days, Morning & Evening)
# ---------------------------------------------------------------------------

MONTHS = [
    ("january", "January"),
    ("february", "February"),
    ("march", "March"),
    ("april", "April"),
    ("may", "May"),
    ("june", "June"),
    ("july", "July"),
    ("august", "August"),
    ("september", "September"),
    ("october", "October"),
    ("november", "November"),
    ("december", "December"),
]


def md_inline_to_rml(text: str) -> str:
    """Convert light Markdown (*italic*, **bold**, HTML entities) to ReportLab XML."""
    text = html.unescape(text)
    text = esc(text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", text)
    text = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"<i>\1</i>", text)
    # Keep punctuation with its word (#18): no space before closing punctuation,
    # none after an opening quote, and a dash stays with its neighbours.
    return punct.bind_latin(text, glue_after_dash=True)


def parse_spurgeon_day(md_path: Path) -> tuple[str, list[tuple[str, str, list[str]]]]:
    """Return (day_title, [(section_name, quote, paragraphs), ...])."""
    raw = md_path.read_text("utf-8")
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            raw = parts[2]

    day_title = ""
    sections: list[tuple[str, str, list[str]]] = []
    cur_sec = None
    cur_quote: list[str] = []
    cur_paras: list[str] = []
    para_lines: list[str] = []

    def flush_para():
        nonlocal para_lines
        if para_lines:
            cur_paras.append(" ".join(para_lines).strip())
            para_lines = []

    def flush_sec():
        nonlocal cur_sec, cur_quote, cur_paras
        flush_para()
        if cur_sec is not None:
            sections.append((cur_sec, " ".join(cur_quote).strip(), cur_paras))
        cur_sec = None
        cur_quote = []
        cur_paras = []

    for line in raw.splitlines():
        s = line.strip()
        if s.startswith("# ") and not day_title:
            day_title = s[2:].strip()
        elif s.startswith("## "):
            flush_sec()
            cur_sec = s[3:].strip()
        elif s.startswith("> "):
            flush_para()
            cur_quote.append(s[2:].strip())
        elif not s:
            flush_para()
        else:
            para_lines.append(s)
    flush_sec()
    return day_title, sections


def build_spurgeon_pdf(out_path: Path):
    t0 = time.time()
    if not SPURGEON_DIR.exists():
        raise RuntimeError(f"Missing {SPURGEON_DIR}; clone lyteword/chspurgeon-mae first.")

    st_cover_title = ParagraphStyle(
        "CoverTitle", fontName="Times-Bold", fontSize=28, leading=34,
        alignment=TA_CENTER, textColor=INK_COLOR, spaceAfter=10,
    )
    st_cover_sub = ParagraphStyle(
        "CoverSub", fontName="Times-Italic", fontSize=16, leading=21,
        alignment=TA_CENTER, textColor=ACCENT_COLOR, spaceAfter=16,
    )
    st_cover_kicker = ParagraphStyle(
        "CoverKicker", fontName="Times-Roman", fontSize=11.5, leading=16,
        alignment=TA_CENTER, textColor=MUTED_COLOR, spaceAfter=10,
    )
    st_cover_attr = ParagraphStyle(
        "CoverAttr", fontName="Times-Roman", fontSize=10.5, leading=15,
        alignment=TA_CENTER, textColor=MUTED_COLOR,
    )
    st_month = ParagraphStyle(
        "MonthTitle", fontName="Times-Bold", fontSize=23, leading=28,
        alignment=TA_CENTER, textColor=INK_COLOR, spaceBefore=14, spaceAfter=10,
    )
    st_reading = ParagraphStyle(
        "ReadingHeading", fontName="Times-Bold", fontSize=14.5, leading=19,
        alignment=TA_LEFT, textColor=ACCENT_COLOR, spaceBefore=14, spaceAfter=5,
        keepWithNext=True,
    )
    st_quote = ParagraphStyle(
        "ScriptureQuote", fontName="Times-Italic", fontSize=13, leading=17.5,
        alignment=TA_LEFT, textColor=MUTED_COLOR,
        leftIndent=14, rightIndent=10, spaceBefore=2, spaceAfter=7,
        keepWithNext=True,
    )
    st_body = ParagraphStyle(
        "DevBody", fontName="Times-Roman", fontSize=13.5, leading=18.5,
        alignment=TA_JUSTIFY, textColor=INK_COLOR, firstLineIndent=14,
        spaceBefore=0, spaceAfter=5,
    )
    st_body_first = ParagraphStyle("DevBodyFirst", parent=st_body, firstLineIndent=0)

    story = []

    # Cover Page
    story.append(Spacer(1, 130))
    story.append(Paragraph("MORNING AND EVENING", st_cover_title))
    story.append(Paragraph("Daily Readings", st_cover_sub))
    story.append(ThinRule(PAGE_W - MARGIN_L - MARGIN_R))
    story.append(Spacer(1, 16))
    story.append(Paragraph("Charles Haddon Spurgeon (1834–1892)", st_cover_kicker))
    story.append(Spacer(1, 155))
    story.append(Paragraph(
        "Combining <i>Morning by Morning</i> (1865) and <i>Evening by Evening</i> (1868).<br/>"
        "Original text: Public Domain · Digital Markdown edition: CC0 1.0 Universal.<br/>"
        "Typeset for Folio Reader.",
        st_cover_attr,
    ))
    story.append(NextPageTemplate("body"))
    story.append(PageBreak())

    total_readings = 0
    for m_dir, m_label in MONTHS:
        mdir = SPURGEON_DIR / m_dir
        day_files = sorted(
            [p for p in mdir.glob(f"{m_dir}-*.md")],
            key=lambda p: int(p.stem.split("-")[-1]),
        )
        if not day_files:
            raise RuntimeError(f"No day files found in {mdir}")

        if total_readings > 0:
            story.append(PageBreak())
        story.append(Marker(header=f"{m_label} · Morning and Evening", bookmark=(f"month-{m_dir}", m_label, 0)))
        story.append(Paragraph(m_label.upper(), st_month))
        story.append(ThinRule(PAGE_W - MARGIN_L - MARGIN_R))
        story.append(Spacer(1, 8))

        for df in day_files:
            day_title, sections = parse_spurgeon_day(df)
            for sec_name, quote, paras in sections:
                total_readings += 1
                heading = f"{day_title} — {sec_name}"
                story.append(Marker(header=heading))
                story.append(Paragraph(esc(heading), st_reading))
                if quote:
                    story.append(Paragraph(md_inline_to_rml(quote), st_quote))
                for idx, p in enumerate(paras):
                    st = st_body_first if idx == 0 else st_body
                    story.append(Paragraph(md_inline_to_rml(p), st))
                story.append(Spacer(1, 6))

    print(f"  [Spurgeon] building PDF ({total_readings} readings, {len(story)} flowables)...", flush=True)
    doc = BookDocTemplate(
        str(out_path),
        title="Morning and Evening",
        author="Charles H. Spurgeon",
    )
    doc.build(story)
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"  [Spurgeon] DONE: {out_path.name} — {doc.page} pages, {size_mb:.2f} MB ({time.time() - t0:.1f}s)", flush=True)
    return doc.page, out_path.stat().st_size, total_readings


def main():
    STARTER_DIR.mkdir(parents=True, exist_ok=True)
    bsb_pages, bsb_bytes = build_bsb_pdf(STARTER_DIR / "holy-bible-bsb.pdf")
    sp_pages, sp_bytes, sp_readings = build_spurgeon_pdf(STARTER_DIR / "morning-and-evening.pdf")
    print("\nSUMMARY:")
    print(f"  holy-bible-bsb.pdf:       {bsb_pages} pages, {bsb_bytes:,} bytes ({bsb_bytes / 1048576:.2f} MB)")
    print(f"  morning-and-evening.pdf:  {sp_pages} pages, {sp_bytes:,} bytes ({sp_bytes / 1048576:.2f} MB), {sp_readings} readings")


if __name__ == "__main__":
    main()
