Status: current as of 2026-12-30

# Folio Study Tools: Cross-References & Strong's + Lexicon

Tracking issue: #16.

## Overview
Folio Reader builds its own Bible PDFs (`scripts/library/`), and `js/text.js` + `js/words.js` already extract per-page word coordinates via pdf.js for search and long-press word selection. This lets us add Bible study tools—cross-references and Strong's lexicon lookup—without crowding the page or breaking existing ink/highlights.

Delivered in two small, unstacked PRs off `main`:
1. **Slice 1 — Cross-references & internal PDF links** (`agent/16-cross-references`)
2. **Slice 2 — BSB Strong's + STEPBible lexicon** (`agent/16-bsb-strongs`)

## Ink & Marks Safety
Folio stores freehand pen strokes and highlighter marks in IndexedDB (`marks` objectStore) keyed by `bookId|page` using normalized page-relative coordinates `(u, v)` in `[0, 1]`.

If rebuilding a Bible PDF reflowed lines or changed page breaks, existing readers' ink strokes and highlights would drift off the text they marked.

**Safety design:**
- **Zero reflow:** `scripts/library/xrefs.py` operates directly on the already-typeset BSB and WEB PDFs, adding borderless PDF `/Link` GoTo annotations onto the existing 8.5 pt verse numbers without altering a single glyph, line break, or page count. Every build asserts that page count and sampled word bounding boxes are identical before and after annotation injection.
- **Safe in-place upgrade (`migrateStarterV4`):** for readers who already have BSB or WEB in IndexedDB, `js/starter.js` fetches the updated PDF, verifies `newDoc.numPages === existing.pages`, and calls `store.resetBook({ ...existing, size }, blob, {}, null)`. Passing `marks = null` replaces only the PDF blob while preserving all ink strokes, highlights, bookmarks, shelf/section placement, and reading position.
- **Sidecar fallback:** verse coordinates also live in `library/xrefs/<book>-verses.json`, so tapping verse numbers works even before a PDF blob upgrade completes.

## 1. Cross-References
- **Data source & license:** OpenBible.info Cross References (`https://a.openbible.info/data/cross-references.zip`, ~344k verse pairs, licensed under **CC BY**; derived primarily from the public-domain Treasury of Scripture Knowledge). Attributed in the popover footer and `starter/ATTRIBUTION.txt`.
- **UX choice:** Rather than adding inline superscript letters (`a, b, c...`) that clutter the Bible text and reflow pages, tapping any existing verse number opens a compact popover showing that verse's **top 5 cross-references** sorted by OpenBible.info votes. Tapping any reference turns to the target page with Folio's page-turn animation, briefly flashes a soft highlight wash over the target verse, and shows a floating `← Back to <verse>` pill (backed by a navigation history stack).
- **Generic PDF GoTo links:** Every verse number also carries a standard borderless PDF `/Link` GoTo annotation to its #1 cross-reference, so exported PDFs work in external PDF viewers too. Folio's `js/links.js` pre-warms `page.getAnnotations()` for visible spreads and follows internal GoTo links in *any* PDF (not just starter Bibles).
- **Artifacts:** `library/xrefs/refs.json` (shared top-5 table), `library/xrefs/bsb-verses.json`, `library/xrefs/web-verses.json`.

## 2. BSB Strong's & STEPBible Lexicon (Slice 2)
- **Data sources & licenses:**
  - **BSB Strong's mapping:** Berean Standard Bible Translation Tables (`https://bereanbible.com/bsb_tables.tsv`, **Public Domain / CC0 1.0** per Berean Bible's terms).
  - **Lexicon:** STEPBible Brief Lexicons — TBESG (Greek) and TBESH (Hebrew glosses only, excluding Online Bible abridged-BDB meanings) from `STEPBible/STEPBible-Data`, **CC BY 4.0**. Shipped as a trimmed JSON dictionary under `library/strongs/lexicon.json`.
- **Sidecar format (generic across translations):**
  - `library/strongs/<bookId>/index.json` maps page ranges to per-Bible-book chunks (`library/strongs/<bookId>/<book>.json`), loaded lazily on demand.
  - Each page entry maps ordered content words on that PDF page to Strong's numbers (e.g. `[[wordNorm, strongsCode], ...]`), matched robustly against pdf.js `getTextContent()` tokens by normalized word text and order so punctuation/ligature differences don't break alignment.
  - Because the sidecar is keyed only by `(bookId, page, word sequence)`, **TAHOT, TAGNT, OSHB, and BYZ** can adopt the exact same loader in a follow-up without changing any reader UI.
- **UX:** Long-pressing a word in BSB (Folio's existing 420 ms hold gesture) keeps the existing Copy / Highlight / Search bar and adds a **Study** action (and/or inline Strong's chip) that opens a compact lexicon card showing the Strong's number, original Hebrew/Greek lemma, transliteration, short gloss, and brief definition with STEPBible CC BY 4.0 attribution.

## Decisions
- 2026-12-30: JTS approved proceeding with cross-references and BSB Strong's + lexicon in Folio Reader alongside the parallel VR prototype.
