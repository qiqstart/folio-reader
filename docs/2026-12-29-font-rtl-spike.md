Status: current as of 2026-12-29

# Font and right-to-left spike: Arabic and Hebrew on Folio

Date: 2026-12-29
Issue: qiqstart/folio-reader#3 (Folio library Phase 1)
Plan: docs/2026-12-29-study-engine-library-plan.md (section 4, "Fonts and scripts", and the Phase 2 spike)

## Question

The BSB generator uses the built-in Times fonts and drops every character outside WinAnsi, so Hebrew and Arabic cannot be printed with it. Which typesetter should build the Hebrew and Arabic Bibles, so that letters join correctly (Arabic), vowel points and cantillation sit on the right letters (Hebrew), lines run right to left, and the PDF keeps bookmarks and searchable text?

## What was tested

Sample chapters: Genesis 1, Psalm 23 and John 1.

- Arabic: Smith–Van Dyck (HelloAO `arb_vdv`, public domain), vocalized.
- Hebrew: Westminster Leningrad Codex (HelloAO `hbo_wlc`, public domain) for Genesis 1 and Psalm 23, pointed and with cantillation; Modern Hebrew Bible (HelloAO `heb_mod`, public domain) for John 1, unpointed.

Fonts, all SIL Open Font License 1.1, committed with their license files in `scripts/library/fonts/`: Noto Naskh Arabic (Regular, Bold), Noto Serif Hebrew (Regular, Bold), Noto Serif (Regular, for the English line on the cover). They are static instances made from the upstream variable fonts.

Engines:

1. **Headless Chrome** (`google-chrome --headless=new --print-to-pdf`), HTML/CSS with `dir="rtl"`, `--generate-pdf-document-outline` for bookmarks.
2. **WeasyPrint 70** (Pango/HarfBuzz), same HTML.
3. **ReportLab 5.2** with HarfBuzz shaping (`shaping=1`, `uharfbuzz`) and `wordWrap="RTL"`.

Script: `scripts/library/rtl_spike.py --engine chromium|weasyprint|reportlab`. Output: `samples/font-rtl-spike/`. These are samples only and are not seeded to readers.

## Results

| Engine | Arabic shaping and RTL | Hebrew points and cantillation | Bookmarks | Extracted text (search/copy) | Notes |
|---|---|---|---|---|---|
| Headless Chrome | Correct: joined forms, lam-alef, vowel marks placed, right-aligned and justified RTL paragraphs | Correct: points and cantillation on the right letters, maqqef and sof pasuq in place | Yes, from headings; Chrome writes RTL headings with a trailing number in visual order ("١" before التكوين), fixed afterwards by the script | Letters are correct Unicode, but words are split by inserted spaces and fragments come in visual pieces | Sets nothing for page direction; the script adds `/ViewerPreferences /Direction /R2L`, which Folio reads in `js/turned.js` |
| WeasyPrint | Looks the same as Chrome | Looks the same as Chrome | Yes, from headings | Hebrew comes out in logical order and clean; **Arabic text is corrupted** (control characters and wrong letters in place of shaped glyphs) | Extra Python dependency (Pango) |
| ReportLab + HarfBuzz | Short lines render, but **building fails** (`IndexError` in `setRise`) as soon as an Arabic paragraph wraps onto a second line | Letters and marks look right, but **verse numbers land in the wrong place** (at the left end of the line or inside the text) and a heading's number moves to the wrong side | Yes (ReportLab outlines) | Shaped Arabic maps glyphs to private-use characters, so the text cannot be searched | `uharfbuzz` 0.57.0 crashed on import on this machine (segmentation fault); 0.51.1 worked |

Also tried: ReportLab without shaping. Arabic letters stay unjoined and isolated, which is not readable Arabic.

## Screenshots

Chrome (chosen):

![Arabic, Genesis 1, Chrome](images/font-rtl-spike/arabic-genesis-1.png)
![Arabic, Psalm 23, Chrome](images/font-rtl-spike/arabic-psalm-23.png)
![Arabic, John 1, Chrome](images/font-rtl-spike/arabic-john-1.png)
![Hebrew (Leningrad Codex), Genesis 1, Chrome](images/font-rtl-spike/hebrew-genesis-1.png)
![Hebrew (Leningrad Codex), Psalm 23, Chrome](images/font-rtl-spike/hebrew-psalm-23.png)
![Hebrew (Modern Hebrew Bible), John 1, Chrome](images/font-rtl-spike/hebrew-john-1.png)

Comparison:

![Arabic, Genesis 1, WeasyPrint](images/font-rtl-spike/weasyprint-arabic-genesis-1.png)
![Hebrew, Genesis 1, ReportLab with HarfBuzz](images/font-rtl-spike/reportlab-hebrew-genesis-1.png)

## Decision

Use **headless Chrome (HTML to PDF)** for the right-to-left Bibles (Arabic and Hebrew), and keep ReportLab for the English Bibles, where it reproduces the BSB exactly. WeasyPrint is the fallback if Chrome is not available in a build environment, but its Arabic text extraction is broken.

PDF, not EPUB: the samples behave like the other starter books, with bookmarks and a fixed page layout.

## Open problems for the full builds

- **Search text.** Chrome's text layer splits Arabic and Hebrew words with spaces, so Folio's in-book search may miss words in these books. Options to test in the Hebrew/Arabic phase: check what pdf.js (Folio's extractor) returns compared with MuPDF/poppler, and if needed add an invisible logical-order text layer or accept reduced search for RTL books.
- **Outline order.** Chrome's visual-order outline titles are corrected by matching the known chapter labels. A full Bible needs the same fix for every book and chapter heading.
- **Poetry.** The Arabic Psalm 23 sample puts each verse on its own line; the Hebrew sample does the same. Line-by-line poetic halves, as in the English Bibles, need verse-level line data, which these HelloAO texts do not mark.
- **Page direction.** `/Direction /R2L` is set; check on iPad that Folio turns RTL books the right way.
- **Build environment.** Chrome must be installed where the PDFs are built (it is on the agent box). Builds are not byte-reproducible across Chrome versions; pin the version in the build notes.

## Decisions

- 2026-12-29: Spike done as part of Phase 1 (#3), earlier than the plan's Phase 2, as JTS approved ("start Phase 1 with the build pipeline and the World English Bible, plus an early test of Arabic and Hebrew fonts").
- Choice of headless Chrome is a recommendation from the spike, to be confirmed when the full Hebrew and Arabic Bibles are built.
