#!/usr/bin/env python3
"""
English Bible PDF layout for the Folio library pipeline (scripts/library/build.py).

This is the BSB layout from scripts/build-starter-pdfs.py (5.5 x 8.5 in, 13.5 pt Times,
paragraphs, line-by-line poetry, testament/book bookmarks plus Psalm landmarks),
generalized so another HelloAO translation can use the same layout. With the BSB
spec below the output is byte-for-byte the same as the original script, apart from
the PDF creation date and document id (checked by build.py check-bsb).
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import punctuation as punct  # noqa: E402

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Flowable,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STARTER_DIR = REPO_ROOT / "starter"

# Layout specs. BSB_SPEC reproduces scripts/build-starter-pdfs.py exactly.
BSB_SPEC = {
    "tag": "BSB",
    "translation": "BSB",
    "cache": "../bsb-cache",
    "max_order": None,
    "cover_sub": "Berean Standard Bible (BSB)",
    "cover_attr": (
        "Berean Standard Bible (BSB) · Public Domain (CC0 1.0 Universal).<br/>"
        "Text courtesy of Berean Bible (berean.bible) via Free Use Bible API (bible.helloao.org).<br/>"
        "Typeset for Folio Reader."
    ),
    "pdf_title": "The Holy Bible (BSB)",
    "pdf_author": "Berean Standard Bible",
}
# Page labels. English defaults reproduce the BSB/WEB output exactly; a spec may
# override any of them (e.g. Spanish: "LA SANTA BIBLIA", "Capítulo", "Salmo").
DEFAULT_LABELS = {
    "cover_title": "THE HOLY BIBLE",
    "cover_kicker": "Old and New Testaments · Complete 66 Books",
    "ot": "Old Testament",
    "nt": "New Testament",
    "chapter": "Chapter",
    "psalm": "Psalm",
}

CACHE_ROOT = Path("/tmp/folio-library-cache")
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


def download_all(translation: str, cache_dir: Path, max_order: int | None = None) -> tuple[list[dict], dict[tuple[str, int], dict]]:
    """Download books.json and every chapter of a HelloAO translation (cached on disk).

    max_order keeps only books whose order is at most that value, e.g. 66 to leave
    out the deuterocanonical books that HelloAO's World English Bible also lists.
    """
    t0 = time.time()
    books_data = fetch_json(
        f"https://bible.helloao.org/api/{translation}/books.json",
        cache_dir / "books.json",
    )
    books = books_data["books"]
    if max_order is not None:
        books = [b for b in books if b["order"] <= max_order]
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
                f"https://bible.helloao.org/api/{translation}/{bid}/{ch}.json",
                cache_dir / bid / f"{ch}.json",
            ): (bid, ch)
            for bid, ch in tasks
        }
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            key = futs[fut]
            chapters[key] = fut.result()
            done += 1
            if done % 250 == 0 or done == len(tasks):
                print(f"  [{translation}] fetched/cached {done}/{len(tasks)} chapters ({time.time() - t0:.1f}s)", flush=True)
    return books, chapters


def build_bible_pdf(out_path: Path, spec: dict | None = None):
    spec = dict(BSB_SPEC if spec is None else spec)
    tag = spec["tag"]
    books, chapters = download_all(spec["translation"], CACHE_ROOT / spec["cache"], spec.get("max_order"))
    t0 = time.time()
    labels = {**DEFAULT_LABELS, **spec.get("labels", {})}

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

    if spec.get("chapter_heading_keep_lines"):
        # Sources with one paragraph per chapter (e.g. Reina-Valera 1909) make each
        # chapter a single tall paragraph. keepWithNext would then move the heading
        # to the next page whenever that whole paragraph does not fit, leaving the
        # book title alone and every chapter at the top of a page. Instead, keep the
        # heading with the first few lines using a conditional page break.
        st_chapter.keepWithNext = 0

    def verse_num_markup(num: int) -> str:
        return f'<super><font size="8.5" name="Times-Bold" color="#6b5d4d">{num}</font></super>&nbsp;'

    story = []

    # --- Cover / Title Page ---
    story.append(Spacer(1, 130))
    story.append(Paragraph(esc(labels["cover_title"]), st_cover_title))
    story.append(Paragraph(spec["cover_sub"], st_cover_sub))
    story.append(ThinRule(PAGE_W - MARGIN_L - MARGIN_R))
    story.append(Spacer(1, 14))
    story.append(Paragraph(esc(labels["cover_kicker"]), st_cover_kicker))
    story.append(Spacer(1, 160))
    story.append(Paragraph(spec["cover_attr"], st_cover_attr))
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
            story.append(Marker(header=labels["ot"], bookmark=("testament-ot", labels["ot"], 0)))
            story.append(Paragraph(esc(labels["ot"].upper()), st_testament))
            story.append(ThinRule(PAGE_W - MARGIN_L - MARGIN_R))
            story.append(PageBreak())
        elif not nt_done and is_nt:
            nt_done = True
            story.append(PageBreak())
            story.append(Marker(header=labels["nt"], bookmark=("testament-nt", labels["nt"], 0)))
            story.append(Paragraph(esc(labels["nt"].upper()), st_testament))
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

            ch_label = f'{labels["psalm"]} {ch_num}' if bid == "PSA" else (f'{labels["chapter"]} {ch_num}' if num_ch > 1 else "")
            bm = (f"psa-{ch_num}", f'{labels["psalm"]} {ch_num}', 2) if (bid == "PSA" and ch_num in PSALM_LANDMARKS) else None
            story.append(Marker(header=f"{bname} {ch_num}", bookmark=bm))
            if ch_label:
                if spec.get("chapter_heading_keep_lines"):
                    story.append(CondPageBreak(st_chapter.leading + 4 + 3 * st_prose.leading))
                story.append(Paragraph(esc(ch_label), st_chapter))

            prose_buf: list[str] = []
            first_para_in_section = True
            in_poetry = False

            def flush_prose():
                nonlocal prose_buf, first_para_in_section
                if prose_buf:
                    joined = punct.join_pieces(prose_buf)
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
                    htxt = punct.bind_latin(" ".join(parts).strip())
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
                    stxt = punct.bind_latin(" ".join(parts).strip())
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
                        lines = punct.LineJoiner()

                        def flush_poem_line():
                            nonlocal cur_parts, vnum_emitted
                            txt = punct.join_pieces(cur_parts)
                            if txt:
                                prefix = ""
                                if not vnum_emitted and vnum is not None:
                                    prefix = verse_num_markup(vnum)
                                    vnum_emitted = True
                                lvl = min(3, max(1, cur_level))
                                lines.add(lvl, prefix + txt)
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
                        for lvl, txt in lines.finish():
                            story.append(Paragraph(txt, st_poem[lvl]))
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
                        vtxt = punct.join_pieces(vparts)
                        if vtxt:
                            prefix = verse_num_markup(vnum) if vnum is not None else ""
                            prose_buf.append(prefix + vtxt)

            flush_prose()

    print(f"  [{tag}] building PDF with {len(story)} flowables...", flush=True)
    doc = BookDocTemplate(
        str(out_path),
        title=spec["pdf_title"],
        author=spec["pdf_author"],
    )
    doc.build(story)
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"  [{tag}] DONE: {out_path.name} — {doc.page} pages, {size_mb:.2f} MB ({time.time() - t0:.1f}s)", flush=True)
    return doc.page, out_path.stat().st_size




def fix_outline_pages(pdf_path: Path) -> int:
    """Point each outline entry at the page where its title is printed.

    ReportLab records a zero-height Marker bookmark on the current page, but a
    heading that does not fit at the bottom of that page moves to the next one,
    so some bookmarks (Psalm landmarks) can land one page early. Entries whose
    title is not on the target page but is on the next page are moved there.
    Returns the number of entries corrected. Needs PyMuPDF.
    """
    import pymupdf

    doc = pymupdf.open(str(pdf_path))
    toc = doc.get_toc()
    fixed = 0
    new_toc = []
    for lvl, title, pg in toc:
        def has(i: int) -> bool:
            if i < 1 or i > doc.page_count:
                return False
            text = doc[i - 1].get_text()
            return title in text or title.upper() in text

        if not has(pg) and has(pg + 1):
            pg = pg + 1
            fixed += 1
        new_toc.append([lvl, title, pg])
    if fixed:
        doc.set_toc(new_toc)
        tmp = pdf_path.with_suffix(".fixed.pdf")
        doc.save(str(tmp), garbage=1, deflate=True)
        doc.close()
        tmp.replace(pdf_path)
    else:
        doc.close()
    return fixed
