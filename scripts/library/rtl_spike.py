#!/usr/bin/env python3
"""
Font and right-to-left spike for the Folio library (qiqstart/folio-reader#3).

Builds sample PDFs (Genesis 1, Psalm 23, John 1) for the Arabic Smith-Van Dyck Bible and
for Hebrew (Westminster Leningrad Codex, pointed with cantillation; Modern Hebrew Bible,
unpointed, for John 1). Samples only: they go to samples/font-rtl-spike/ and are never
seeded to readers.

Engines (--engine):
  chromium   HTML -> PDF with headless Chrome/Chromium (HarfBuzz + ICU bidi). Default.
  weasyprint HTML -> PDF with WeasyPrint (Pango/HarfBuzz).
  reportlab  ReportLab paragraphs with shaping=1 (uharfbuzz) and right alignment.

Usage:
  python3 scripts/library/rtl_spike.py --engine chromium --out samples/font-rtl-spike
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
FONT_DIR = HERE / "fonts"
CACHE = Path("/tmp/folio-library-cache")

CHAPTERS = [("GEN", 1), ("PSA", 23), ("JHN", 1)]

BOOKS = {
    "arabic": {
        "file": "arabic-van-dyck-sample.pdf",
        "translation": "arb_vdv",
        "lang": "ar",
        "title": "الكتاب المقدس — فان دايك",
        "subtitle": "Smith–Van Dyck Arabic Bible · Public Domain · font and RTL spike sample",
        "chapters": [("GEN", 1, "التكوين ١"), ("PSA", 23, "مزمور ٢٣"), ("JHN", 1, "يوحنا ١")],
        "font": "Naskh",
    },
    "hebrew": {
        "file": "hebrew-sample.pdf",
        "lang": "he",
        "title": "תנ״ך עברי — דוגמה",
        "subtitle": "Westminster Leningrad Codex (Genesis 1, Psalm 23) and Modern Hebrew Bible (John 1) · Public Domain · font and RTL spike sample",
        "chapters": [("GEN", 1, "בראשית א", "hbo_wlc"), ("PSA", 23, "תהלים כג", "hbo_wlc"), ("JHN", 1, "יוחנן א", "heb_mod")],
        "font": "Heb",
    },
}


def fetch(translation: str, book: str, ch: int) -> dict:
    p = CACHE / translation / book / f"{ch}.json"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"https://bible.helloao.org/api/{translation}/{book}/{ch}.json", headers={"User-Agent": "folio-reader-builder/1.0"})
        p.write_bytes(urllib.request.urlopen(req, timeout=30).read())
    return json.loads(p.read_text("utf-8"))


def chapter_blocks(data: dict) -> list[dict]:
    """Normalized blocks: heading, subtitle, para (list of (verse, text)), poem (verse, text)."""
    blocks: list[dict] = []
    para: list[tuple[int | None, str]] = []

    def flush():
        nonlocal para
        if para:
            blocks.append({"type": "para", "verses": para})
            para = []

    for it in data["chapter"]["content"]:
        t = it.get("type")
        if t in ("heading", "hebrew_subtitle"):
            flush()
            txt = " ".join(c if isinstance(c, str) else c.get("text", "") for c in it.get("content", [])).strip()
            if txt:
                blocks.append({"type": t, "text": txt})
        elif t == "line_break":
            flush()
        elif t == "verse":
            txt = " ".join(c if isinstance(c, str) else c.get("text", "") for c in it.get("content", []) if isinstance(c, str) or "text" in c)
            para.append((it.get("number"), " ".join(txt.split())))
    flush()
    return blocks


def book_chapters(key: str):
    spec = BOOKS[key]
    for ch in spec["chapters"]:
        book, num, label = ch[0], ch[1], ch[2]
        translation = ch[3] if len(ch) > 3 else spec["translation"]
        yield book, num, label, chapter_blocks(fetch(translation, book, num))


def digits_ar(n: int) -> str:
    return str(n)  # Western digits, as in the HelloAO text's own references


CSS = """
@font-face { font-family: Naskh; src: url("FONTS/NotoNaskhArabic-Regular.ttf"); }
@font-face { font-family: Naskh; font-weight: bold; src: url("FONTS/NotoNaskhArabic-Bold.ttf"); }
@font-face { font-family: Heb; src: url("FONTS/NotoSerifHebrew-Regular.ttf"); }
@font-face { font-family: Heb; font-weight: bold; src: url("FONTS/NotoSerifHebrew-Bold.ttf"); }
@font-face { font-family: Latin; src: url("FONTS/NotoSerif-Regular.ttf"); }
@page { size: 5.5in 8.5in; margin: 50pt 44pt 46pt 44pt; }
body { margin: 0; color: #1e1a16; }
.cover { text-align: center; padding-top: 150pt; }
.cover h1 { font-size: 26pt; margin: 0 0 10pt; }
.cover p { font-family: Latin; font-size: 10pt; color: #5e5347; direction: ltr; }
h2.chapter { font-size: 17pt; color: #6b2d22; margin: 14pt 0 6pt; break-after: avoid; border-bottom: 0.6pt solid #b9aa96; padding-bottom: 4pt; }
h3 { font-size: 13pt; margin: 9pt 0 3pt; break-after: avoid; }
p.subtitle { font-size: 12pt; color: #5e5347; margin: 2pt 0 5pt; break-after: avoid; }
p { margin: 0 0 4pt; text-align: justify; orphans: 2; widows: 2; }
p.poem { text-align: start; margin: 0 0 1.5pt; padding-inline-start: 22pt; text-indent: -10pt; }
.vn { font-size: 8.5pt; color: #6b5d4d; font-weight: bold; vertical-align: super; line-height: 0; margin-inline-end: 2pt; }
section.ar { font-family: Naskh; font-size: 15pt; line-height: 2.05; }
section.he { font-family: Heb; font-size: 14.5pt; line-height: 1.75; }
.chapter-start { break-before: page; }
"""


def html_for(key: str) -> str:
    spec = BOOKS[key]
    lang = spec["lang"]
    parts = [f'<div class="cover"><h1>{escape(spec["title"])}</h1><p>{escape(spec["subtitle"])}</p></div>']
    for i, (book, num, label, blocks) in enumerate(book_chapters(key)):
        parts.append(f'<h2 class="chapter chapter-start">{escape(label)}</h2>')
        poetry = book == "PSA"
        for b in blocks:
            if b["type"] == "heading":
                parts.append(f'<h3>{escape(b["text"])}</h3>')
            elif b["type"] == "hebrew_subtitle":
                parts.append(f'<p class="subtitle">{escape(b["text"])}</p>')
            elif poetry:
                for vn, txt in b["verses"]:
                    parts.append(f'<p class="poem"><span class="vn">{vn}</span> {escape(txt)}</p>')
            else:
                inner = " ".join(f'<span class="vn">{vn}</span> {escape(txt)}' for vn, txt in b["verses"])
                parts.append(f"<p>{inner}</p>")
    css = CSS.replace("FONTS", FONT_DIR.as_uri())
    return (f'<!doctype html><html lang="{lang}" dir="rtl"><head><meta charset="utf-8">'
            f'<title>{escape(spec["title"])}</title><style>{css}</style></head>'
            f'<body><section class="{lang}" dir="rtl">' + "\n".join(parts) + "</section></body></html>")


def find_chrome() -> str:
    for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        p = shutil.which(c)
        if p:
            return p
    raise SystemExit("no Chrome/Chromium found")


def logical_outline(pdf: Path, key: str) -> int:
    """Chrome writes outline titles of right-to-left headings in visual order, which moves a
    trailing chapter number to the front of the title. Put back the logical titles we wrote."""
    import pymupdf
    want = {}
    for ch in BOOKS[key]["chapters"]:
        label = ch[2]
        parts = label.split(" ")
        if len(parts) == 2:
            want[parts[1] + parts[0]] = label
            want[parts[1] + " " + parts[0]] = label
    doc = pymupdf.open(str(pdf))
    toc = doc.get_toc()
    fixed = 0
    for row in toc:
        t = row[1].strip()
        if t in want:
            row[1] = want[t]
            fixed += 1
    if fixed:
        doc.set_toc(toc)
        doc.saveIncr()
    doc.close()
    return fixed


def set_r2l(pdf: Path):
    """Set the PDF viewer preference /Direction /R2L so readers page right-to-left (Folio reads it in js/turned.js)."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DictionaryObject, NameObject
    r = PdfReader(str(pdf))
    w = PdfWriter()
    w.append(r)
    vp = w._root_object.get("/ViewerPreferences")
    vp = DictionaryObject() if vp is None else vp.get_object()
    vp[NameObject("/Direction")] = NameObject("/R2L")
    w._root_object[NameObject("/ViewerPreferences")] = vp
    tmp = pdf.with_suffix(".tmp.pdf")
    with tmp.open("wb") as f:
        w.write(f)
    tmp.replace(pdf)


def build_chromium(key: str, out: Path, work: Path):
    html = work / f"{key}.html"
    html.write_text(html_for(key), "utf-8")
    subprocess.run([find_chrome(), "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                    "--generate-pdf-document-outline", f"--print-to-pdf={out}", html.as_uri()],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    set_r2l(out)
    logical_outline(out, key)


def build_weasyprint(key: str, out: Path, work: Path):
    import weasyprint
    html = work / f"{key}.html"
    html.write_text(html_for(key), "utf-8")
    weasyprint.HTML(str(html)).write_pdf(str(out))
    set_r2l(out)


def build_reportlab(key: str, out: Path, work: Path):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, PageBreak
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_RIGHT, TA_JUSTIFY
    from reportlab.lib.colors import HexColor

    spec = BOOKS[key]
    lang = spec["lang"]
    if lang == "ar":
        pdfmetrics.registerFont(TTFont("Naskh", str(FONT_DIR / "NotoNaskhArabic-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("Naskh-Bold", str(FONT_DIR / "NotoNaskhArabic-Bold.ttf")))
        face, bold, size, leading = "Naskh", "Naskh-Bold", 15, 30
    else:
        pdfmetrics.registerFont(TTFont("Heb", str(FONT_DIR / "NotoSerifHebrew-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("Heb-Bold", str(FONT_DIR / "NotoSerifHebrew-Bold.ttf")))
        face, bold, size, leading = "Heb", "Heb-Bold", 14.5, 25
    body = ParagraphStyle("b", fontName=face, fontSize=size, leading=leading, alignment=TA_JUSTIFY, shaping=1, wordWrap="RTL")
    poem = ParagraphStyle("p", parent=body, alignment=TA_RIGHT, rightIndent=22, firstLineIndent=-10, spaceAfter=1.5)
    head = ParagraphStyle("h", fontName=bold, fontSize=17, leading=26, alignment=TA_RIGHT, shaping=1, textColor=HexColor("#6b2d22"))
    sub = ParagraphStyle("s", parent=body, alignment=TA_RIGHT, textColor=HexColor("#5e5347"))

    def vn(n):
        return f'<font size="9" name="{bold}" color="#6b5d4d">({n})</font> '

    story = [Paragraph(escape(spec["title"]), head), PageBreak()]
    for book, num, label, blocks in book_chapters(key):
        story.append(Paragraph(escape(label), head))
        for b in blocks:
            if b["type"] == "heading":
                story.append(Paragraph(escape(b["text"]), sub))
            elif b["type"] == "hebrew_subtitle":
                story.append(Paragraph(escape(b["text"]), sub))
            elif book == "PSA":
                for n, txt in b["verses"]:
                    story.append(Paragraph(vn(n) + escape(txt), poem))
            else:
                story.append(Paragraph(" ".join(vn(n) + escape(txt) for n, txt in b["verses"]), body))
        story.append(PageBreak())
    doc = BaseDocTemplate(str(out), pagesize=(396, 612), leftMargin=44, rightMargin=44, topMargin=50, bottomMargin=46)
    doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(44, 46, 396 - 88, 612 - 96, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)])])
    doc.build(story)
    set_r2l(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["chromium", "weasyprint", "reportlab"], default="chromium")
    ap.add_argument("--out", default=str(REPO_ROOT / "samples" / "font-rtl-spike"))
    ap.add_argument("--book", choices=["arabic", "hebrew", "both"], default="both")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    work = Path("/tmp/folio-rtl-spike")
    work.mkdir(exist_ok=True)
    for key in (["arabic", "hebrew"] if args.book == "both" else [args.book]):
        name = BOOKS[key]["file"]
        if args.engine != "chromium":
            name = name.replace(".pdf", f"-{args.engine}.pdf")
        out = out_dir / name
        t0 = time.time()
        {"chromium": build_chromium, "weasyprint": build_weasyprint, "reportlab": build_reportlab}[args.engine](key, out, work)
        print(f"{args.engine}: {out} ({out.stat().st_size:,} bytes, {time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
