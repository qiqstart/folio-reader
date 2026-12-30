#!/usr/bin/env python3
"""
Chinese Bible PDF builder for the Folio library pipeline (qiqstart/folio-reader#11).

Headless Chrome/Chromium HTML -> PDF, like the RTL builder, so Chrome's CJK line
breaking keeps closing punctuation (，。、」』 etc.) off the start of a line and
opening quotes off the end. Fonts: Noto Serif CJK SC / TC (SIL Open Font License
1.1), subset to the characters the book uses and embedded in the PDF.

Layout follows the BSB/WEB books: 5.5 x 8.5 in, title page with attribution,
testament divider pages, book titles, chapter headings, paragraphs as marked by
the source, poetry line by line as marked by the source, superscript verse
numbers, and an outline of testaments > books plus Psalm landmarks.
"""

from __future__ import annotations

import json
import shutil
import sys
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import punctuation as punct  # noqa: E402
REPO_ROOT = HERE.parent.parent
CACHE_ROOT = Path("/tmp/folio-library-cache")

PSALM_LANDMARKS = (1, 23, 51, 91, 103, 119, 121, 139)

FONT_SOURCES = {
    "SC": {"regular": ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 2),
           "bold": ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 2)},
    "TC": {"regular": ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 3),
           "bold": ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 3)},
}


def find_chrome() -> str:
    for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        p = shutil.which(c)
        if p:
            return p
    raise SystemExit("no Chrome/Chromium found in PATH")


def load_helloao(translation: str, max_order: int = 66) -> list[dict]:
    import sys
    sys.path.insert(0, str(HERE))
    import bible_pdf
    books, chapters = bible_pdf.download_all(translation, CACHE_ROOT / translation, max_order)
    books = sorted(books, key=lambda b: b["order"])
    out = []
    for b in books:
        out.append({
            "id": b["id"],
            "name": b.get("name") or b.get("commonName") or b["id"],
            "testament": "OT" if b["order"] <= 39 else "NT",
            "chapters": [
                {"num": n, "content": chapters[(b["id"], n)]["chapter"]["content"]}
                for n in range(1, b["numberOfChapters"] + 1)
            ],
        })
    return out


def verse_segments(item: dict) -> list[dict]:
    """Split a verse into segments: {'poem': level or None, 'text': str}.

    Plain strings are prose; {"text": ..., "poem": n} runs are poetry lines,
    separated by {"lineBreak": true}. Prose can follow poetry in the same verse.
    Footnote callers ({"noteId": n}) are left out.
    """
    segs: list[dict] = []
    cur = {"poem": None, "text": ""}

    def flush():
        nonlocal cur
        if cur["text"]:
            segs.append(cur)
        cur = {"poem": None, "text": ""}

    for c in item.get("content", []):
        if isinstance(c, str):
            if cur["poem"]:
                flush()
            cur["text"] += c
        elif isinstance(c, dict):
            if c.get("lineBreak"):
                flush()
                continue
            if "text" in c:
                if "poem" in c:
                    if not cur["poem"]:
                        flush()
                        cur["poem"] = int(c["poem"])
                    cur["text"] += c["text"]
                else:
                    if cur["poem"]:
                        flush()
                    cur["text"] += c["text"]
    flush()
    return segs


def vn(num) -> str:
    return f'<span class="vn">{num}</span>' if num is not None else ""


def clean(text: str) -> str:
    # Keep the reverential space before 神 in the simplified text; collapse runs of spaces.
    while "  " in text:
        text = text.replace("  ", " ")
    return punct.bind_html(escape(text), punct.CJK_CLOSING, punct.CJK_OPENING)


def numbered(prefix: str, text: str) -> str:
    """Verse number plus text, kept together at the start of the verse."""
    return punct.bind_verse_number_html(prefix, text) if prefix else text


CLOSING_START = punct.CJK_CLOSING
OPENING_ONLY = punct.CJK_OPENING


def merge_poem_lines(lines: list[list]) -> list[list]:
    """lines: [level, prefix, text, raw]. Join lines that are only punctuation, or
    that start with closing punctuation, to the line before; join a line that is
    only an opening bracket to the line after it. raw is the unescaped text."""
    out: list[list] = []
    pending = None  # an opening-bracket-only line waiting for the next line
    for lvl, prefix, text, raw in lines:
        raw_s = raw.strip()
        if pending is not None:
            plvl, pprefix, ptext, praw = pending
            prefix = pprefix + prefix
            text = ptext + text
            raw_s = praw.strip() + raw_s
            pending = None
        if raw_s and all(c in OPENING_ONLY for c in raw_s):
            pending = [lvl, prefix, text, raw_s]
            continue
        if out and raw_s and raw_s[0] in CLOSING_START and not prefix:
            out[-1][2] += punct.WJ + text
            continue
        if out and not prefix and punct._visible(out[-1][2])[-1:] in OPENING_ONLY:
            out[-1][2] += text
            continue
        out.append([lvl, prefix, text, raw_s])
    if pending is not None:
        out.append(pending)
    return out


def build_html(books: list[dict], spec: dict, font_files: dict) -> tuple[str, list[tuple[int, str]], set[str]]:
    labels = spec["labels"]
    toc: list[tuple[int, str]] = []
    used: set[str] = set()
    parts = [
        '<div class="cover">'
        f'<div class="title">{escape(labels["cover_title"])}</div>'
        f'<div class="sub">{escape(spec["cover_sub"])}</div>'
        '<div class="rule"></div>'
        f'<div class="kicker">{escape(labels["cover_kicker"])}</div>'
        f'<div class="attr">{spec["cover_attr_html"]}</div>'
        '</div>'
    ]
    current_testament = None
    for b in books:
        if b["testament"] != current_testament:
            current_testament = b["testament"]
            t_label = labels["ot"] if current_testament == "OT" else labels["nt"]
            parts.append(f'<h1 class="testament">{escape(t_label)}</h1>')
            toc.append((1, t_label))
        b_name = b["name"]
        parts.append(f'<h2 class="book-title">{escape(b_name)}</h2>')
        toc.append((2, b_name))
        is_psalms = b["id"] == "PSA"
        num_ch = len(b["chapters"])

        for ch in b["chapters"]:
            num = ch["num"]
            if is_psalms:
                ch_label = labels["psalm"].format(n=num)
            else:
                ch_label = labels["chapter"].format(n=num) if num_ch > 1 else ""
            if is_psalms and num in PSALM_LANDMARKS:
                parts.append(f'<h3 class="ch-landmark">{escape(ch_label)}</h3>')
                toc.append((3, ch_label))
            elif ch_label:
                parts.append(f'<div class="ch-head">{escape(ch_label)}</div>')

            prose: list[str] = []
            poem_open = False
            poem_lines: list[list] = []

            def flush_prose():
                if prose:
                    parts.append('<p class="prose">' + "".join(prose) + "</p>")
                    prose.clear()

            def flush_poem_lines():
                if poem_lines:
                    for lvl, prefix, text, raw in merge_poem_lines(poem_lines):
                        parts.append(f'<p class="poem l{lvl}">{numbered(prefix, text)}</p>')
                    poem_lines.clear()

            def close_poem():
                nonlocal poem_open
                flush_poem_lines()
                if poem_open:
                    parts.append("</div>")
                    poem_open = False

            first_block = True
            for item in ch["content"]:
                t = item.get("type")
                if t in ("heading", "hebrew_subtitle"):
                    flush_prose()
                    close_poem()
                    txt = "".join(c if isinstance(c, str) else c.get("text", "") for c in item.get("content", [])).strip()
                    if txt:
                        cls = "sec-head" if t == "heading" else "subtitle"
                        # Amos headings in the simplified text start with a dash ("—亚兰"); keep it.
                        htxt = clean(txt)
                        if txt.startswith("—"):
                            htxt = escape(txt[0]) + punct.WJ + clean(txt[1:])
                        parts.append(f'<p class="{cls}">{htxt}</p>')
                elif t == "line_break":
                    flush_prose()
                    if item.get("paragraph") is None and poem_open:
                        flush_poem_lines()
                        parts.append('<div class="stanza-gap"></div>')
                    elif item.get("paragraph") is not None:
                        close_poem()
                elif t == "verse":
                    segs = verse_segments(item)
                    number_done = False
                    for seg in segs:
                        text = seg["text"]
                        if seg["poem"]:
                            flush_prose()
                            if not poem_open:
                                parts.append('<div class="poetry">')
                                poem_open = True
                            prefix = ""
                            if not number_done:
                                prefix = vn(item.get("number"))
                                number_done = True
                            lvl = min(3, max(1, seg["poem"]))
                            if text.strip() or prefix:
                                poem_lines.append([lvl, prefix, clean(text.strip()), text.strip()])
                        else:
                            close_poem()
                            if text.strip() or not number_done:
                                prefix = ""
                                if not number_done:
                                    prefix = vn(item.get("number"))
                                    number_done = True
                                prose.append(numbered(prefix, clean(text)))
                first_block = False
            flush_prose()
            close_poem()

    body = "\n".join(parts)
    used.update(ch for ch in body if not ch.isascii())
    css = CSS.replace("REGULAR", font_files["regular"].as_uri()).replace("BOLD", font_files["bold"].as_uri())
    html = (
        f'<!doctype html><html lang="{spec["lang"]}"><head><meta charset="utf-8">'
        f'<title>{escape(spec["pdf_title"])}</title><style>{css}</style></head>'
        f'<body>{body}</body></html>'
    )
    return html, toc, used


CSS = """
@font-face { font-family: CJK; src: url("REGULAR"); font-weight: normal; }
@font-face { font-family: CJK; src: url("BOLD"); font-weight: bold; }
@page {
  size: 5.5in 8.5in;
  margin: 50pt 44pt 46pt 44pt;
  @bottom-center { content: counter(page); font-family: CJK, serif; font-size: 9.5pt; color: #5e5347; }
}
@page :first { @bottom-center { content: none; } }
html, body { margin: 0; padding: 0; }
body {
  font-family: CJK, serif;
  color: #1e1a16;
  font-size: 13.5pt;
  line-height: 1.55;
  line-break: strict;
  word-break: normal;
}
.cover { text-align: center; padding-top: 130pt; break-after: page; }
.cover .title { font-size: 34pt; font-weight: bold; letter-spacing: 0.15em; margin: 0 0 14pt; }
.cover .sub { font-size: 15pt; color: #6b2d22; margin: 0 0 16pt; }
.cover .rule { width: 308pt; height: 0.6pt; background: #b9aa96; margin: 0 auto 14pt; }
.cover .kicker { font-size: 11pt; color: #5e5347; }
.cover .attr { margin: 170pt auto 0; max-width: 300pt; font-size: 10.5pt; line-height: 1.5; color: #5e5347; }
.cover .attr .lat { font-family: CJK, serif; }
h1.testament {
  break-before: page; break-after: page;
  text-align: center; padding-top: 190pt;
  font-size: 24pt; font-weight: bold; margin: 0;
}
h2.book-title {
  break-before: page;
  text-align: center; font-size: 21pt; font-weight: bold;
  margin: 6pt 0 10pt; padding-bottom: 8pt;
  border-bottom: 0.6pt solid #b9aa96;
  break-after: avoid;
}
.ch-head, h3.ch-landmark {
  font-size: 15pt; font-weight: bold; color: #6b2d22;
  margin: 13pt 0 4pt;
  break-after: avoid;
}
h3.ch-landmark { }
.sec-head { font-size: 13pt; font-weight: bold; margin: 9pt 0 3pt; break-after: avoid; text-indent: 0; }
p.subtitle { font-size: 12pt; color: #5e5347; margin: 2pt 0 5pt; break-after: avoid; text-indent: 0; }
.nw { white-space: nowrap; }
p.prose { margin: 0 0 4pt; text-align: justify; text-indent: 2em; orphans: 2; widows: 2; }
.poetry { margin: 2pt 0 5pt; }
p.poem { margin: 0 0 1.5pt; text-align: left; text-indent: -1em; padding-left: 3em; }
p.poem.l2 { padding-left: 4.2em; }
p.poem.l3 { padding-left: 5.4em; }
.stanza-gap { height: 6pt; }
.vn { font-size: 8.5pt; font-weight: bold; color: #6b5d4d; vertical-align: super; line-height: 0; margin-right: 1.5pt; text-indent: 0; }
"""


def collect_chars(books: list[dict], spec: dict) -> set[str]:
    chars: set[str] = set()

    def add(s: str):
        chars.update(s)

    for b in books:
        add(b["name"])
        for ch in b["chapters"]:
            for item in ch["content"]:
                for c in item.get("content", []) if isinstance(item.get("content"), list) else []:
                    if isinstance(c, str):
                        add(c)
                    elif isinstance(c, dict) and "text" in c:
                        add(c["text"])
    for v in spec["labels"].values():
        add(v)
    add(spec["cover_sub"])
    add(spec["pdf_title"])
    # ASCII digits, Latin letters and punctuation used by labels, page numbers and attribution
    add("".join(chr(c) for c in range(0x20, 0x7F)))
    add("·—–‘’“”…")
    return chars


def subset_font(src: str, index: int, chars: set[str], out: Path) -> None:
    from fontTools import subset
    from fontTools.ttLib import TTFont

    font = TTFont(src, fontNumber=index)
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    opts.drop_tables = []
    sub = subset.Subsetter(opts)
    sub.populate(text="".join(sorted(chars)))
    sub.subset(font)
    font.save(str(out))


def missing_glyphs(src: str, index: int, chars: set[str]) -> list[str]:
    from fontTools.ttLib import TTFont
    font = TTFont(src, fontNumber=index)
    cmap = font.getBestCmap()
    return sorted(c for c in chars if not c.isspace() and ord(c) not in cmap)


def postprocess(pdf_path: Path, toc_expected: list[tuple[int, str]], title: str, author: str) -> tuple[int, int]:
    """Set bookmarks and metadata, then losslessly compress Chrome's PDF."""
    import pikepdf

    tmp = pdf_path.with_suffix(".opt.pdf")
    with pikepdf.open(str(pdf_path)) as doc:
        with doc.open_outline() as outline:
            entries = []

            def walk(items, level):
                for item in items:
                    entries.append((level, item))
                    walk(item.children, level + 1)

            walk(outline.root, 1)
            actual = [level for level, _ in entries]
            expected = [level for level, _ in toc_expected]
            if actual != expected:
                raise RuntimeError("Chrome outline hierarchy does not match the expected testament > book outline")
            for (_, item), (_, label) in zip(entries, toc_expected):
                item.title = label

        doc.docinfo["/Title"] = title
        doc.docinfo["/Author"] = author

        # Tagged-PDF structure is only accessibility metadata; text, glyph outlines
        # and ToUnicode maps remain intact.
        def remove_tags(obj):
            for key in ("/StructParents", "/StructParent"):
                if key in obj:
                    del obj[key]

        for key in ("/StructTreeRoot", "/MarkInfo"):
            if key in doc.Root:
                del doc.Root[key]
        for page in doc.pages:
            remove_tags(page.obj)
            for annotation in page.obj.get("/Annots", []):
                remove_tags(annotation)

        pages = len(doc.pages)
        doc.save(
            str(tmp),
            compress_streams=True,
            recompress_flate=True,
            object_stream_mode=pikepdf.ObjectStreamMode.generate,
        )
    tmp.replace(pdf_path)
    return pages, pdf_path.stat().st_size


def build_cjk_bible_pdf(out_path: Path, spec: dict) -> tuple[int, int]:
    books = load_helloao(spec["translation"], spec.get("max_order", 66))
    chars = collect_chars(books, spec)
    fonts = FONT_SOURCES[spec["font"]]
    for weight in ("regular", "bold"):
        src, idx = fonts[weight]
        miss = missing_glyphs(src, idx, chars)
        if miss:
            print(f"  [{spec['tag']}] glyphs missing from {Path(src).name}#{idx}: {miss}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="folio-cjk-") as td:
        tdp = Path(td)
        font_files = {}
        for weight in ("regular", "bold"):
            src, idx = fonts[weight]
            font_files[weight] = tdp / f"cjk-{weight}.otf"
            subset_font(src, idx, chars, font_files[weight])
        print(
            f"  [{spec['tag']}] {len(chars)} distinct characters; subset fonts "
            f"{font_files['regular'].stat().st_size:,} + {font_files['bold'].stat().st_size:,} bytes"
        )
        html, toc, _ = build_html(books, spec, font_files)
        html_file = tdp / "book.html"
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
    return postprocess(out_path, toc, spec["pdf_title"], spec["pdf_author"])
