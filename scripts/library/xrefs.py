#!/usr/bin/env python3
"""
Cross-references pipeline for Folio Reader Bible PDFs (qiqstart/folio-reader#16).

Sources:
  - OpenBible.info Cross References (https://www.openbible.info/labs/cross-references/)
    Licensed under Creative Commons Attribution (CC BY); derived primarily from the
    public-domain Treasury of Scripture Knowledge.

Approach (zero-reflow, ink-safe):
  1. Scan an already-built Bible PDF (e.g. starter/holy-bible-bsb.pdf) with PyMuPDF
     to locate every book heading, chapter heading, and verse number span (exact bbox).
  2. Emit compact sidecar JSON under library/xrefs/:
       - refs.json: shared top-N cross-references per canonical OSIS verse id.
       - <id>-verses.json: per-Bible verse -> [page, u0, v0, u1, v1] (0..1000 ints)
         plus page -> [[verseId, u0, v0, u1, v1], ...] for O(1) tap lookup.
  3. Inject PDF GoTo /Link annotations directly onto each verse number's bounding box
     pointing to its #1 top-voted cross-reference (border width 0, zero text reflow).
  4. Verify that page count and sampled word bounding boxes are 100% unchanged so
     existing readers' ink strokes and highlights stay pixel-aligned.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
XREFS_DIR = REPO_ROOT / "library" / "xrefs"
DEFAULT_CACHE_DIR = Path("/tmp/folio-study-data")
OPENBIBLE_URL = "https://a.openbible.info/data/cross-references.zip"

# Canonical 66-book mapping: uppercase PDF book title -> (OSIS id, short display label)
BOOK_TITLE_TO_OSIS: dict[str, tuple[str, str]] = {
    "GENESIS": ("Gen", "Gen"),
    "EXODUS": ("Exod", "Exod"),
    "LEVITICUS": ("Lev", "Lev"),
    "NUMBERS": ("Num", "Num"),
    "DEUTERONOMY": ("Deut", "Deut"),
    "JOSHUA": ("Josh", "Josh"),
    "JUDGES": ("Judg", "Judg"),
    "RUTH": ("Ruth", "Ruth"),
    "1 SAMUEL": ("1Sam", "1 Sam"),
    "2 SAMUEL": ("2Sam", "2 Sam"),
    "1 KINGS": ("1Kgs", "1 Kgs"),
    "2 KINGS": ("2Kgs", "2 Kgs"),
    "1 CHRONICLES": ("1Chr", "1 Chr"),
    "2 CHRONICLES": ("2Chr", "2 Chr"),
    "EZRA": ("Ezra", "Ezra"),
    "NEHEMIAH": ("Neh", "Neh"),
    "ESTHER": ("Esth", "Esth"),
    "JOB": ("Job", "Job"),
    "PSALMS": ("Ps", "Ps"),
    "PROVERBS": ("Prov", "Prov"),
    "ECCLESIASTES": ("Eccl", "Eccl"),
    "SONG OF SOLOMON": ("Song", "Song"),
    "SONG OF SONGS": ("Song", "Song"),
    "ISAIAH": ("Isa", "Isa"),
    "JEREMIAH": ("Jer", "Jer"),
    "LAMENTATIONS": ("Lam", "Lam"),
    "EZEKIEL": ("Ezek", "Ezek"),
    "DANIEL": ("Dan", "Dan"),
    "HOSEA": ("Hos", "Hos"),
    "JOEL": ("Joel", "Joel"),
    "AMOS": ("Amos", "Amos"),
    "OBADIAH": ("Obad", "Obad"),
    "JONAH": ("Jonah", "Jonah"),
    "MICAH": ("Mic", "Mic"),
    "NAHUM": ("Nah", "Nah"),
    "HABAKKUK": ("Hab", "Hab"),
    "ZEPHANIAH": ("Zeph", "Zeph"),
    "HAGGAI": ("Hag", "Hag"),
    "ZECHARIAH": ("Zech", "Zech"),
    "MALACHI": ("Mal", "Mal"),
    "MATTHEW": ("Matt", "Matt"),
    "MARK": ("Mark", "Mark"),
    "LUKE": ("Luke", "Luke"),
    "JOHN": ("John", "John"),
    "ACTS": ("Acts", "Acts"),
    "ROMANS": ("Rom", "Rom"),
    "1 CORINTHIANS": ("1Cor", "1 Cor"),
    "2 CORINTHIANS": ("2Cor", "2 Cor"),
    "GALATIANS": ("Gal", "Gal"),
    "EPHESIANS": ("Eph", "Eph"),
    "PHILIPPIANS": ("Phil", "Phil"),
    "COLOSSIANS": ("Col", "Col"),
    "1 THESSALONIANS": ("1Thess", "1 Thess"),
    "2 THESSALONIANS": ("2Thess", "2 Thess"),
    "1 TIMOTHY": ("1Tim", "1 Tim"),
    "2 TIMOTHY": ("2Tim", "2 Tim"),
    "TITUS": ("Titus", "Titus"),
    "PHILEMON": ("Phlm", "Phlm"),
    "HEBREWS": ("Heb", "Heb"),
    "JAMES": ("Jas", "Jas"),
    "1 PETER": ("1Pet", "1 Pet"),
    "2 PETER": ("2Pet", "2 Pet"),
    "1 JOHN": ("1John", "1 John"),
    "2 JOHN": ("2John", "2 John"),
    "3 JOHN": ("3John", "3 John"),
    "JUDE": ("Jude", "Jude"),
    "REVELATION": ("Rev", "Rev"),
}

OSIS_DISPLAY: dict[str, str] = {osis: disp for osis, disp in BOOK_TITLE_TO_OSIS.values()}

CHAPTER_RE = re.compile(r"^(?:Chapter|Psalm|Cap[ií]tulo|Salmo)\s+(\d+)$", re.IGNORECASE)
VERSE_NUM_RE = re.compile(r"^\d{1,3}$")


def ensure_openbible_txt(cache_dir: Path = DEFAULT_CACHE_DIR) -> Path:
    """Download and unzip OpenBible.info cross-references.zip if not cached."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    txt_path = cache_dir / "cross_references.txt"
    if txt_path.exists():
        return txt_path
    zip_path = cache_dir / "cross-references.zip"
    if not zip_path.exists():
        req = urllib.request.Request(OPENBIBLE_URL, headers={"User-Agent": "FolioReader/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            zip_path.write_bytes(resp.read())
    with zipfile.ZipFile(zip_path) as zf:
        zf.extract("cross_references.txt", cache_dir)
    return txt_path


def parse_openbible(txt_path: Path, max_per_verse: int = 5, min_votes: int = 1) -> dict[str, list[str]]:
    """Parse OpenBible.info cross_references.txt into {osis_from: [osis_to, ...]} sorted by votes desc."""
    raw: dict[str, list[tuple[int, str]]] = defaultdict(list)
    with txt_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("From Verse"):
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            src, dst, votes_s = parts[0].strip(), parts[1].strip(), parts[2].strip()
            try:
                votes = int(votes_s)
            except ValueError:
                continue
            if votes < min_votes:
                continue
            # Normalize range dst: "Rom.1.19-Rom.1.20" -> "Rom.1.19-20" (same book+chapter)
            if "-" in dst:
                a, b = dst.split("-", 1)
                ap = a.split(".")
                bp = b.split(".")
                if len(ap) == 3 and len(bp) == 3 and ap[0] == bp[0] and ap[1] == bp[1]:
                    dst_norm = f"{a}-{bp[2]}"
                else:
                    dst_norm = dst
            else:
                dst_norm = dst
            raw[src].append((votes, dst_norm))

    out: dict[str, list[str]] = {}
    for src, items in raw.items():
        items.sort(key=lambda x: (-x[0], x[1]))
        seen: set[str] = set()
        top: list[str] = []
        for _v, dst in items:
            if dst == src or dst in seen:
                continue
            seen.add(dst)
            top.append(dst)
            if len(top) >= max_per_verse:
                break
        if top:
            out[src] = top
    return out


def target_start_osis(ref: str) -> str:
    """Return the starting single-verse OSIS id for a ref or range (e.g. 'Rom.1.19-20' -> 'Rom.1.19')."""
    if "-" in ref:
        return ref.split("-", 1)[0]
    return ref


def extract_verse_positions(pdf_path: Path) -> dict[str, list[int]]:
    """
    Scan a bible_pdf.py PDF and return {osis_id: [page_1based, u0, v0, u1, v1]}
    where u0, v0, u1, v1 are normalized page coordinates scaled to 0..1000 ints.
    """
    import pymupdf

    doc = pymupdf.open(str(pdf_path))
    verses: dict[str, list[int]] = {}
    cur_book: str | None = None
    cur_chapter: int | None = None

    for pno in range(doc.page_count):
        page = doc[pno]
        W = float(page.rect.width)
        H = float(page.rect.height)
        d = page.get_text("dict")
        for block in d.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                # Combine line text for book/chapter heading detection
                spans = line.get("spans", [])
                if not spans:
                    continue
                first = spans[0]
                size = round(float(first.get("size", 0)), 1)
                color = int(first.get("color", 0))
                font = str(first.get("font", ""))
                line_text = "".join(s.get("text", "") for s in spans).strip()

                # Book heading: 21pt Times-Bold, ink color 0x1e1a16
                if size >= 20.0 and "Bold" in font and color == 0x1E1A16:
                    key = line_text.upper()
                    if key in BOOK_TITLE_TO_OSIS:
                        cur_book = BOOK_TITLE_TO_OSIS[key][0]
                        cur_chapter = 1 if cur_book in {"Obad", "Phlm", "2John", "3John", "Jude"} else None
                        continue

                # Chapter heading: 15pt Times-Bold, accent color 0x6b2d22
                if 14.0 <= size <= 16.0 and "Bold" in font and color == 0x6B2D22:
                    m = CHAPTER_RE.match(line_text)
                    if m and cur_book:
                        cur_chapter = int(m.group(1))
                        continue

                # Verse numbers: 8.5pt Times-Bold, muted brown 0x6b5d4d
                if cur_book and cur_chapter:
                    for s in spans:
                        ss = round(float(s.get("size", 0)), 1)
                        sc = int(s.get("color", 0))
                        sf = str(s.get("font", ""))
                        st = str(s.get("text", "")).strip()
                        if 8.0 <= ss <= 9.0 and "Bold" in sf and sc == 0x6B5D4D and VERSE_NUM_RE.match(st):
                            vnum = int(st)
                            osis = f"{cur_book}.{cur_chapter}.{vnum}"
                            if osis not in verses:
                                x0, y0, x1, y1 = s["bbox"]
                                verses[osis] = [
                                    pno + 1,
                                    max(0, min(1000, round(x0 / W * 1000))),
                                    max(0, min(1000, round(y0 / H * 1000))),
                                    max(0, min(1000, round(x1 / W * 1000))),
                                    max(0, min(1000, round(y1 / H * 1000))),
                                ]

    doc.close()
    return verses


def snapshot_layout(pdf_path: Path, sample_pages: list[int] | None = None) -> tuple[int, dict[int, list[tuple]]]:
    """Capture page count and word bboxes on sampled pages to prove zero reflow."""
    import pymupdf

    doc = pymupdf.open(str(pdf_path))
    n = doc.page_count
    if sample_pages is None:
        sample_pages = sorted({1, 3, 4, 5, min(100, n), min(1500, n), min(3000, n), n})
    snap: dict[int, list[tuple]] = {}
    for p in sample_pages:
        if 1 <= p <= n:
            words = doc[p - 1].get_text("words")
            snap[p] = [(round(w[0], 2), round(w[1], 2), round(w[2], 2), round(w[3], 2), w[4]) for w in words]
    doc.close()
    return n, snap


def inject_goto_links(
    pdf_path: Path,
    verses: dict[str, list[int]],
    refs: dict[str, list[str]],
    out_path: Path | None = None,
) -> int:
    """
    Add invisible-border PDF GoTo /Link annotations on each verse number pointing to its
    top cross-reference target page & vertical position. Zero text reflow.
    """
    import pikepdf
    import pymupdf

    before_pages, before_snap = snapshot_layout(pdf_path)

    doc = pymupdf.open(str(pdf_path))
    # Clear any existing internal GoTo link annotations so re-runs are idempotent
    for pno in range(doc.page_count):
        page = doc[pno]
        for lnk in list(page.get_links()):
            if lnk.get("kind") == pymupdf.LINK_GOTO:
                page.delete_link(lnk)

    added = 0
    # Group links by source page
    by_page: dict[int, list[tuple[str, list[int], list[int]]]] = defaultdict(list)
    for src_osis, src_pos in verses.items():
        targets = refs.get(src_osis)
        if not targets:
            continue
        dst_pos = None
        for t in targets:
            start_osis = target_start_osis(t)
            if start_osis in verses:
                dst_pos = verses[start_osis]
                break
        if dst_pos is None:
            continue
        by_page[src_pos[0]].append((src_osis, src_pos, dst_pos))

    for pno_1, items in by_page.items():
        page = doc[pno_1 - 1]
        W = float(page.rect.width)
        H = float(page.rect.height)
        for _src_osis, src_pos, dst_pos in items:
            _, u0, v0, u1, v1 = src_pos
            # Slightly pad the link rect around the 8.5pt verse number for easy tapping
            x0 = max(0.0, (u0 / 1000.0) * W - 3.0)
            y0 = max(0.0, (v0 / 1000.0) * H - 2.0)
            x1 = min(W, (u1 / 1000.0) * W + 3.0)
            y1 = min(H, (v1 / 1000.0) * H + 3.0)
            dst_page_0 = dst_pos[0] - 1
            dst_y = max(0.0, (dst_pos[2] / 1000.0) * H - 12.0)
            page.insert_link({
                "kind": pymupdf.LINK_GOTO,
                "from": pymupdf.Rect(x0, y0, x1, y1),
                "page": dst_page_0,
                "to": pymupdf.Point(44.0, dst_y),
            })
            added += 1

    # Remove visible borders on all link annotations (PDF default is 1pt box if /Border omitted)
    for pno in range(doc.page_count):
        page = doc[pno]
        for annot in page.annots() or []:
            if annot.type[0] == pymupdf.PDF_ANNOT_LINK:
                annot.set_border(width=0)
                annot.update()

    target_path = out_path or pdf_path
    tmp_raw = target_path.with_suffix(".xrefs-raw.pdf")
    tmp_opt = target_path.with_suffix(".xrefs-opt.pdf")
    doc.save(str(tmp_raw), garbage=3, deflate=True)
    doc.close()

    # Recompress with pikepdf object streams for compact file size
    with pikepdf.open(str(tmp_raw)) as pdf:
        pdf.save(
            str(tmp_opt),
            compress_streams=True,
            object_stream_mode=pikepdf.ObjectStreamMode.generate,
            recompress_flate=False,
        )
    tmp_raw.unlink(missing_ok=True)

    after_pages, after_snap = snapshot_layout(tmp_opt)
    if after_pages != before_pages or after_snap != before_snap:
        tmp_opt.unlink(missing_ok=True)
        raise RuntimeError(f"Zero-reflow check failed for {pdf_path.name}: pages {before_pages} -> {after_pages}")

    tmp_opt.replace(target_path)
    return added


def write_sidecars(
    book_id: str,
    verses: dict[str, list[int]],
    refs: dict[str, list[str]],
    out_dir: Path = XREFS_DIR,
) -> tuple[Path, Path]:
    """Write shared refs.json and per-book <book_id>-verses.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    refs_path = out_dir / "refs.json"
    refs_payload = {
        "version": 1,
        "source": "OpenBible.info Cross References",
        "license": "CC-BY-4.0",
        "url": "https://www.openbible.info/labs/cross-references/",
        "attribution": "Cross-references from OpenBible.info (CC BY), derived primarily from the public-domain Treasury of Scripture Knowledge.",
        "maxPerVerse": 5,
        "display": OSIS_DISPLAY,
        "refs": refs,
    }
    refs_path.write_text(json.dumps(refs_payload, separators=(",", ":")), encoding="utf-8")

    verses_path = out_dir / f"{book_id.lower()}-verses.json"
    verses_payload = {
        "version": 1,
        "book": book_id.upper(),
        "verses": verses,
    }
    verses_path.write_text(json.dumps(verses_payload, separators=(",", ":")), encoding="utf-8")
    return refs_path, verses_path


def process_bible(book_id: str, pdf_path: Path, max_per_verse: int = 5, cache_dir: Path = DEFAULT_CACHE_DIR) -> dict:
    txt_path = ensure_openbible_txt(cache_dir)
    refs = parse_openbible(txt_path, max_per_verse=max_per_verse)
    verses = extract_verse_positions(pdf_path)
    refs_path, verses_path = write_sidecars(book_id, verses, refs)
    before_size = pdf_path.stat().st_size
    links_added = inject_goto_links(pdf_path, verses, refs)
    after_size = pdf_path.stat().st_size
    # Bind the map to the final, linked PDF and the precise map bytes.
    edition = {
        "pdfSha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
        "versesSha256": hashlib.sha256(verses_path.read_bytes()).hexdigest(),
    }
    (verses_path.parent / f"{book_id.lower()}-edition.json").write_text(json.dumps(edition, separators=(",", ":")), encoding="utf-8")
    return {
        "book": book_id,
        "pdf": str(pdf_path.relative_to(REPO_ROOT)),
        "verses_found": len(verses),
        "refs_total": len(refs),
        "links_added": links_added,
        "size_before": before_size,
        "size_after": after_size,
        "refs_json_bytes": refs_path.stat().st_size,
        "verses_json_bytes": verses_path.stat().st_size,
    }


def main():
    ap = argparse.ArgumentParser(description="Add OpenBible.info cross-references to Folio Bible PDFs (zero reflow).")
    ap.add_argument("--book", action="append", choices=["BSB", "WEB"], help="Book(s) to process (default: BSB and WEB)")
    ap.add_argument("--max-refs", type=int, default=5, help="Max cross-references per verse (default: 5)")
    args = ap.parse_args()
    targets = args.book or ["BSB", "WEB"]
    pdf_map = {
        "BSB": REPO_ROOT / "starter" / "holy-bible-bsb.pdf",
        "WEB": REPO_ROOT / "starter" / "holy-bible-web.pdf",
    }
    for bid in targets:
        info = process_bible(bid, pdf_map[bid], max_per_verse=args.max_refs)
        print(json.dumps(info, indent=2), flush=True)


if __name__ == "__main__":
    main()
