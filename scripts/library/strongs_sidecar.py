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


# ---------------------------------------------------------------------------
# Greek & Hebrew Strong's sidecars (OSHB, TAHOT, BYZ, TAGNT) (#28)
# ---------------------------------------------------------------------------

import csv
import unicodedata
import xml.etree.ElementTree as ET

HEBREW_OT_BOOKS = [
    ("Gen", "בראשית"), ("Exod", "שמות"), ("Lev", "ויקרא"), ("Num", "במדבר"),
    ("Deut", "דברים"), ("Josh", "יהושע"), ("Judg", "שופטים"), ("Ruth", "רות"),
    ("1Sam", "שמואל א"), ("2Sam", "שמואל ב"), ("1Kgs", "מלכים א"), ("2Kgs", "מלכים ב"),
    ("1Chr", "דברי הימים א"), ("2Chr", "דברי הימים ב"), ("Ezra", "עזרא"), ("Neh", "נחמיה"),
    ("Esth", "אסתר"), ("Job", "איוב"), ("Ps", "תהלים"), ("Prov", "משלי"),
    ("Eccl", "קהלת"), ("Song", "שיר השירים"), ("Isa", "ישעיהו"), ("Jer", "ירמיהו"),
    ("Lam", "איכה"), ("Ezek", "יחזקאל"), ("Dan", "דניאל"), ("Hos", "הושע"),
    ("Joel", "יואל"), ("Amos", "עמוס"), ("Obad", "עובדיה"), ("Jonah", "יונה"),
    ("Mic", "מיכה"), ("Nah", "נחום"), ("Hab", "חבקוק"), ("Zeph", "צפניה"),
    ("Hag", "חגי"), ("Zech", "זכריה"), ("Mal", "מלאכי"),
]

GREEK_NT_BOOKS = [
    ("Matt", "Κατὰ Ματθαῖον"), ("Mark", "Κατὰ Μᾶρκον"), ("Luke", "Κατὰ Λουκᾶν"),
    ("John", "Κατὰ Ἰωάννην"), ("Acts", "Πράξεις Ἀποστόλων"), ("Rom", "Πρὸς Ῥωμαίους"),
    ("1Cor", "Πρὸς Κορινθίους Αʹ"), ("2Cor", "Πρὸς Κορινθίους Βʹ"),
    ("Gal", "Πρὸς Γαλάτας"), ("Eph", "Πρὸς Ἐφεσίους"), ("Phil", "Πρὸς Φιλιππησίους"),
    ("Col", "Πρὸς Κολοσσαεῖς"), ("1Thess", "Πρὸς Θεσσαλονικεῖς Αʹ"),
    ("2Thess", "Πρὸς Θεσσαλονικεῖς Βʹ"), ("1Tim", "Πρὸς Τιμόθεον Αʹ"),
    ("2Tim", "Πρὸς Τιμόθεον Βʹ"), ("Titus", "Πρὸς Τίτον"), ("Phlm", "Πρὸς Φιλήμονα"),
    ("Heb", "Πρὸς Ἑβραίους"), ("Jas", "Ἰακώβου"), ("1Pet", "Πέτρου Αʹ"),
    ("2Pet", "Πέτρου Βʹ"), ("1John", "Ἰωάννου Αʹ"), ("2John", "Ἰωάννου Βʹ"),
    ("3John", "Ἰωάννου Γʹ"), ("Jude", "Ἰούδα"), ("Rev", "Ἀποκάλυψις Ἰωάννου"),
]

BYZ_CSV_TO_OSIS = {
    "MAT": "Matt", "MAR": "Mark", "LUK": "Luke", "JOH": "John", "ACT": "Acts",
    "ROM": "Rom", "1CO": "1Cor", "2CO": "2Cor", "GAL": "Gal", "EPH": "Eph",
    "PHP": "Phil", "COL": "Col", "1TH": "1Thess", "2TH": "2Thess", "1TI": "1Tim",
    "2TI": "2Tim", "TIT": "Titus", "PHM": "Phlm", "HEB": "Heb", "JAM": "Jas",
    "1PE": "1Pet", "2PE": "2Pet", "1JO": "1John", "2JO": "2John", "3JO": "3John",
    "JUD": "Jude", "REV": "Rev",
}

HEBREW_LETTER_RE = re.compile(r"[\u05d0-\u05ea]+")
GREEK_WORD_RE = re.compile(r"[\u0370-\u03ff\u1f00-\u1fff]+")


def fold_greek(text: str) -> str:
    """Fold polytonic Greek to lowercase monotonic base letters with final sigma -> sigma, matching js/text.js fold()."""
    if not text:
        return ""
    out = []
    for ch in unicodedata.normalize("NFKD", text).lower():
        if unicodedata.category(ch).startswith("M"):
            continue
        if ch == "ς":
            ch = "σ"
        if "\u0370" <= ch <= "\u03ff":
            out.append(ch)
    return "".join(out)


def tokenize_greek(text: str) -> list[str]:
    out = []
    for m in GREEK_WORD_RE.finditer(text or ""):
        w = fold_greek(m.group(0))
        if w:
            out.append(w)
    return out


def fold_hebrew(text: str) -> str:
    """Strip vowel points, cantillation, maqqef, and punctuation, keeping Hebrew base consonants."""
    if not text:
        return ""
    return "".join(ch for ch in text if "\u05d0" <= ch <= "\u05ea")


def _hebrew_title_key(text: str) -> str:
    """Order-independent key for Hebrew book headings (tolerates visual word reordering)."""
    parts = [fold_hebrew(tok) for tok in (text or "").split()]
    parts = [p for p in parts if p]
    return " ".join(sorted(parts))


HEBREW_TITLE_TO_OSIS = {_hebrew_title_key(title): osis for osis, title in HEBREW_OT_BOOKS}
GREEK_TITLE_TO_OSIS = {fold_greek(title): osis for osis, title in GREEK_NT_BOOKS}


def parse_byz_csv_dir(csv_dir: Path) -> dict[str, list[tuple[str, str]]]:
    """Parse Robinson-Pierpont Byzantine Majority Text Strong's CSVs into {osis: [(folded_greek, G####), ...]}."""
    by_verse: dict[str, list[tuple[str, str]]] = {}
    for code, osis_book in BYZ_CSV_TO_OSIS.items():
        p = csv_dir / f"{code}.csv"
        if not p.exists():
            continue
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                ch = int(row["chapter"])
                vs = int(row["verse"])
                raw = row["text"] or ""
                # Strip variant blocks like "| ... |" or keep primary reading before first "|"
                # Format: word num {morph} ...
                tokens = raw.split()
                words: list[tuple[str, str]] = []
                i = 0
                n = len(tokens)
                in_alt = False
                while i < n:
                    tok = tokens[i]
                    if tok == "|":
                        in_alt = not in_alt
                        i += 1
                        continue
                    if in_alt:
                        i += 1
                        continue
                    if tok.startswith("{") or tok.isdigit():
                        i += 1
                        continue
                    gw = fold_greek(tok)
                    if not gw:
                        i += 1
                        continue
                    # Look ahead for first Strong's integer before next Greek word
                    sc = ""
                    j = i + 1
                    while j < n:
                        nt = tokens[j]
                        if nt == "|":
                            break
                        if nt.startswith("{"):
                            j += 1
                            continue
                        if nt.isdigit():
                            if not sc:
                                sc = f"G{int(nt)}"
                            j += 1
                            continue
                        break
                    words.append((gw, sc))
                    i = j
                by_verse[f"{osis_book}.{ch}.{vs}"] = words
    return by_verse


def parse_step_canon_words(canon_dir: Path, books: list[tuple[str, str]], is_greek: bool) -> dict[str, list[tuple[str, str]]]:
    """Parse STEPBible TAHOT or TAGNT bundled canon JSONs (words arrays) into {osis: [(folded, code), ...]}."""
    by_verse: dict[str, list[tuple[str, str]]] = {}
    for osis_book, _title in books:
        p = canon_dir / f"{osis_book}.json"
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        words_chapters = data.get("words") or []
        for ch_idx, ch_verses in enumerate(words_chapters, start=1):
            if not ch_verses:
                continue
            for v_idx, v_words in enumerate(ch_verses, start=1):
                if not v_words:
                    continue
                out: list[tuple[str, str]] = []
                for item in v_words:
                    if not item:
                        continue
                    w_raw = str(item[0])
                    s_raw = str(item[1]) if len(item) > 1 else ""
                    sc = base_strongs(s_raw)
                    if is_greek:
                        for fw in tokenize_greek(w_raw):
                            out.append((fw, sc))
                    else:
                        fw = fold_hebrew(w_raw)
                        if fw:
                            out.append((fw, sc))
                by_verse[f"{osis_book}.{ch_idx}.{v_idx}"] = out
    return by_verse


def parse_morphhb_dir(wlc_dir: Path) -> dict[str, list[tuple[str, str]]]:
    """Parse Open Scriptures Hebrew Bible (morphhb) wlc/*.xml into {osis: [(folded_hebrew, H####), ...]}."""
    ns = {"o": "http://www.bibletechnologies.net/2003/OSIS/namespace"}
    by_verse: dict[str, list[tuple[str, str]]] = {}
    for osis_book, _title in HEBREW_OT_BOOKS:
        p = wlc_dir / f"{osis_book}.xml"
        if not p.exists():
            continue
        tree = ET.parse(p)
        root = tree.getroot()
        for verse_el in root.findall(".//o:verse", ns):
            osis = verse_el.attrib.get("osisID", "")
            if not osis:
                continue
            words: list[tuple[str, str]] = []

            def walk(el):
                for ch in el:
                    tag = ch.tag.split("}")[-1]
                    if tag == "note":
                        # Inside ketiv/qere notes, prefer x-qere readings if present
                        qere = ch.find(".//o:rdg[@type='x-qere']", ns)
                        if qere is not None:
                            walk(qere)
                        continue
                    if tag == "w":
                        # Skip ketiv words when a sibling qere exists? Actually OSHB PDF prints ketiv/qere;
                        # keeping standard <w> tokens aligns closely with OSHB text.
                        txt = "".join(ch.itertext())
                        fw = fold_hebrew(txt)
                        lemma = ch.attrib.get("lemma", "")
                        nums = re.findall(r"\d+", lemma)
                        sc = f"H{int(nums[-1])}" if nums else ""
                        if fw:
                            words.append((fw, sc))
                    elif tag in ("rdg", "q", "seg"):
                        if tag == "rdg" and ch.attrib.get("type") == "x-ketiv":
                            continue
                        walk(ch)

            walk(verse_el)
            by_verse[osis] = words
    return by_verse


def _write_sidecar_bundle(
    book_code: str,
    script: str,
    pdf_path: Path,
    out_dir: Path,
    book_order: list[str],
    book_pages: dict[str, dict[str, list[str]]],
    book_min_page: dict[str, int],
    book_max_page: dict[str, int],
    source: str,
    license_id: str,
    attribution: str,
    short_attribution: str,
    total_words: int,
    tagged_words: int,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    chunks_meta = []
    total_bytes = 0
    for b in book_order:
        chunk_file = f"{b}.json"
        chunk_path = out_dir / chunk_file
        payload = {"version": 1, "book": book_code, "part": b, "pages": book_pages[b]}
        chunk_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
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
        "book": book_code,
        "script": script,
        "pdfSha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
        "source": source,
        "license": license_id,
        "attribution": attribution,
        "shortAttribution": short_attribution,
        "chunks": chunks_meta,
    }
    (out_dir / "index.json").write_text(
        json.dumps(index_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    return {
        "books": len(chunks_meta),
        "total_words": total_words,
        "tagged_words": tagged_words,
        "coverage_pct": round(100.0 * tagged_words / max(1, total_words), 2),
        "sidecar_bytes": total_bytes,
    }


def build_greek_sidecars(
    book_code: str,
    pdf_path: Path,
    source_by_verse: dict[str, list[tuple[str, str]]],
    out_dir: Path,
    source: str,
    license_id: str,
    attribution: str,
    short_attribution: str,
) -> dict:
    """Scan a Greek NT PDF (BYZ or TAGNT) and emit per-book Strong's sidecar chunks + index.json."""
    import pymupdf

    doc = pymupdf.open(str(pdf_path))
    book_pages: dict[str, dict[str, list[str]]] = defaultdict(dict)
    book_order: list[str] = []
    book_min_page: dict[str, int] = {}
    book_max_page: dict[str, int] = {}

    cur_book: str | None = None
    cur_chapter: int | None = None
    cur_verse: int | None = None

    verse_seen_words: dict[str, list[tuple[int, str]]] = defaultdict(list)
    page_tokens: dict[int, list[tuple[str | None, str]]] = {}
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
                line_text = "".join(s.get("text", "") for s in spans).strip()

                # Book heading (19pt #6b2d22)
                if size >= 17.0 and color == 0x6B2D22:
                    key = fold_greek(line_text)
                    if key in GREEK_TITLE_TO_OSIS:
                        cur_book = GREEK_TITLE_TO_OSIS[key]
                        if cur_book not in book_min_page:
                            book_order.append(cur_book)
                            book_min_page[cur_book] = page_num
                        cur_chapter = 1 if cur_book in SINGLE_CHAPTER_BOOKS else None
                        cur_verse = None
                        continue

                # Chapter heading (13.5pt #6b2d22, e.g. "Κατὰ Ματθαῖον 1")
                if 12.0 <= size <= 15.0 and color == 0x6B2D22:
                    m = re.search(r"(\d+)\s*$", line_text)
                    if m and cur_book:
                        cur_chapter = int(m.group(1))
                        cur_verse = None
                        continue

                # Skip running header/footer (<= 9.5pt) and English book subtitle (10.5pt Italic #5e5347)
                max_size = max(round(float(s.get("size", 0)), 1) for s in spans)
                if max_size <= 11.0:
                    continue

                if not (cur_book and cur_chapter):
                    continue

                for s in spans:
                    ss = round(float(s.get("size", 0)), 1)
                    sc = int(s.get("color", 0))
                    st = str(s.get("text", ""))
                    if 7.5 <= ss <= 9.5 and sc == 0x6B5D4D and VERSE_NUM_RE.match(st.strip()):
                        cur_verse = int(st.strip())
                        continue
                    if ss >= 12.0 and sc == 0x1E1A16 and cur_verse:
                        osis = f"{cur_book}.{cur_chapter}.{cur_verse}"
                        for w in tokenize_greek(st):
                            ptoks.append((osis, w))
                            verse_seen_words[osis].append((page_num, w))

        if cur_book and ptoks:
            page_book[page_num] = cur_book
            page_tokens[page_num] = ptoks
            book_max_page[cur_book] = max(book_max_page.get(cur_book, page_num), page_num)

    doc.close()

    verse_codes: dict[str, list[str]] = {}
    total_words = 0
    tagged_words = 0
    for osis, pw_list in verse_seen_words.items():
        words_only = [w for _p, w in pw_list]
        t_words = source_by_verse.get(osis, [])
        aligned = align_verse_words(words_only, t_words)
        codes = [c for _w, c in aligned]
        verse_codes[osis] = codes
        total_words += len(codes)
        tagged_words += sum(1 for c in codes if c)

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

    return _write_sidecar_bundle(
        book_code=book_code,
        script="Grek",
        pdf_path=pdf_path,
        out_dir=out_dir,
        book_order=book_order,
        book_pages=book_pages,
        book_min_page=book_min_page,
        book_max_page=book_max_page,
        source=source,
        license_id=license_id,
        attribution=attribution,
        short_attribution=short_attribution,
        total_words=total_words,
        tagged_words=tagged_words,
    )


def build_hebrew_sidecars(
    book_code: str,
    pdf_path: Path,
    source_by_verse: dict[str, list[tuple[str, str]]],
    out_dir: Path,
    source: str,
    license_id: str,
    attribution: str,
    short_attribution: str,
) -> dict:
    """Scan a Hebrew OT PDF (OSHB or TAHOT) in true RTL reading order and emit per-book Strong's sidecars."""
    import pymupdf

    doc = pymupdf.open(str(pdf_path))
    book_pages: dict[str, dict[str, list[str]]] = defaultdict(dict)
    book_order: list[str] = []
    book_min_page: dict[str, int] = {}
    book_max_page: dict[str, int] = {}

    cur_book: str | None = None
    cur_chapter: int | None = None
    cur_verse: int | None = None

    # Track per-verse consonant counts on each page in reading order:
    # verse_page_chars[osis] = list of (page_num, hebrew_consonant_count)
    verse_page_chars: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    page_verses_order: dict[int, list[str]] = defaultdict(list)
    page_book: dict[int, str] = {}

    for pno in range(doc.page_count):
        page_num = pno + 1
        page = doc[pno]
        d = page.get_text("dict")

        # Collect all text spans with their visual coordinates
        raw_spans: list[tuple[float, float, float, float, float, int, str]] = []
        for block in d.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for s in line.get("spans", []):
                    txt = str(s.get("text", ""))
                    if not txt.strip():
                        continue
                    x0, y0, x1, y1 = s["bbox"]
                    raw_spans.append((y0, y1, x0, x1, round(float(s.get("size", 0)), 1), int(s.get("color", 0)), txt))

        if not raw_spans:
            continue

        # Group spans into visual lines by vertical midpoint (within 6pt), sorted top-to-bottom
        raw_spans.sort(key=lambda sp: (sp[0] + sp[1]) / 2.0)
        vis_lines: list[list[tuple[float, float, float, float, float, int, str]]] = []
        for sp in raw_spans:
            ymid = (sp[0] + sp[1]) / 2.0
            if vis_lines and abs(ymid - (vis_lines[-1][0][0] + vis_lines[-1][0][1]) / 2.0) <= 6.5:
                vis_lines[-1].append(sp)
            else:
                vis_lines.append([sp])

        page_has_body = False
        for vline in vis_lines:
            # Sort spans within each line right-to-left (descending x1) for true RTL reading order
            vline.sort(key=lambda sp: -sp[3])
            max_sz = max(sp[4] for sp in vline)
            if max_sz <= 10.0:
                continue  # running header / footer

            # Check if entire line is an accent heading (#6b2d22)
            if all(sp[5] == 0x6B2D22 for sp in vline):
                line_text = " ".join(sp[6].strip() for sp in vline).strip()
                if max_sz >= 17.5:
                    key = _hebrew_title_key(line_text)
                    if key in HEBREW_TITLE_TO_OSIS:
                        cur_book = HEBREW_TITLE_TO_OSIS[key]
                        if cur_book not in book_min_page:
                            book_order.append(cur_book)
                            book_min_page[cur_book] = page_num
                        cur_chapter = 1 if cur_book in SINGLE_CHAPTER_BOOKS else None
                        cur_verse = None
                        continue
                if 12.0 <= max_sz <= 16.5 and cur_book:
                    m = re.search(r"(\d+)", line_text)
                    if m:
                        cur_chapter = int(m.group(1))
                        cur_verse = None
                        continue

            if not (cur_book and cur_chapter):
                continue

            for _y0, _y1, _x0, _x1, ss, sc, st in vline:
                if 7.0 <= ss <= 10.0 and sc == 0x6B5D4D and VERSE_NUM_RE.match(st.strip()):
                    cur_verse = int(st.strip())
                    osis = f"{cur_book}.{cur_chapter}.{cur_verse}"
                    if osis not in page_verses_order[page_num]:
                        page_verses_order[page_num].append(osis)
                    page_has_body = True
                    continue
                if ss >= 12.0 and sc == 0x1E1A16 and cur_verse:
                    osis = f"{cur_book}.{cur_chapter}.{cur_verse}"
                    n_heb = len(fold_hebrew(st))
                    if n_heb > 0:
                        if osis not in page_verses_order[page_num]:
                            page_verses_order[page_num].append(osis)
                        verse_page_chars[osis][page_num] += n_heb
                        page_has_body = True

        if cur_book and page_has_body:
            page_book[page_num] = cur_book
            book_max_page[cur_book] = max(book_max_page.get(cur_book, page_num), page_num)

    doc.close()

    # Distribute each verse's tagged source words across its page(s) using exact Hebrew consonant budgets
    verse_page_tokens: dict[tuple[str, int], list[str]] = defaultdict(list)
    total_words = 0
    tagged_words = 0

    for osis, page_counts in verse_page_chars.items():
        src_words = source_by_verse.get(osis, [])
        if not src_words:
            continue
        pages_sorted = sorted(page_counts.keys())
        total_words += len(src_words)
        tagged_words += sum(1 for _w, c in src_words if c)
        if len(pages_sorted) == 1:
            p = pages_sorted[0]
            verse_page_tokens[(osis, p)] = [f"{w}:{c}" if c else w for w, c in src_words]
        else:
            # Split across page break proportionally to observed Hebrew consonant counts
            total_src_chars = sum(len(w) for w, _c in src_words)
            total_pdf_chars = sum(page_counts.values())
            scale = total_src_chars / max(1, total_pdf_chars)
            idx = 0
            for pi, p in enumerate(pages_sorted):
                if pi == len(pages_sorted) - 1:
                    chunk = src_words[idx:]
                else:
                    budget = page_counts[p] * scale
                    acc = 0
                    start = idx
                    while idx < len(src_words) and (acc + len(src_words[idx][0]) * 0.5 <= budget or idx == start):
                        acc += len(src_words[idx][0])
                        idx += 1
                    chunk = src_words[start:idx]
                verse_page_tokens[(osis, p)] = [f"{w}:{c}" if c else w for w, c in chunk]

    for page_num in sorted(page_book.keys()):
        b = page_book[page_num]
        encoded: list[str] = []
        for osis in page_verses_order[page_num]:
            encoded.extend(verse_page_tokens.get((osis, page_num), []))
        if encoded:
            book_pages[b][str(page_num)] = encoded

    return _write_sidecar_bundle(
        book_code=book_code,
        script="Hebr",
        pdf_path=pdf_path,
        out_dir=out_dir,
        book_order=book_order,
        book_pages=book_pages,
        book_min_page=book_min_page,
        book_max_page=book_max_page,
        source=source,
        license_id=license_id,
        attribution=attribution,
        short_attribution=short_attribution,
        total_words=total_words,
        tagged_words=tagged_words,
    )


def main():
    ap = argparse.ArgumentParser(description="Build Strong's sidecars (BSB, OSHB, TAHOT, BYZ, TAGNT) and trimmed STEPBible lexicon.")
    ap.add_argument("--step-json", type=Path, default=DEFAULT_CACHE_DIR / "step.json")
    ap.add_argument("--bsb-tables", type=Path, default=None)
    ap.add_argument("--morphhb", type=Path, default=Path("/workspace/se25-src/morphhb/wlc"))
    ap.add_argument("--byz-csv", type=Path, default=Path("/workspace/se25-src/byzantine-majority-text/editions/rp2018-2023/csv/strongs/with-parsing"))
    ap.add_argument("--canon-dir", type=Path, default=Path("/workspace/study-engine-merge/public/canon"))
    ap.add_argument("--only", type=str, default="bsb,oshb,tahot,byz,tagnt", help="Comma-separated list of targets: lexicon,bsb,oshb,tahot,byz,tagnt")
    args = ap.parse_args()

    targets = {t.strip().lower() for t in args.only.split(",") if t.strip()}
    report = {}

    if "lexicon" in targets or not (STRONGS_DIR / "lexicon.json").exists():
        report["lexicon"] = build_trimmed_lexicon(args.step_json, STRONGS_DIR / "lexicon.json")

    if "bsb" in targets:
        tsv_path = args.bsb_tables or ensure_bsb_tables()
        report["bsb"] = build_bsb_sidecars(REPO_ROOT / "starter" / "holy-bible-bsb.pdf", tsv_path, STRONGS_DIR / "bsb")

    if "oshb" in targets:
        src = parse_morphhb_dir(args.morphhb)
        report["oshb"] = build_hebrew_sidecars(
            book_code="OSHB",
            pdf_path=REPO_ROOT / "library" / "pdfs" / "hebrew-ot-wlc.pdf",
            source_by_verse=src,
            out_dir=STRONGS_DIR / "oshb",
            source="Open Scriptures Hebrew Bible (morphhb, https://github.com/openscriptures/morphhb)",
            license_id="CC-BY-4.0",
            attribution="Strong's tagging from Open Scriptures Hebrew Bible (OSHB/morphhb, CC BY 4.0).",
            short_attribution="OSHB (CC BY 4.0)",
        )

    if "tahot" in targets:
        src = parse_step_canon_words(args.canon_dir / "TAHOT", HEBREW_OT_BOOKS, is_greek=False)
        report["tahot"] = build_hebrew_sidecars(
            book_code="TAHOT",
            pdf_path=REPO_ROOT / "library" / "pdfs" / "hebrew-ot-tahot.pdf",
            source_by_verse=src,
            out_dir=STRONGS_DIR / "tahot",
            source="STEPBible TAHOT (https://github.com/STEPBible/STEPBible-Data)",
            license_id="CC-BY-4.0",
            attribution="Strong's tagging from STEPBible TAHOT (stepbible.org, Tyndale House, Cambridge, CC BY 4.0).",
            short_attribution="STEPBible TAHOT (CC BY 4.0)",
        )

    if "byz" in targets:
        src = parse_byz_csv_dir(args.byz_csv)
        report["byz"] = build_greek_sidecars(
            book_code="BYZ",
            pdf_path=REPO_ROOT / "library" / "pdfs" / "greek-nt-byz.pdf",
            source_by_verse=src,
            out_dir=STRONGS_DIR / "byz",
            source="Robinson-Pierpont Byzantine Majority Text (https://github.com/byztxt/byzantine-majority-text)",
            license_id="public-domain",
            attribution="Strong's tagging from Robinson-Pierpont Byzantine Textform (Public Domain).",
            short_attribution="Robinson-Pierpont BYZ (PD)",
        )

    if "tagnt" in targets:
        src = parse_step_canon_words(args.canon_dir / "TAGNT", GREEK_NT_BOOKS, is_greek=True)
        report["tagnt"] = build_greek_sidecars(
            book_code="TAGNT",
            pdf_path=REPO_ROOT / "library" / "pdfs" / "greek-nt-tagnt.pdf",
            source_by_verse=src,
            out_dir=STRONGS_DIR / "tagnt",
            source="STEPBible TAGNT (https://github.com/STEPBible/STEPBible-Data)",
            license_id="CC-BY-4.0",
            attribution="Strong's tagging from STEPBible TAGNT (stepbible.org, Tyndale House, Cambridge, CC BY 4.0).",
            short_attribution="STEPBible TAGNT (CC BY 4.0)",
        )

    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
