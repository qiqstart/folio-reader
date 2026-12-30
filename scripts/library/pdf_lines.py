"""
Line-level reading of generated PDFs for the layout tests (qiqstart/folio-reader#18).

Groups glyphs by baseline, so superscript verse numbers stay on the line of the
text they belong to, and puts each line in reading order (right to left for
Hebrew and Arabic). Needs PyMuPDF.
"""

from __future__ import annotations

import unicodedata

# Closing punctuation must not start a line.
CLOSING = set(
    ".,;:!?’”)]…"  # Latin
    "—–"  # dashes
    "،؛؟"  # Arabic comma, semicolon, question mark
    "׃"  # Hebrew sof pasuq
    "··;"  # Greek ano teleia / middle dot, Greek question mark
    "。，、；：！？」』）》〉】"  # Chinese
)
# Maqaf joins two words; a line should not start with it either.
MAQAF = "־"
# Opening quotes and brackets must not end a line.
OPENING = set("“‘([¡¿«「『（《〈【»".replace("»", "")) | set("«")


def _is_mark(ch: str) -> bool:
    return unicodedata.category(ch).startswith("M") or ch in "͏‍‌⁠"


def page_lines(page, skip_header_footer: bool = True) -> list[dict]:
    """Return lines as dicts {y, size, chars:[{c,x0,size}]}, in page order."""
    chars = []
    for block in page.get_text("rawdict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block["lines"]:
            for span in line["spans"]:
                for ch in span["chars"]:
                    if ch["c"].strip() and ch["c"] != "⁠":
                        chars.append({"c": ch["c"], "x0": ch["origin"][0], "x1": ch["bbox"][2],
                                      "y": ch["origin"][1], "top": ch["bbox"][1], "size": span["size"]})
    # Cluster glyphs into visual lines by baseline. Glyphs of one line can have
    # slightly different baselines (Arabic marks, superscript verse numbers), so a
    # glyph joins the nearest cluster within 0.6 em; lines are about 1.4 em apart.
    rows: list[dict] = []
    for c in sorted(chars, key=lambda c: c["y"]):
        best = None
        for r in rows[-4:]:
            dy = abs(c["y"] - r["ymax"])
            if dy <= 0.6 * max(r["size"], c["size"]) and (best is None or dy < best[0]):
                best = (dy, r)
        if best is None:
            rows.append({"y": c["y"], "ymax": c["y"], "size": c["size"], "chars": [c]})
        else:
            r = best[1]
            r["chars"].append(c)
            r["ymax"] = max(r["ymax"], c["y"])
            if c["size"] > r["size"]:
                r["size"] = c["size"]
    for r in rows:
        big = [c["y"] for c in r["chars"] if c["size"] >= 0.8 * r["size"]]
        r["y"] = max(big) if big else r["y"]
    rows.sort(key=lambda r: r["y"])
    if skip_header_footer:
        H = page.rect.height
        rows = [r for r in rows if 45 < r["y"] < H - 36]
    return rows


def line_text(row: dict, rtl: bool) -> str:
    cs = sorted(row["chars"], key=lambda c: c["x0"], reverse=rtl)
    return "".join(c["c"] for c in cs)


def ordered(row: dict, rtl: bool) -> list[dict]:
    return sorted(row["chars"], key=lambda c: c["x0"], reverse=rtl)


def line_problems(row: dict, rtl: bool) -> list[str]:
    """Problems on one line: 'start', 'end', 'verse'."""
    seq = ordered(row, rtl)
    out = []
    k = 0
    while k < len(seq) and _is_mark(seq[k]["c"]):
        k += 1
    if k < len(seq) and (seq[k]["c"] in CLOSING or seq[k]["c"] == MAQAF):
        out.append("start")
    j = len(seq) - 1
    while j >= 0 and _is_mark(seq[j]["c"]):
        j -= 1
    if j >= 0 and seq[j]["c"] in OPENING:
        out.append("end")
    body = max(c["size"] for c in seq)
    jj = len(seq) - 1
    n = 0
    while jj >= 0 and seq[jj]["c"].isdigit() and seq[jj]["size"] < 0.8 * body:
        jj -= 1
        n += 1
    if n and jj >= 0:
        out.append("verse")
    return out


def scan_punctuation(path, rtl: bool, first_page: int = 2) -> dict:
    """Scan pages from first_page (skipping the cover) and collect problems."""
    import pymupdf

    doc = pymupdf.open(str(path))
    found = {"start": [], "end": [], "verse": []}
    for i in range(first_page - 1, doc.page_count):
        for row in page_lines(doc[i]):
            for kind in line_problems(row, rtl):
                found[kind].append((i + 1, line_text(row, rtl)[:60]))
    doc.close()
    return found


def _letters(s: str) -> str:
    # NFKC turns Arabic presentation forms into letters; marks and vowel points are dropped,
    # and the letters are sorted because extracted right-to-left text can be in visual order.
    s = unicodedata.normalize("NFKC", s)
    s = "".join(ch for ch in s if not unicodedata.category(ch).startswith("M"))
    return "".join(sorted(ch for ch in s.upper() if ch.isalnum()))


def book_start_problems(path, min_heading_size: float = 18.0) -> tuple[int, list]:
    """Each book entry in the outline should be the first line of its page, set as a
    book heading (at least min_heading_size pt). Comparing sizes rather than text
    avoids problems with right-to-left extraction and uppercase titles.

    Book entries are outline level 2 when the outline has testaments, otherwise
    level 1; chapter and Psalm entries end in a number and are left out.
    Returns (number of books checked, list of problems).
    """
    import pymupdf

    doc = pymupdf.open(str(path))
    toc = doc.get_toc()

    def is_chapter(t: str) -> bool:
        return t.strip().split()[-1].isdigit()

    level2 = [(t, p) for lvl, t, p in toc if lvl == 2]
    if level2 and not all(is_chapter(t) for t, _ in level2):
        books = level2  # testaments (level 1) > books
    else:
        books = [(t, p) for lvl, t, p in toc if lvl == 1]  # books > chapters
    books = [(t, p) for t, p in books if not is_chapter(t)]
    problems = []
    for title, p in books:
        rows = page_lines(doc[p - 1])
        if not rows:
            problems.append((title, p, "empty page"))
            continue
        first = rows[0]
        if first["size"] < min_heading_size or first["y"] > 130:
            problems.append((title, p, f"{line_text(first, False)[:40]!r} {first['size']:.1f} pt"))
    doc.close()
    return len(books), problems


# --- Glyph sources that keep characters PyMuPDF's rawdict drops (Chrome RTL PDFs) ---

import re

# In RTL, brackets are drawn mirrored, so the extracted character "]" at the
# right-hand start of a line is an opening bracket, and "[" at the left-hand end is a closing one.
_MIRROR = {"[": "]", "]": "[", "(": ")", ")": "(", "{": "}", "}": "{"}


def _tounicode(doc, xref):
    obj = doc.xref_object(xref)
    m = re.search(r"/ToUnicode (\d+) 0 R", obj)
    mp = {}
    if not m:
        return mp
    s = doc.xref_stream(int(m.group(1))).decode("latin1")
    for blk in re.finditer(r"beginbfchar(.*?)endbfchar", s, re.S):
        for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk.group(1)):
            mp[int(a, 16)] = bytes.fromhex(b).decode("utf-16-be", "replace")
    for blk in re.finditer(r"beginbfrange(.*?)endbfrange", s, re.S):
        for a, b, c in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk.group(1)):
            a, b = int(a, 16), int(b, 16)
            base = bytes.fromhex(c).decode("utf-16-be", "replace")
            for k in range(a, b + 1):
                mp[k] = base[:-1] + chr(ord(base[-1]) + k - a) if base else ""
    return mp


def trace_glyphs(doc, page) -> tuple[list[dict], int]:
    """Glyphs from page.get_texttrace(), with unmapped characters recovered from ToUnicode.
    Returns (glyphs, number still unknown). Each glyph: c, x0, y, size."""
    fonts = {}
    for f in page.get_fonts(full=True):
        fonts[f[3].split("+")[-1]] = _tounicode(doc, f[0])
    out = []
    unknown = 0
    for s in page.get_texttrace():
        mp = fonts.get(s["font"], {})
        for ch in s["chars"]:
            u = ch[0]
            c = chr(u) if u > 0 and u != 0xFFFD else mp.get(ch[1], "")
            if not c or "\x00" in c:
                unknown += 1
                c = "\ufffd"
            out.append({"c": c, "x0": ch[3][0], "y": ch[3][1], "size": s["size"]})
    return out, unknown


_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)"
_TOK = re.compile(
    r"/Span\s*<<\s*/ActualText\s*<([0-9A-Fa-f]*)>\s*>>\s*BDC"
    r"|(" + _NUM + r")\s+(" + _NUM + r")\s+Td"
    r"|(" + _NUM + r")\s+(" + _NUM + r")\s+TD"
    r"|(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")\s+Tm"
    r"|<([0-9A-Fa-f]+)>\s*Tj"
    r"|\[([^\]]*)\]\s*TJ"
    r"|/(F\d+)\s+(" + _NUM + r")\s+Tf"
    r"|(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")\s+cm"
    r"|\bq\b|\bQ\b|\bBT\b|\bQ\b|\bEMC\b"
)


def _mul(m, n):
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = n
    return (a * a2 + b * c2, a * b2 + b * d2, c * a2 + d * c2, c * b2 + d * d2, e * a2 + f * c2 + e2, e * b2 + f * d2 + f2)


def _trace_with_gid(doc, page) -> list[dict]:
    fonts = {}
    for f in page.get_fonts(full=True):
        fonts[f[3].split("+")[-1]] = _tounicode(doc, f[0])
    out = []
    for sp in page.get_texttrace():
        mp = fonts.get(sp["font"], {})
        for ch in sp["chars"]:
            u = ch[0]
            c = chr(u) if u > 0 and u != 0xFFFD else mp.get(ch[1], "")
            out.append({"c": c, "x0": ch[3][0], "gid": ch[1]})
    return out


def content_pieces(page) -> list[dict]:
    """Text pieces from the page content stream, using each span's ActualText (logical
    characters) where Chrome wrote one. Used for Arabic, whose ToUnicode maps many
    glyphs to U+0000. Pieces outside any ActualText span are kept as raw glyph codes
    and matched to texttrace glyphs by position."""
    c = page.read_contents().decode("latin1")
    out = []
    stack = []
    ctm = (1, 0, 0, 1, 0, 0)
    gs = []
    tm = (1, 0, 0, 1, 0, 0)
    tlm = tm
    font = None
    size = 1.0
    for m in _TOK.finditer(c):
        t = m.group(0)
        if m.group(1) is not None:
            stack.append({"t": bytes.fromhex(m.group(1)).decode("utf-16-be").lstrip("\ufeff"), "pos": None, "size": size})
        elif m.group(2) is not None or m.group(4) is not None:
            dx, dy = (float(m.group(2)), float(m.group(3))) if m.group(2) is not None else (float(m.group(4)), float(m.group(5)))
            tlm = _mul((1, 0, 0, 1, dx, dy), tlm)
            tm = tlm
        elif m.group(6) is not None:
            tlm = tuple(float(m.group(k)) for k in range(6, 12))
            tm = tlm
        elif m.group(12) is not None or m.group(13) is not None:
            px, py = _apply(ctm, *_apply(tm, 0, 0))
            if stack:
                if stack[-1]["pos"] is None:
                    stack[-1]["pos"] = (px, py)
            else:
                codes = m.group(12) if m.group(12) is not None else " ".join(re.findall(r"<([0-9A-Fa-f]+)>", m.group(13)))
                out.append({"t": None, "codes": codes, "pos": (px, py), "size": size * abs(tm[0]) * abs(ctm[0])})
        elif m.group(14) is not None:
            font = m.group(14)
            size = float(m.group(15))
        elif m.group(16) is not None:
            ctm = _mul(tuple(float(m.group(k)) for k in range(16, 22)), ctm)
        elif t == "q":
            gs.append(ctm)
        elif t == "Q":
            if gs:
                ctm = gs.pop()
        elif t == "BT":
            tm = tlm = (1, 0, 0, 1, 0, 0)
        elif t == "EMC":
            if stack:
                s = stack.pop()
                if s["pos"] is not None:
                    out.append(s)
    return out


def _apply(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def content_glyphs(doc, page) -> list[dict]:
    """One item per content piece, with logical text and top-left page coordinates."""
    H = page.rect.height
    pieces = content_pieces(page)
    tg = _trace_with_gid(doc, page)
    items = []
    for s in pieces:
        x, y = s["pos"]
        yy = H - y
        if s["t"] is not None:
            items.append({"c": s["t"], "x0": x, "y": yy, "size": 14.5, "piece": True})
        else:
            txt = ""
            for code in s["codes"].split():
                gid = int(code, 16)
                best = None
                for g in tg:
                    if g["gid"] == gid and abs(g["x0"] - x) < 2.5:
                        best = g
                        break
                if best is None:
                    for g in tg:
                        if g["gid"] == gid:
                            best = g
                            break
                txt += best["c"] if best and best["c"] != "\ufffd" else ""
            size = s["size"] / 0.75 if s["size"] else 10
            items.append({"c": txt, "x0": x, "y": yy, "size": size, "raw": True, "piece": True})
    return items


def _cluster(chars: list[dict], gap: float | None = None) -> list[dict]:
    rows: list[dict] = []
    for c in sorted(chars, key=lambda c: c["y"]):
        if gap is not None:
            if rows and abs(c["y"] - rows[-1]["ymax"]) < gap:
                rows[-1]["chars"].append(c)
                rows[-1]["ymax"] = max(rows[-1]["ymax"], c["y"])
            else:
                rows.append({"y": c["y"], "ymax": c["y"], "size": c["size"], "chars": [c]})
            continue
        best = None
        for r in rows[-6:]:
            dy = abs(c["y"] - r["y"])
            if dy <= 0.6 * max(r["size"], c["size"]) and (best is None or dy < best[0]):
                best = (dy, r)
        if best is None:
            rows.append({"y": c["y"], "size": c["size"], "chars": [c]})
        else:
            r = best[1]
            r["chars"].append(c)
            if c["size"] > r["size"]:
                r["size"] = c["size"]
                r["y"] = c["y"]
    rows.sort(key=lambda r: r["y"])
    return rows


def layout_lines(doc, page, mode: str) -> list[dict]:
    """Lines for punctuation checks. mode: 'trace' (texttrace glyphs) or 'content' (ActualText pieces)."""
    H = page.rect.height
    if mode == "content":
        chars = [g for g in content_glyphs(doc, page) if g["c"].strip() and g["c"] != "\u2060"]
        rows = _cluster(chars, gap=8)
    else:
        chars, _ = trace_glyphs(doc, page)
        chars = [g for g in chars if g["c"].strip() and g["c"] != "\u2060"]
        rows = _cluster(chars)
    return [r for r in rows if 45 < r["y"] < H - 36]


def piece_problems(row: dict, rtl: bool) -> list[str]:
    """Problems on a line made of glyphs or pieces: 'start', 'end', 'verse'."""
    seq = sorted(row["chars"], key=lambda c: c["x0"], reverse=rtl)
    chars = []
    for it in seq:
        for ch in it["c"]:
            chars.append((ch, it))
    out = []

    def mirror(c):
        return _MIRROR.get(c, c) if rtl else c

    k = 0
    while k < len(chars) and (_is_mark(chars[k][0]) or chars[k][0].isspace()):
        k += 1
    if k < len(chars):
        c = mirror(chars[k][0])
        if c in CLOSING or c == MAQAF:
            # A Chinese heading or poetry line may itself begin with an em dash
            # ("—亚兰"); that dash belongs to the text that follows it.
            rest = "".join(ch for ch, _ in chars[k + 1:]).strip()
            source_dash = c == "—" and not rtl and rest and "\u4e00" <= rest[0] <= "\u9fff"
            if not source_dash:
                out.append("start")
    j = len(chars) - 1
    while j >= 0 and (_is_mark(chars[j][0]) or chars[j][0].isspace()):
        j -= 1
    if j >= 0 and mirror(chars[j][0]) in OPENING:
        out.append("end")
    if seq and seq[-1].get("piece"):
        last = seq[-1]
        if last["c"].strip().isdigit() and last.get("raw") and last["size"] < 11 and len(seq) > 1:
            out.append("verse")
    else:
        body = max(c["size"] for c in seq)
        jj = len(seq) - 1
        n = 0
        while jj >= 0 and seq[jj]["c"].isdigit() and seq[jj]["size"] < 0.8 * body:
            jj -= 1
            n += 1
        if n and jj >= 0:
            out.append("verse")
    return out


def scan_layout(path, rtl: bool, arabic: bool = False, first_page: int = 2) -> dict:
    """Line-by-line punctuation and verse-number check of a generated PDF."""
    import pymupdf

    doc = pymupdf.open(str(path))
    mode = "content" if arabic else "trace"
    found = {"start": [], "end": [], "verse": [], "unknown": 0}
    for i in range(first_page - 1, doc.page_count):
        page = doc[i]
        if not arabic:
            _, unk = trace_glyphs(doc, page)
            found["unknown"] += unk
        for row in layout_lines(doc, page, mode):
            seq = sorted(row["chars"], key=lambda c: c["x0"], reverse=rtl)
            text = "".join(c["c"] for c in seq)
            for kind in piece_problems(row, rtl):
                found[kind].append((i + 1, text[:70]))
    doc.close()
    return found
