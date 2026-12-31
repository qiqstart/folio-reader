#!/usr/bin/env python3
"""
Build BSB Strong's per-book sidecars and trimmed STEPBible lexicon for Folio Reader (#16).

Sources & licenses:
  - Berean Standard Bible Translation Tables (https://bereanbible.com/bsb_tables.tsv)
    Public Domain (CC0 1.0 / public-domain dedication by Berean Bible).
  - STEPBible Brief Lexicons: TBESG (Greek) and TBESH (Hebrew glosses only)
    from https://github.com/STEPBible/STEPBible-Data, Creative Commons Attribution 4.0 (CC BY 4.0).

Output (generic sidecar format reusable by TAHOT/TAGNT/OSHB/BYZ in future follow-ups):
  - library/strongs/lexicon.json
  - library/strongs/bsb/index.json
  - library/strongs/bsb/<OSIS>.json (66 per-book chunks, loaded lazily)
"""

from __future__ import annotations

import argparse
import hashlib
import csv
import json
import re
import urllib.request
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STRONGS_DIR = REPO_ROOT / "library" / "strongs"
DEFAULT_CACHE_DIR = Path("/tmp/folio-study-data")
BSB_TABLES_URL = "https://bereanbible.com/bsb_tables.tsv"

# Canonical 66-book mapping: uppercase book title -> OSIS id
BOOK_TITLE_TO_OSIS: dict[str, str] = {
    "GENESIS": "Gen", "EXODUS": "Exod", "LEVITICUS": "Lev", "NUMBERS": "Num",
    "DEUTERONOMY": "Deut", "JOSHUA": "Josh", "JUDGES": "Judg", "RUTH": "Ruth",
    "1 SAMUEL": "1Sam", "2 SAMUEL": "2Sam", "1 KINGS": "1Kgs", "2 KINGS": "2Kgs",
    "1 CHRONICLES": "1Chr", "2 CHRONICLES": "2Chr", "EZRA": "Ezra", "NEHEMIAH": "Neh",
    "ESTHER": "Esth", "JOB": "Job", "PSALMS": "Ps", "PSALM": "Ps", "PROVERBS": "Prov",
    "ECCLESIASTES": "Eccl", "SONG OF SOLOMON": "Song", "SONG OF SONGS": "Song",
    "ISAIAH": "Isa", "JEREMIAH": "Jer", "LAMENTATIONS": "Lam", "EZEKIEL": "Ezek",
    "DANIEL": "Dan", "HOSEA": "Hos", "JOEL": "Joel", "AMOS": "Amos",
    "OBADIAH": "Obad", "JONAH": "Jonah", "MICAH": "Mic", "NAHUM": "Nah",
    "HABAKKUK": "Hab", "ZEPHANIAH": "Zeph", "HAGGAI": "Hag", "ZECHARIAH": "Zech",
    "MALACHI": "Mal", "MATTHEW": "Matt", "MARK": "Mark", "LUKE": "Luke",
    "JOHN": "John", "ACTS": "Acts", "ROMANS": "Rom", "1 CORINTHIANS": "1Cor",
    "2 CORINTHIANS": "2Cor", "GALATIANS": "Gal", "EPHESIANS": "Eph",
    "PHILIPPIANS": "Phil", "COLOSSIANS": "Col", "1 THESSALONIANS": "1Thess",
    "2 THESSALONIANS": "2Thess", "1 TIMOTHY": "1Tim", "2 TIMOTHY": "2Tim",
    "TITUS": "Titus", "PHILEMON": "Phlm", "HEBREWS": "Heb", "JAMES": "Jas",
    "1 PETER": "1Pet", "2 PETER": "2Pet", "1 JOHN": "1John", "2 JOHN": "2John",
    "3 JOHN": "3John", "JUDE": "Jude", "REVELATION": "Rev",
}

SINGLE_CHAPTER_BOOKS = {"Obad", "Phlm", "2John", "3John", "Jude"}
CHAPTER_RE = re.compile(r"^(?:Chapter|Psalm)\s+(\d+)$", re.IGNORECASE)
VERSE_NUM_RE = re.compile(r"^\d{1,3}$")
VERSE_ID_RE = re.compile(r"^(.+?)\s+(\d+):(\d+)$")
WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
STRONGS_BASE_RE = re.compile(r"^([HG])0*(\d+)")


def norm_word(w: str) -> str:
    """Normalize an English word token for robust PDF-to-table matching."""
    s = w.replace("\u2019", "'").replace("\u2018", "'").strip().lower()
    s = re.sub(r"^[^a-z]+|[^a-z]+$", "", s)
    return s


def tokenize_english(text: str) -> list[str]:
    clean = text.replace("\u2019", "'").replace("\u2018", "'")
    out = []
    for m in WORD_RE.finditer(clean):
        nw = norm_word(m.group(0))
        if nw:
            out.append(nw)
    return out


def base_strongs(code: str) -> str | None:
    m = STRONGS_BASE_RE.match(code.strip().upper())
    if not m:
        return None
    return f"{m.group(1)}{int(m.group(2))}"


def ensure_bsb_tables(cache_dir: Path = DEFAULT_CACHE_DIR) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    tsv_path = cache_dir / "bsb_tables.tsv"
    if not tsv_path.exists():
        req = urllib.request.Request(BSB_TABLES_URL, headers={"User-Agent": "FolioReader/1.0"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            tsv_path.write_bytes(resp.read())
    return tsv_path


def parse_bsb_tables(tsv_path: Path) -> dict[str, list[tuple[str, str]]]:
    """
    Parse bsb_tables.tsv into {osis_verse: [(word_norm, strongs_code), ...]} ordered by BSB Sort.
    """
    # Collect (bsb_sort, word_norm, strongs) per verse
    per_verse: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    cur_osis: str | None = None

    with tsv_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.reader(fh, delimiter="\t")
        header = next(reader, None)
        if not header:
            return {}
        for row in reader:
            if len(row) < 19:
                continue
            vid = row[12].strip()
            if vid:
                m = VERSE_ID_RE.match(vid)
                if m:
                    bname = m.group(1).strip().upper()
                    osis_book = BOOK_TITLE_TO_OSIS.get(bname)
                    if osis_book:
                        cur_osis = f"{osis_book}.{int(m.group(2))}.{int(m.group(3))}"
            if not cur_osis:
                continue
            bsb_text = row[18].strip()
            if not bsb_text or bsb_text == "-":
                continue
            str_heb = row[10].strip()
            str_grk = row[11].strip()
            code = ""
            if str_heb and str_heb.isdigit():
                code = f"H{int(str_heb)}"
            elif str_grk and str_grk.isdigit():
                code = f"G{int(str_grk)}"
            try:
                sort_key = int(row[2].strip())
            except ValueError:
                sort_key = 0
            words = tokenize_english(bsb_text)
            for idx, w in enumerate(words):
                per_verse[cur_osis].append((sort_key * 100 + idx, w, code))

    out: dict[str, list[tuple[str, str]]] = {}
    for osis, items in per_verse.items():
        items.sort(key=lambda x: x[0])
        out[osis] = [(w, c) for _sk, w, c in items]
    return out


def align_verse_words(pdf_words: list[str], table_words: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """
    Sequentially align PDF verse words against BSB table (word, strongs) pairs.
    Handles minor punctuation/wording differences with a small lookahead window.
    """
    out: list[tuple[str, str]] = []
    ti = 0
    n = len(table_words)
    for pw in pdf_words:
        code = ""
        # Exact or short-lookahead match
        found = -1
        for k in range(ti, min(n, ti + 6)):
            if table_words[k][0] == pw:
                found = k
                break
        if found >= 0:
            code = table_words[found][1]
            ti = found + 1
        out.append((pw, code))
    return out


def build_trimmed_lexicon(step_json_path: Path, out_path: Path, max_def_chars: int = 280) -> dict:
    """Trim STEPBible step.json (TBESG + TBESH glosses) to a compact base-Strong's lookup dictionary."""
    raw = json.loads(step_json_path.read_text(encoding="utf-8"))
    entries: dict[str, list[str]] = {}

    def clean_def(d: str, gloss: str) -> str:
        s = re.sub(r"\s+", " ", (d or "").replace("__", " ")).strip()
        if not s or s.lower() == (gloss or "").strip().lower():
            return ""
        if len(s) > max_def_chars:
            cut = s[:max_def_chars].rsplit(" ", 1)[0].rstrip(" ,;:")
            s = cut + "…"
        return s

    for bucket in ("hbo", "grc"):
        for item in raw.get(bucket, []):
            raw_code = str(item.get("s", "")).strip()
            bc = base_strongs(raw_code)
            if not bc:
                continue
            is_exact = raw_code.upper() == bc or raw_code.upper() == f"{bc[0]}{bc[1:].zfill(4)}"
            # Prefer exact base entry; otherwise keep the first extended entry (e.g. H430G)
            if bc in entries and not is_exact:
                continue
            lemma = str(item.get("l", "")).strip()
            translit = str(item.get("x", "")).strip()
            gloss = str(item.get("g", "")).strip()
            defn = clean_def(str(item.get("d", "")), gloss)
            entries[bc] = [lemma, translit, gloss, defn] if defn else [lemma, translit, gloss]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "source": "STEPBible Brief Lexicons (TBESG & TBESH glosses)",
        "license": "CC-BY-4.0",
        "url": "https://github.com/STEPBible/STEPBible-Data",
        "attribution": "STEPBible Brief Lexicons (TBESG, TBESH glosses), stepbible.org, Tyndale House, Cambridge (CC BY 4.0).",
        "entries": entries,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {"entries": len(entries), "bytes": out_path.stat().st_size}


def build_bsb_sidecars(pdf_path: Path, tsv_path: Path, out_dir: Path) -> dict:
    """Scan holy-bible-bsb.pdf and emit per-Bible-book Strong's sidecar chunks + index.json."""
    import pymupdf

    table_by_verse = parse_bsb_tables(tsv_path)
    doc = pymupdf.open(str(pdf_path))

    # book_osis -> { page_num: ["word:H7225", ...] }
    book_pages: dict[str, dict[str, list[str]]] = defaultdict(dict)
    book_order: list[str] = []
    book_min_page: dict[str, int] = {}
    book_max_page: dict[str, int] = {}

    cur_book: str | None = None
    cur_chapter: int | None = None
    cur_verse: int | None = None

    # Track per-verse word cursor across page breaks (when a verse spans two pages!)
    verse_seen_words: dict[str, list[tuple[int, str]]] = defaultdict(list)
    # First pass: collect (page, word) per verse in exact reading order, plus book page ranges
    page_tokens: dict[int, list[tuple[str | None, str]]] = {}  # page -> [(osis_or_None, word)]
    page_book: dict[int, str] = {}

    for pno in range(doc.page_count):
        page_num = pno + 1
        page = doc[pno]
        d = page.get_text("dict")
        ptoks: list[tuple[str | None, str]] = []

        for block in d.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                if not spans:
                    continue
                first = spans[0]
                size = round(float(first.get("size", 0)), 1)
                color = int(first.get("color", 0))
                font = str(first.get("font", ""))
                line_text = "".join(s.get("text", "") for s in spans).strip()

                # Book heading
                if size >= 20.0 and "Bold" in font and color == 0x1E1A16:
                    key = line_text.upper()
                    if key in BOOK_TITLE_TO_OSIS:
                        cur_book = BOOK_TITLE_TO_OSIS[key]
                        if cur_book not in book_min_page:
                            book_order.append(cur_book)
                            book_min_page[cur_book] = page_num
                        cur_chapter = 1 if cur_book in SINGLE_CHAPTER_BOOKS else None
                        cur_verse = None
                        continue

                # Chapter heading
                if 14.0 <= size <= 16.0 and "Bold" in font and color == 0x6B2D22:
                    m = CHAPTER_RE.match(line_text)
                    if m and cur_book:
                        cur_chapter = int(m.group(1))
                        cur_verse = None
                        continue

                # Skip running header/footer (all spans <= 10pt) and section headings (13pt BoldItalic)
                max_size = max(round(float(s.get("size", 0)), 1) for s in spans)
                if max_size <= 10.0 or (12.5 <= size <= 13.2 and "BoldItalic" in font):
                    continue

                if not (cur_book and cur_chapter):
                    continue

                for s in spans:
                    ss = round(float(s.get("size", 0)), 1)
                    sc = int(s.get("color", 0))
                    sf = str(s.get("font", ""))
                    st = str(s.get("text", ""))
                    if 8.0 <= ss <= 9.0 and "Bold" in sf and sc == 0x6B5D4D and VERSE_NUM_RE.match(st.strip()):
                        cur_verse = int(st.strip())
                        continue
                    if 13.0 <= ss <= 14.0 and cur_verse:
                        osis = f"{cur_book}.{cur_chapter}.{cur_verse}"
                        for w in tokenize_english(st):
                            ptoks.append((osis, w))
                            verse_seen_words[osis].append((page_num, w))

        if cur_book and ptoks:
            page_book[page_num] = cur_book
            page_tokens[page_num] = ptoks
            book_max_page[cur_book] = max(book_max_page.get(cur_book, page_num), page_num)

    doc.close()

    # Align each verse's full word sequence once, then map back to (page, idx)
    verse_codes: dict[str, list[str]] = {}
    total_words = 0
    tagged_words = 0
    for osis, pw_list in verse_seen_words.items():
        words_only = [w for _p, w in pw_list]
        t_words = table_by_verse.get(osis, [])
        aligned = align_verse_words(words_only, t_words)
        codes = [c for _w, c in aligned]
        verse_codes[osis] = codes
        total_words += len(codes)
        tagged_words += sum(1 for c in codes if c)

    # Emit per-page token lists using per-verse cursors
    verse_cursor: dict[str, int] = defaultdict(int)
    for page_num in sorted(page_tokens.keys()):
        b = page_book[page_num]
        encoded: list[str] = []
        for osis, w in page_tokens[page_num]:
            code = ""
            if osis and osis in verse_codes:
                ci = verse_cursor[osis]
                if ci < len(verse_codes[osis]):
                    code = verse_codes[osis][ci]
                verse_cursor[osis] = ci + 1
            encoded.append(f"{w}:{code}" if code else w)
        book_pages[b][str(page_num)] = encoded

    out_dir.mkdir(parents=True, exist_ok=True)
    chunks_meta = []
    total_bytes = 0
    for b in book_order:
        chunk_file = f"{b}.json"
        chunk_path = out_dir / chunk_file
        payload = {"version": 1, "book": "BSB", "part": b, "pages": book_pages[b]}
        chunk_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        sz = chunk_path.stat().st_size
        total_bytes += sz
        chunks_meta.append({
            "id": b,
            "firstPage": book_min_page[b],
            "lastPage": book_max_page.get(b, book_min_page[b]),
            "file": chunk_file,
            "sha256": hashlib.sha256(chunk_path.read_bytes()).hexdigest(),
        })

    index_payload = {
        "version": 1,
        "book": "BSB",
        "pdfSha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
        "source": "Berean Standard Bible Translation Tables (https://bereanbible.com/bsb_tables.tsv)",
        "license": "CC0-1.0",
        "attribution": "Strong's tagging from Berean Standard Bible Translation Tables (Public Domain).",
        "chunks": chunks_meta,
    }
    (out_dir / "index.json").write_text(json.dumps(index_payload, separators=(",", ":")), encoding="utf-8")

    return {
        "books": len(chunks_meta),
        "total_words": total_words,
        "tagged_words": tagged_words,
        "coverage_pct": round(100.0 * tagged_words / max(1, total_words), 2),
        "sidecar_bytes": total_bytes,
    }


def main():
    ap = argparse.ArgumentParser(description="Build BSB Strong's sidecars and trimmed STEPBible lexicon.")
    ap.add_argument("--step-json", type=Path, default=DEFAULT_CACHE_DIR / "step.json")
    ap.add_argument("--bsb-tables", type=Path, default=None)
    args = ap.parse_args()

    lex_info = build_trimmed_lexicon(args.step_json, STRONGS_DIR / "lexicon.json")
    tsv_path = args.bsb_tables or ensure_bsb_tables()
    bsb_info = build_bsb_sidecars(REPO_ROOT / "starter" / "holy-bible-bsb.pdf", tsv_path, STRONGS_DIR / "bsb")
    print(json.dumps({"lexicon": lex_info, "bsb": bsb_info}, indent=2), flush=True)


if __name__ == "__main__":
    main()
