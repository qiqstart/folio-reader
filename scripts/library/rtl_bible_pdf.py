#!/usr/bin/env python3
"""
Right-to-left Bible PDF builder for the Folio library pipeline (qiqstart/folio-reader#6).

Uses headless Chrome/Chromium HTML -> PDF (HarfBuzz + ICU bidi) with embedded OFL fonts
(Noto Naskh Arabic for Arabic, Noto Serif Hebrew for Hebrew, Noto Serif for English cover lines).

Fixes Chrome's two RTL PDF quirks:
  1. Logical-order bookmarks: only Testament (h1), Book (h2) and Psalm landmark (h3) headings
     emit outline entries (keeping the outline well under Folio's 400-entry limit), and their
     titles are replaced in order with the exact logical-order Unicode strings via PyMuPDF.
  2. Page direction: sets /ViewerPreferences << /Direction /R2L >> on the PDF catalog so Folio's
     js/turned.js detects RTL immediately and turns pages right-to-left.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import shutil
import sys
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import punctuation as punct  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
FONT_DIR = HERE / "fonts"
CACHE_ROOT = Path("/tmp/folio-library-cache")

PSALM_LANDMARKS = (1, 23, 51, 91, 100, 119, 121, 139, 150)

# Study Engine poetry ranges (src/study/poetry.ts) for bundled canons
POETRY_BOOKS = {"Ps", "Prov", "Song", "Lam", "PSA", "PRO", "SNG", "LAM"}
POETRY_RANGES: dict[str, list[tuple[tuple[int, int], tuple[int, int]]]] = {
    "Job": [((3, 1), (42, 6))],
    "Exod": [((15, 1), (15, 21))],
    "Deut": [((32, 1), (32, 52)), ((33, 1), (33, 29))],
    "Judg": [((5, 1), (5, 31))],
    "1Sam": [((2, 1), (2, 10))],
    "2Sam": [((1, 19), (1, 27)), ((22, 1), (22, 51)), ((23, 1), (23, 7))],
    "1Chr": [((16, 8), (16, 36))],
    "Jonah": [((2, 2), (2, 9))],
    "Hab": [((3, 1), (3, 19))],
}

# Canonical 66-book order matching Study Engine public/canon/<ID>/<Book>.json filenames
OT_BOOKS = [
    ("Gen", "בראשית", "Genesis"),
    ("Exod", "שמות", "Exodus"),
    ("Lev", "ויקרא", "Leviticus"),
    ("Num", "במדבר", "Numbers"),
    ("Deut", "דברים", "Deuteronomy"),
    ("Josh", "יהושע", "Joshua"),
    ("Judg", "שופטים", "Judges"),
    ("Ruth", "רות", "Ruth"),
    ("1Sam", "שמואל א", "1 Samuel"),
    ("2Sam", "שמואל ב", "2 Samuel"),
    ("1Kgs", "מלכים א", "1 Kings"),
    ("2Kgs", "מלכים ב", "2 Kings"),
    ("1Chr", "דברי הימים א", "1 Chronicles"),
    ("2Chr", "דברי הימים ב", "2 Chronicles"),
    ("Ezra", "עזרא", "Ezra"),
    ("Neh", "נחמיה", "Nehemiah"),
    ("Esth", "אסתר", "Esther"),
    ("Job", "איוב", "Job"),
    ("Ps", "תהלים", "Psalms"),
    ("Prov", "משלי", "Proverbs"),
    ("Eccl", "קהלת", "Ecclesiastes"),
    ("Song", "שיר השירים", "Song of Songs"),
    ("Isa", "ישעיהו", "Isaiah"),
    ("Jer", "ירמיהו", "Jeremiah"),
    ("Lam", "איכה", "Lamentations"),
    ("Ezek", "יחזקאל", "Ezekiel"),
    ("Dan", "דניאל", "Daniel"),
    ("Hos", "הושע", "Hosea"),
    ("Joel", "יואל", "Joel"),
    ("Amos", "עמוס", "Amos"),
    ("Obad", "עובדיה", "Obadiah"),
    ("Jonah", "יונה", "Jonah"),
    ("Mic", "מיכה", "Micah"),
    ("Nah", "נחום", "Nahum"),
    ("Hab", "חבקוק", "Habakkuk"),
    ("Zeph", "צפניה", "Zephaniah"),
    ("Hag", "חגי", "Haggai"),
    ("Zech", "זכריה", "Zechariah"),
    ("Mal", "מלאכי", "Malachi"),
]

NT_BOOKS = [
    ("Matt", "מתי", "Matthew"),
    ("Mark", "מרקוס", "Mark"),
    ("Luke", "לוקס", "Luke"),
    ("John", "יוחנן", "John"),
    ("Acts", "מעשי השליחים", "Acts"),
    ("Rom", "אל הרומים", "Romans"),
    ("1Cor", "הראשונה אל הקורינתים", "1 Corinthians"),
    ("2Cor", "השנייה אל הקורינתים", "2 Corinthians"),
    ("Gal", "אל הגלטים", "Galatians"),
    ("Eph", "אל האפסים", "Ephesians"),
    ("Phil", "אל הפיליפים", "Philippians"),
    ("Col", "אל הקולוסים", "Colossians"),
    ("1Thess", "הראשונה אל התסלוניקים", "1 Thessalonians"),
    ("2Thess", "השנייה אל התסלוניקים", "2 Thessalonians"),
    ("1Tim", "הראשונה אל טימותיוס", "1 Timothy"),
    ("2Tim", "השנייה אל טימותיוס", "2 Timothy"),
    ("Titus", "אל טיטוס", "Titus"),
    ("Phlm", "אל פילימון", "Philemon"),
    ("Heb", "אל העברים", "Hebrews"),
    ("Jas", "יעקב", "James"),
    ("1Pet", "הראשונה של פטרוס", "1 Peter"),
    ("2Pet", "השנייה של פטרוס", "2 Peter"),
    ("1John", "הראשונה של יוחנן", "1 John"),
    ("2John", "השנייה של יוחנן", "2 John"),
    ("3John", "השלישית של יוחנן", "3 John"),
    ("Jude", "יהודה", "Jude"),
    ("Rev", "התגלות", "Revelation"),
]


def is_poetry(book_code: str, ch: int, verse: int) -> bool:
    if book_code in POETRY_BOOKS:
        return ch > 0 and verse > 0
    ranges = POETRY_RANGES.get(book_code)
    if not ranges:
        return False
    here = ch * 1000 + verse
    return any(
        a[0] * 1000 + a[1] <= here <= b[0] * 1000 + b[1]
        for a, b in ranges
    )


def find_chrome() -> str:
    for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        p = shutil.which(c)
        if p:
            return p
    raise SystemExit("no Chrome/Chromium found in PATH")


def fetch_json(url: str, cache_path: Path) -> dict:
    if cache_path.exists():
        return json.loads(cache_path.read_text("utf-8"))
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "folio-reader-builder/1.0"})
    raw = urllib.request.urlopen(req, timeout=30).read()
    cache_path.write_bytes(raw)
    return json.loads(raw.decode("utf-8"))


def helloao_chapter_blocks(data: dict) -> list[dict]:
    """Normalize a HelloAO chapter JSON into heading, hebrew_subtitle, and para blocks."""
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
            txt = " ".join(
                c if isinstance(c, str) else c.get("text", "")
                for c in it.get("content", [])
            ).strip()
            if txt:
                blocks.append({"type": t, "text": txt})
        elif t == "line_break":
            flush()
        elif t == "verse":
            parts = []
            for c in it.get("content", []):
                if isinstance(c, str):
                    parts.append(c)
                elif isinstance(c, dict) and "text" in c:
                    parts.append(c["text"])
            txt = " ".join(" ".join(parts).split())
            if txt:
                para.append((it.get("number"), txt))
    flush()
    return blocks


def load_helloao_bible(translation: str, max_order: int | None = 66) -> list[dict]:
    """Fetch all books and chapters of a HelloAO Bible in parallel, returning normalized books."""
    base = CACHE_ROOT / translation
    books_meta = fetch_json(
        f"https://bible.helloao.org/api/{translation}/books.json",
        base / "books.json",
    )["books"]
    if max_order is not None:
        books_meta = [b for b in books_meta if (b.get("order") or 0) <= max_order]
    books_meta.sort(key=lambda b: b.get("order") or 0)

    tasks: list[tuple[str, int]] = []
    for b in books_meta:
        for ch in range(1, b["numberOfChapters"] + 1):
            tasks.append((b["id"], ch))

    def get_ch(item: tuple[str, int]) -> tuple[str, int, dict]:
        bid, ch = item
        url = f"https://bible.helloao.org/api/{translation}/{bid}/{ch}.json"
        return bid, ch, fetch_json(url, base / bid / f"{ch}.json")

    ch_map: dict[tuple[str, int], dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for bid, ch, data in pool.map(get_ch, tasks):
            ch_map[(bid, ch)] = data

    out_books = []
    for b in books_meta:
        order = b.get("order") or 0
        testament = "OT" if order <= 39 else "NT"
        chapters = []
        for ch in range(1, b["numberOfChapters"] + 1):
            blocks = helloao_chapter_blocks(ch_map[(b["id"], ch)])
            chapters.append({"num": ch, "blocks": blocks})
        out_books.append({
            "id": b["id"],
            "name": b.get("name") or b.get("commonName") or b["id"],
            "testament": testament,
            "is_psalms": b["id"] == "PSA",
            "chapters": chapters,
        })
    return out_books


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
    raise SystemExit(
        f"Study Engine bundled canon not found at {rel_path}; set STUDY_ENGINE_ROOT"
    )


def load_bundled_hebrew_bible(rel_path: str) -> list[dict]:
    canon_dir = find_study_engine_canon(rel_path)
    out_books = []
    for testament, book_list in (("OT", OT_BOOKS), ("NT", NT_BOOKS)):
        for code, he_name, _en_name in book_list:
            f = canon_dir / f"{code}.json"
            if not f.exists():
                continue
            data = json.loads(f.read_text("utf-8"))
            chapters = []
            for ch_idx, verses in enumerate(data["chapters"], start=1):
                blocks = []
                para: list[tuple[int, str]] = []
                for v_idx, raw_txt in enumerate(verses, start=1):
                    # Strip invisible CGJ (U+034F) that has no glyph in NotoSerifHebrew
                    txt = " ".join(raw_txt.replace("\u034f", "").split())
                    if not txt:
                        continue
                    para.append((v_idx, txt))
                if para:
                    blocks.append({"type": "para", "verses": para})
                chapters.append({"num": ch_idx, "blocks": blocks})
            out_books.append({
                "id": code,
                "name": he_name,
                "testament": testament,
                "is_psalms": code == "Ps",
                "chapters": chapters,
            })
    return out_books


CSS = """
@font-face { font-family: Naskh; src: url("FONTS/NotoNaskhArabic-Regular.ttf"); }
@font-face { font-family: Naskh; font-weight: bold; src: url("FONTS/NotoNaskhArabic-Bold.ttf"); }
@font-face { font-family: Heb; src: url("FONTS/NotoSerifHebrew-Regular.ttf"); }
@font-face { font-family: Heb; font-weight: bold; src: url("FONTS/NotoSerifHebrew-Bold.ttf"); }
@font-face { font-family: Latin; src: url("FONTS/NotoSerif-Regular.ttf"); }
@page {
  size: 5.5in 8.5in;
  margin: 48pt 42pt 48pt 42pt;
  @bottom-center {
    content: counter(page);
    font-family: Latin, serif;
    font-size: 9pt;
    color: #5e5347;
  }
}
@page :first {
  @bottom-center { content: none; }
}
body { margin: 0; color: #1e1a16; }
.cover {
  text-align: center;
  padding-top: 120pt;
  break-after: page;
}
.cover .title {
  font-size: 28pt;
  font-weight: bold;
  margin: 0 0 12pt;
  color: #1e1a16;
}
.cover .rule {
  width: 90pt;
  height: 0.8pt;
  background: #b9aa96;
  margin: 14pt auto 16pt;
}
.cover .sub {
  font-family: Latin, serif;
  font-size: 12pt;
  color: #5e5347;
  direction: ltr;
  margin: 0 0 120pt;
}
.cover .attr {
  font-family: Latin, serif;
  font-size: 9pt;
  line-height: 1.5;
  color: #5e5347;
  direction: ltr;
  max-width: 280pt;
  margin: 0 auto;
}
h1.testament {
  break-before: page;
  break-after: page;
  text-align: center;
  padding-top: 185pt;
  font-size: 24pt;
  color: #6b2d22;
  margin: 0;
}
.book-title {
  break-before: page;
  text-align: center;
  font-size: 20pt;
  color: #6b2d22;
  margin: 6pt 0 10pt;
  padding-bottom: 6pt;
  border-bottom: 0.8pt solid #b9aa96;
  break-after: avoid;
}
.ch-head, h3.ch-landmark {
  font-size: 14.5pt;
  font-weight: bold;
  color: #6b2d22;
  margin: 12pt 0 4pt;
  padding-bottom: 2pt;
  border-bottom: 0.5pt solid #d4c8b8;
  break-after: avoid;
}
.sec-head {
  font-size: 12pt;
  font-weight: bold;
  color: #3a3026;
  margin: 8pt 0 3pt;
  break-after: avoid;
}
p.subtitle {
  font-size: 11.5pt;
  color: #5e5347;
  margin: 2pt 0 4pt;
  break-after: avoid;
}
p {
  margin: 0 0 4pt;
  text-align: justify;
  orphans: 2;
  widows: 2;
}
p.poem {
  text-align: start;
  margin: 0 0 1.5pt;
  padding-inline-start: 20pt;
  text-indent: -10pt;
}
.nw { white-space: nowrap; }
.vn {
  font-size: 8.5pt;
  color: #6b5d4d;
  font-weight: bold;
  vertical-align: super;
  line-height: 0;
  margin-inline-end: 2pt;
}
section.ar { font-family: Naskh, serif; font-size: 14.5pt; line-height: 1.95; }
section.he { font-family: Heb, serif; font-size: 14.5pt; line-height: 1.75; }
"""


def bind(text: str) -> str:
    """Escape text and tie punctuation (and maqaf) to the word it belongs to."""
    return punct.bind_html(escape(text), punct.RTL_CLOSING, punct.RTL_OPENING, {"־", "—", "–"})


def build_html(books: list[dict], spec: dict) -> tuple[str, list[tuple[int, str]]]:
    lang = spec["lang"]
    section_cls = "ar" if lang == "ar" else "he"
    testament_names = spec.get("testament_names", {})
    has_both = len({b["testament"] for b in books}) > 1
    ch_prefix = spec.get("chapter_prefix", "")
    psalm_prefix = spec.get("psalm_prefix", ch_prefix)

    toc_expected: list[tuple[int, str]] = []
    parts = [
        '<div class="cover">'
        f'<div class="title">{escape(spec["cover_title"])}</div>'
        '<div class="rule"></div>'
        f'<div class="sub">{escape(spec["cover_sub"])}</div>'
        f'<div class="attr">{spec["cover_attr_html"]}</div>'
        '</div>'
    ]

    current_testament = None
    for b in books:
        if has_both and b["testament"] != current_testament:
            current_testament = b["testament"]
            t_label = testament_names.get(current_testament, current_testament)
            parts.append(f'<h1 class="testament">{escape(t_label)}</h1>')
            toc_expected.append((1, t_label))

        b_name = b["name"]
        b_level = 2 if has_both else 1
        b_tag = "h2" if has_both else "h1"
        parts.append(f'<{b_tag} class="book-title">{escape(b_name)}</{b_tag}>')
        toc_expected.append((b_level, b_name))

        for ch in b["chapters"]:
            num = ch["num"]
            is_landmark = b["is_psalms"] and num in PSALM_LANDMARKS
            if b["is_psalms"]:
                ch_label = f"{psalm_prefix} {num}".strip() if psalm_prefix else str(num)
            else:
                ch_label = f"{ch_prefix} {num}".strip() if ch_prefix else f"{b_name} {num}"

            if is_landmark:
                lm_level = b_level + 1
                lm_tag = "h3" if lm_level == 3 else "h2"
                parts.append(f'<{lm_tag} class="ch-landmark">{escape(ch_label)}</{lm_tag}>')
                toc_expected.append((lm_level, ch_label))
            else:
                parts.append(f'<div class="ch-head">{escape(ch_label)}</div>')

            for blk in ch["blocks"]:
                bt = blk["type"]
                if bt == "heading":
                    parts.append(f'<div class="sec-head">{bind(blk["text"])}</div>')
                elif bt == "hebrew_subtitle":
                    parts.append(f'<p class="subtitle">{bind(blk["text"])}</p>')
                elif bt == "para":
                    verses = blk["verses"]
                    # Split into contiguous prose vs poetry runs
                    prose_buf: list[str] = []

                    def flush_prose():
                        if prose_buf:
                            parts.append("<p>" + " ".join(prose_buf) + "</p>")
                            prose_buf.clear()

                    for vn, txt in verses:
                        if vn is not None and is_poetry(b["id"], num, vn):
                            flush_prose()
                            parts.append('<p class="poem">' + punct.bind_verse_number_html(f'<span class="vn">{vn}</span>', bind(txt)) + '</p>')
                        else:
                            vn_html = f'<span class="vn">{vn}</span> ' if vn is not None else ""
                            prose_buf.append(punct.bind_verse_number_html(vn_html, bind(txt)) if vn_html else bind(txt))
                    flush_prose()

    css = CSS.replace("FONTS", FONT_DIR.as_uri())
    html = (
        f'<!doctype html><html lang="{lang}" dir="rtl"><head><meta charset="utf-8">'
        f'<title>{escape(spec["pdf_title"])}</title><style>{css}</style></head>'
        f'<body><section class="{section_cls}" dir="rtl">'
        + "\n".join(parts)
        + "</section></body></html>"
    )
    return html, toc_expected


def postprocess_pdf(pdf_path: Path, toc_expected: list[tuple[int, str]], title: str, author: str) -> tuple[int, int]:
    """Fix logical-order TOC bookmarks, set /Direction /R2L, set metadata, and compress."""
    import pymupdf

    doc = pymupdf.open(str(pdf_path))
    raw_toc = doc.get_toc()
    if len(raw_toc) == len(toc_expected):
        fixed_toc = [
            [lvl, label, raw_toc[i][2]]
            for i, (lvl, label) in enumerate(toc_expected)
        ]
        doc.set_toc(fixed_toc)
    else:
        raise RuntimeError(
            f"Chrome outline count ({len(raw_toc)}) != expected ({len(toc_expected)}); "
            f"first raw={raw_toc[:3]}, first exp={toc_expected[:3]}"
        )

    doc.set_metadata({"title": title, "author": author})
    cat = doc.pdf_catalog()
    doc.xref_set_key(cat, "ViewerPreferences", "<</Direction /R2L>>")
    doc.xref_set_key(cat, "StructTreeRoot", "null")
    doc.xref_set_key(cat, "MarkInfo", "null")
    pages = doc.page_count
    tmp = pdf_path.with_suffix(".opt.pdf")
    doc.save(str(tmp), garbage=4, deflate=True, clean=True, use_objstms=True)
    doc.close()
    tmp.replace(pdf_path)
    return pages, pdf_path.stat().st_size


def build_rtl_bible_pdf(out_path: Path, spec: dict) -> tuple[int, int]:
    reader = spec["reader"]
    if reader == "helloao-bible":
        books = load_helloao_bible(spec["translation"], spec.get("max_order", 66))
    elif reader == "bundled-bible":
        books = load_bundled_hebrew_bible(spec["path"])
    else:
        raise ValueError(f"Unsupported RTL reader: {reader!r}")

    html, toc_expected = build_html(books, spec)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="folio-rtl-") as td:
        html_file = Path(td) / "book.html"
        html_file.write_text(html, "utf-8")
        subprocess.run(
            [
                find_chrome(),
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--no-pdf-header-footer",
                "--generate-pdf-document-outline",
                f"--print-to-pdf={out_path}",
                html_file.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
    return postprocess_pdf(out_path, toc_expected, spec["pdf_title"], spec["pdf_author"])
