"""
Punctuation and verse-number binding for the Folio PDF builders (qiqstart/folio-reader#18).

A line must not start with closing punctuation, and must not end with an opening
quote or bracket. Verse numbers must not be left at the end of a line, apart from
the first word of their verse.

ReportLab breaks lines at spaces and at U+200B, but not at a no-break space, so the
ReportLab builders (English, Spanish, Greek, Morning and Evening) use no-break
spaces. WinAnsi Times has a no-break space; U+2060 word joiner is not in WinAnsi.
Chrome breaks a line between two CJK characters even without a space, so the
Chrome builders (Arabic, Hebrew, Chinese) put U+2060 WORD JOINER between a word
and the punctuation that belongs to it.
"""

from __future__ import annotations

import re

NBSP = "\u00a0"
WJ = "\u2060"

# Closing punctuation stays with the word before it.
CLOSING = set(".,;:!?’”)]…")
# Dashes stay with the word before them; a space before a dash becomes a no-break space.
DASHES = set("—–")
# Opening quotes and brackets stay with the word after them.
OPENING = set("“‘([¡¿«")

_CLOSE_CLASS = "".join(re.escape(c) for c in sorted(CLOSING))
_OPEN_CLASS = "".join(re.escape(c) for c in sorted(OPENING))
_DASH_CLASS = "".join(re.escape(c) for c in sorted(DASHES))

_SPACE_BEFORE_CLOSE = re.compile(r"[ \u00a0]+([" + _CLOSE_CLASS + r"])")
_SPACE_BEFORE_DASH = re.compile(r"[ \u00a0]+([" + _DASH_CLASS + r"])")
_SPACE_AFTER_OPEN = re.compile(r"([" + _OPEN_CLASS + r"])[ \u00a0]+")
_DASH_THEN_SPACE = re.compile(r"([" + _DASH_CLASS + r"]) (?=\S)")


def bind_latin(text: str, glue_after_dash: bool = False) -> str:
    """Attach punctuation to its word in Latin-script text for ReportLab.

    - drops spaces before closing punctuation ("body ," -> "body,")
    - makes a space before a dash non-breaking ("earth — x" -> "earth\u00a0— x")
    - drops spaces after opening quotes and brackets ("“ Blessed" -> "“Blessed")
    - glue_after_dash: also keep a dash with the word after it (Morning and Evening
      writes "returned— “those are...", where the dash opens the quotation).
    """
    if not text:
        return text
    text = _SPACE_BEFORE_CLOSE.sub(r"\1", text)
    text = _SPACE_BEFORE_DASH.sub(NBSP + r"\1", text)
    text = _SPACE_AFTER_OPEN.sub(r"\1", text)
    if glue_after_dash:
        text = _DASH_THEN_SPACE.sub(r"\1" + NBSP, text)
    return text


def _visible(markup: str) -> str:
    """Markup without tags, for looking at the first and last characters."""
    return re.sub(r"<[^>]*>", "", markup).strip()


def is_closing_only(markup: str) -> bool:
    t = _visible(markup)
    return bool(t) and all(c in CLOSING or c in DASHES for c in t)


def starts_closing(markup: str) -> bool:
    t = _visible(markup)
    return bool(t) and (t[0] in CLOSING or t[0] in DASHES)


def is_opening_only(markup: str) -> bool:
    t = _visible(markup)
    return bool(t) and all(c in OPENING for c in t)


def ends_opening(markup: str) -> bool:
    t = _visible(markup)
    return bool(t) and t[-1] in OPENING


def join_pieces(pieces: list[str]) -> str:
    """Join the pieces of one verse or line with spaces, except that closing
    punctuation is joined straight onto the piece before it and an opening quote
    or bracket straight onto the piece after it. Pieces are ReportLab markup."""
    out = ""
    for p in pieces:
        p = p.strip()
        if not p:
            continue
        if not out:
            out = p
        elif starts_closing(p) or ends_opening(out):
            out += p
        else:
            out += " " + p
    return bind_latin(out)


class LineJoiner:
    """Collects poetry lines and keeps punctuation-only lines with their neighbours.

    The BSB source sometimes puts a closing quote, a question mark or a dash in a
    poetry segment of its own, which used to become a line of its own, and
    sometimes puts an opening quote in a segment of its own.
    """

    def __init__(self):
        self.lines: list[tuple[int, str]] = []  # (level, markup)
        self._pending_open = ""

    def add(self, level: int, markup: str) -> None:
        markup = markup.strip()
        if not markup:
            return
        if self._pending_open:
            markup = self._pending_open + markup
            self._pending_open = ""
        if is_opening_only(markup):
            self._pending_open = markup
            return
        if self.lines and (is_closing_only(markup) or starts_closing(markup)):
            lvl, prev = self.lines[-1]
            joiner = "" if starts_closing(markup) or ends_opening(prev) else " "
            self.lines[-1] = (lvl, prev + joiner + markup)
            return
        if self.lines and ends_opening(self.lines[-1][1]):
            lvl, prev = self.lines[-1]
            self.lines[-1] = (lvl, prev + markup)
            return
        self.lines.append((level, markup))

    def finish(self) -> list[tuple[int, str]]:
        if self._pending_open:
            if self.lines:
                lvl, prev = self.lines[-1]
                self.lines[-1] = (lvl, prev + " " + self._pending_open)
            else:
                self.lines.append((1, self._pending_open))
            self._pending_open = ""
        return self.lines


# ---------------------------------------------------------------------------
# Chrome builders (HTML -> PDF)
# ---------------------------------------------------------------------------

CJK_CLOSING = set(
    "。，、；：！？」』）》〉】〕》｝…—·"
    ".,;:!?”’)]"
)
CJK_OPENING = set("「『（《〈【〔｛“‘([")
RTL_CLOSING = set("،؛؟.,;:!?׃)]”’»")
RTL_OPENING = set("«([“‘")


def bind_html(text: str, closing: set[str], opening: set[str], dashes: set[str] = frozenset()) -> str:
    """Put U+2060 WORD JOINER between punctuation and the character it belongs to.

    text is escaped HTML without tags. Closing punctuation is tied to the
    character before it, opening punctuation to the character after it, and a
    dash to the characters on both sides. Spaces next to punctuation are left as
    they are, except a space before closing punctuation or a dash, which becomes
    a no-break space, and a space after an opening quote, which becomes one too.
    """
    chars = list(text)
    out: list[str] = []
    n = len(chars)
    for i, ch in enumerate(chars):
        if ch == " ":
            nxt = chars[i + 1] if i + 1 < n else ""
            prv = chars[i - 1] if i > 0 else ""
            if nxt and (nxt in closing or nxt in dashes):
                out.append(NBSP)
                continue
            if prv and prv in opening:
                out.append(NBSP)
                continue
            out.append(ch)
            continue
        # tie to previous visible char
        if (ch in closing or ch in dashes) and out and out[-1] not in (WJ,) and _prev_char(out) not in ("", ">", ";"):
            prev = _prev_char(out)
            if prev and not prev.isspace() and prev not in opening:
                out.append(WJ)
        out.append(ch)
        if (ch in opening or ch in dashes) and i + 1 < n:
            nxt = chars[i + 1]
            if not nxt.isspace() and nxt not in closing and nxt != "<":
                out.append(WJ)
    return "".join(out)


def _prev_char(out: list[str]) -> str:
    for c in reversed(out):
        if c != WJ:
            return c
    return ""


def bind_verse_number_html(prefix: str, text: str) -> str:
    """Keep a verse number with the first character of its verse (and with an
    opening quote or bracket that follows it, plus the character after that)."""
    if not prefix or not text:
        return prefix + text
    # skip leading joiners/spaces
    i = 0
    while i < len(text) and text[i] in (" ", WJ, NBSP):
        i += 1
    if i >= len(text):
        return prefix + text
    j = i + 1
    # include combining marks after the first character
    import unicodedata
    while j < len(text) and (unicodedata.category(text[j]).startswith("M") or text[j] == WJ):
        j += 1
    if text[i] in CJK_OPENING or text[i] in RTL_OPENING:
        k = j
        while k < len(text) and text[k] in (" ", WJ, NBSP):
            k += 1
        if k < len(text):
            j = k + 1
            while j < len(text) and (unicodedata.category(text[j]).startswith("M") or text[j] == WJ):
                j += 1
    return '<span class="nw">' + prefix + WJ + text[i:j] + "</span>" + text[j:]
