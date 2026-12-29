Status: accepted

# Plan: every Study Engine Bible and commentary on Folio's shelves

Date: 2026-12-29
Issue: qiqstart/folio-reader#1
Updated: 2026-12-29, with JTS's decisions, including those approved at 18:20 (Asia/Amman) on Sinhala, Matthew Henry, hosting and Phase 1.
Source: JTS, 2026-12-29: "Can you help me develop a plan to include all my books on folio?" Scope he chose: "All the Bibles, versions and commentaries Study Engine already has." Later the same day: "For now focus on English Greek Hebrew Arab Spanish Chinese Sinhala."

This is a plan only. Nothing here is built yet.

## 1. Summary

- **First-release languages:** English, Greek, Hebrew, Arabic, Spanish, Chinese and Sinhala. Study Engine's Bibles and commentaries are all English, Greek or Hebrew; Arabic, Spanish, Chinese and Sinhala texts need to come from other sources (section 3). Commentaries stay English.
- Study Engine (at `main` f877664, which includes PR #85) has **10 Bible texts** in its own list (7 bundled, plus ESV, Sefaria and GetBible fetched live) and **7 commentaries** (Matthew Henry's Concise bundled, plus 6 from HelloAO). Sword Web can add more Bibles and commentaries from an optional private server.
- **Proposed for the public Folio site:** from Study Engine, 8 Bible texts (BSB, already there, plus 7 new: WEB, OSHB, TAHOT, BYZ, TAGNT, HebMod, Salkinson–Ginsburg) and 7 default commentaries (full Matthew Henry from HelloAO, Keil & Delitzsch, JFB, Calvin, Gill, Barnes, Clarke), **one PDF per commentary by default**. Matthew Henry's Concise is an optional extra. Add Arabic (Smith–Van Dyck), Spanish (Reina-Valera 1909) and Chinese (Chinese Union Version) from HelloAO.
- **Private, JTS's devices only:** the Hebrew Living New Testament (CC BY-SA 4.0) and the 1938 Sinhala Bible from JTS's Sinhala Bible reader, generated locally and imported into Folio on each of his devices. Neither goes to the public site, repo, releases, Vercel Blob or deploy.
- **Excluded or later:** ESV (copyrighted), Sefaria and GetBible (fetched live, license not settled), Sword Web modules (optional private server), lexicons and morphology tables (not books). Other translations and other languages, Easton's dictionary and further devotions are for later.
- **Size:** the English Bibles are small. The commentaries are large: about 196.2 million characters in total with both Matthew Henry editions, which at the BSB PDF's density is roughly 306 MB of PDF and about 194,000 pages. Calvin alone would be about 73 MB and 46,000 pages. Commentaries are **not committed to git**, are hosted on **Vercel Blob**, and are **downloaded only when a reader adds them**. An early iPad experiment compares one whole commentary with the same commentary in volumes (Phase 4).
- **Main technical gap:** the current generator uses the built-in Times fonts (WinAnsi only) and drops every other character. Hebrew, Greek, Arabic, Chinese and Sinhala need embedded Unicode fonts; Hebrew and Arabic also need right-to-left layout, and Arabic and Sinhala need complex shaping.

- **Phase 1, approved to start:** pipeline skeleton, manifest and license gate, the World English Bible, and an early Arabic and Hebrew font/RTL spike (section 8), so the hardest rendering problems surface first.

## 2. Inventory

Sizes are measured from the repo or from the HelloAO API on 2026-12-29. "PDF est." scales the BSB starter PDF (3.81M characters of text, 3,769 pages, 5.95 MB), so about 990 pages and 1.6 MB per million characters. Treat these as rough.

### Bibles and original-language texts

| Id | Name | Language | Where Study Engine gets it | License | Source size | PDF est. | Decision |
|---|---|---|---|---|---|---|---|
| BSB | Berean Standard Bible | English | Bundled `public/canon/BSB` (66 books); HelloAO `BSB` | Public domain (CC0 dedication 2023) | 3.8M chars | 6.0 MB, 3,769 pp (actual) | **Already on Folio** |
| WEB | World English Bible | English | Bundled `public/canon/WEB` (66) | Public domain | 4.8M chars | ~7.5 MB, ~4,700 pp | **Include** |
| OSHB | Westminster Leningrad Codex (Open Scriptures) | Biblical Hebrew, pointed, RTL | Bundled `public/canon/OSHB` (39) | Text public domain; lemma/morphology CC BY 4.0 (Genesis 1 only) | 2.8M chars | ~4.5 MB | **Include** the text; leave morphology out |
| TAHOT | STEPBible Translators Amalgamated Hebrew OT | Biblical Hebrew, pointed, RTL | Bundled `public/canon/TAHOT` (39) | CC BY 4.0 | 3.0M chars of text (24.7 MB JSON with word data) | ~5 MB | **Include** the reading text, with STEPBible attribution on the title page and in About/credits |
| BYZ | Robinson–Pierpont Byzantine Textform | Greek, LTR | Bundled `public/canon/BYZ` (27) | Public domain | 0.85M chars | ~1.4 MB | **Include** |
| TAGNT | STEPBible Translators Amalgamated Greek NT | Greek, LTR | Bundled `public/canon/TAGNT` (27) | CC BY 4.0 | 0.83M chars of text (7.5 MB JSON with word data) | ~1.4 MB | **Include** the reading text, with STEPBible attribution on the title page and in About/credits |
| HEBMOD | Modern Hebrew Bible (eBible heb, incl. Delitzsch NT) | Hebrew, unpointed, RTL | Bundled `public/canon/HEBMOD` (66) | Public domain | 2.0M chars | ~3.3 MB | **Include** |
| HEBSG | Salkinson–Ginsburg Hebrew NT (1886) | Hebrew, pointed, RTL | Bundled `public/canon/HEBSG` (27) | Public domain | 0.92M chars | ~1.5 MB | **Include** |
| HEBLB | Hebrew Living New Testament (Biblica) | Hebrew, RTL | Bundled `public/canon/HEBLB` (27) | CC BY-SA 4.0, © Biblica | 0.71M chars | ~1.2 MB | **Private**: generate locally and import on JTS's devices only |
| ESV | English Standard Version | English | Live from Crossway with the reader's own API key, max 500 verses kept | Copyrighted | n/a | n/a | **Exclude** |
| SEFARIA | Sefaria Hebrew Tanakh | Biblical Hebrew | Live per chapter from sefaria.org | Reported "Public Domain", not treated as cleared | n/a | n/a | **Exclude** (also duplicates OSHB) |
| GETBIBLE | GetBible Modern Hebrew | Hebrew | Live per chapter from api.getbible.net | License field empty | n/a | n/a | **Exclude** (also duplicates HebMod) |
| sword:* | Sword Web Bibles | Any | Optional private Sword server the reader sets up | Only PD/CC0 modules are offered (SBL Greek is let through without a license check) | n/a | n/a | **Later**; only named PD/CC0 modules |

### Commentaries

| Id | Name | Language | Where Study Engine gets it | License | Source size | PDF est. | Decision |
|---|---|---|---|---|---|---|---|
| matthew-henry | Matthew Henry Bible Commentary, full (default) | English | HelloAO `matthew-henry` (65 books; Song of Songs is not in this HelloAO edition) | Public domain (HelloAO links the Public Domain Mark) | 32.7M chars (33.1 MB JSON) | ~51 MB, ~32,400 pp | **Include as the default Matthew Henry**, one PDF, ~1,232 outline entries; volume candidate |
| MHCC | Matthew Henry's Concise Commentary | English | Bundled `public/canon/MHCC` (66 books, one text per chapter) | Public domain | 3.9M chars | ~6 MB, ~3,900 pp | **Optional extra**, one PDF |
| keil-delitzsch | Keil & Delitzsch (OT) | English, with Hebrew and Greek quotes | HelloAO `/api/c/keil-delitzsch` (39 books) | Public domain | 22.6M chars (24.4 MB JSON) | ~35 MB, ~22,000 pp | **Include**, one PDF, ~948 outline entries; volume candidate |
| jamieson-fausset-brown | Jamieson-Fausset-Brown | English | HelloAO (66) | Public domain | 10.2M chars (11.8 MB) | ~16 MB, ~10,000 pp | **Include**, one PDF, ~1,253 outline entries |
| john-calvin | John Calvin's Commentaries | English | HelloAO (48 books) | Public domain | 46.8M chars (47.6 MB) | ~73 MB, ~46,000 pp | **Include**, one PDF, ~865 outline entries; volume experiment |
| john-gill | John Gill | English | HelloAO (66) | Public domain | 45.4M chars (47.6 MB) | ~71 MB, ~45,000 pp | **Include**, one PDF, ~1,255 outline entries; likely volume candidate |
| barnes | Barnes' Notes (NT) | English, with Greek quotes | HelloAO (27) | Public domain | 14.9M chars (15.5 MB) | ~23 MB, ~15,000 pp | **Include**, one PDF, ~287 outline entries |
| adam-clarke | Adam Clarke | English, with Hebrew and Greek quotes | HelloAO (66) | Public domain | 19.7M chars (21.2 MB) | ~31 MB, ~19,000 pp | **Include**, one PDF, ~1,255 outline entries; volume candidate |
| sefaria | Sefaria commentaries (e.g. Rashi) | Hebrew/English | Live per verse, kept in memory only | Per text; API terms not reviewed | n/a | n/a | **Exclude** |
| sword:* | Sword Web commentaries | Any | Optional private Sword server | PD/CC0 only | n/a | n/a | **Later** |

Outline counts are Bible books plus chapters, before testament, title and copyright entries, measured from the saved HelloAO data (every chapter counted, including an occasional empty one). Matthew Henry's Concise has 66 books and 1,189 chapters; the full Matthew Henry data was measured on 2026-12-29 and has 65 books and 1,167 chapters. The full Matthew Henry check should require the books and chapters present in its pinned source and report the missing Song of Songs, rather than silently filling the gap.

### Arabic, Spanish, Chinese and Sinhala Bibles

Study Engine has no texts in these languages. See section 3 for sources, licenses and decisions for the first release.

### Other texts (later, listed so nothing is missed)

| Id | Name | License | Note |
|---|---|---|---|
| EASTON | Easton's Bible Dictionary (3,961 entries, `public/canon/easton.json`) | Public domain | Later (reference book, not a Bible or commentary). Could go on a later "Reference" shelf. |
| DODSON, TBESG, TBESH, HEBSTRONG | Lexicons | PD, CC BY 4.0, CC BY-SA 4.0 (HebStrong) | Word-study data, not books. Later, if ever. |
| TAHOT/TAGNT word data, OSHB morphology | Morphology | CC BY 4.0 | Study data, not books. Later, if ever. |
| Devotions | Spurgeon's Morning and Evening, Daily Light, My Utmost for His Highest | Spurgeon and Daily Light public domain; Utmost read live from utmost.org | Spurgeon is already on Folio. Daily Light: later, on the Devotions shelf. |
| Library imports | PDFs/EPUBs the reader adds in Study Engine | Varies | Personal files, excluded by JTS's scope. |
| Other translations and languages | varies | n/a | Later. Other HelloAO translations in the first-release languages are also later. |

No GPL code is involved: the plan reads Study Engine's data files and public APIs only, and copies no code from sword-study-server.

## 3. License decisions and additional languages

Rule for the public Folio site: public domain or CC0, or CC BY with the attribution printed on the book's title/copyright page and listed in `starter/ATTRIBUTION.txt`. CC BY-SA only on a device, with attribution (#29). Nothing NC, ND or copyrighted. Anything unclear stays out until its license is verified.

- **Public domain, include:** BSB, WEB, OSHB text, BYZ, HebMod, Salkinson–Ginsburg, full Matthew Henry (`matthew-henry`, default), MHCC (optional extra), and the six other HelloAO commentaries; also the Arabic, Spanish and Chinese Bibles below.
- **CC BY 4.0, include with attribution:** TAHOT and TAGNT reading texts. Only the running text goes in; the word-level morphology stays out.
  - Title/copyright page and About/credits: "TAHOT, STEP Bible (stepbible.org), CC BY 4.0. Tyndale House, Cambridge, and STEP Bible." and "TAGNT, STEP Bible (stepbible.org), CC BY 4.0. Tyndale House, Cambridge, and STEP Bible."
  - Add the source link (https://github.com/STEPBible/STEPBible-Data), the license link (https://creativecommons.org/licenses/by/4.0/), and a note that Folio prints the reading text only, without the word-level data. Put the same credit in the PDF metadata, `starter/ATTRIBUTION.txt`, the book's "About this book" panel and Folio's credits.
- **CC BY-SA 4.0, private devices only:** Hebrew Living NT (see below).
- **Excluded:** ESV, Sefaria, GetBible, other NC/ND texts. Sword Web modules, lexicons and morphology: later, if needed.

### Private Hebrew Living NT

1. **Generate locally.** On JTS's computer, run a separate private mode of the pipeline against his local Study Engine checkout (`public/canon/HEBLB`). The private configuration and output live outside the Folio checkout, for example `~/Folio-private/`. The private mode refuses to write into the repo. Keep this book out of the public manifest; the public build still refuses anything that is not PD, CC0 or CC BY.
2. **Notice inside the PDF.** Print the notice from Study Engine's `data/NOTICE.md` on the title page and put it in the PDF metadata: "Biblica® Open Hebrew Living New Testament (הברית החדשה/הדרך זכויות פתוחות)", Copyright © 1979, 2009 Biblica, Inc., source eBible (`heblb`), licensed under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). State that the text was reformatted into a PDF without changing the wording. Add the share-alike notice: anyone who redistributes or adapts this book must keep the attribution and share the result under the same license.
3. **Import.** Copy the PDF to each of JTS's devices by AirDrop, cable or his personal Files, then use Folio's existing file import, which stores the PDF in that browser's IndexedDB (`js/library.js`, `js/store.js`). Mark it with a local `private` flag and place it in the Hebrew section.
4. **No hosted copy.** Do not use an unlisted asset path: generating and importing locally needs no server and removes the chance of publishing it. Keep the text, PDF, cache and preview screenshots out of git (including Git LFS), GitHub Releases, Vercel Blob, deployments and CI artifacts. Add a local ignore rule for a `private/` directory as a second safeguard, and have the public build scan its output for private-book ids before publishing.
5. **Afterwards.** Existing users' shelves are unaffected. A local backup ZIP (`js/backup.js`) contains imported PDFs, so warn that a backup includes private books and allow leaving them out. Future Neon sync excludes private books by default; JTS moves the file between his own devices himself. Clearing site data removes the imported copy, so he keeps the local PDF.

### Private Sinhala Bible

For now, Sinhala is a **private on-device book only**. Use the 1938 Sinhala text from `qiqstart/sinhala-bible-reader` and the same private generation and local-import path as the Hebrew Living NT above, with its own reader for that repo's text format. Place the imported book in the Sinhala section. Keep its source text, PDF, cache and preview screenshots out of the public manifest, git (including Git LFS), GitHub Releases, Vercel Blob, deployments and CI artifacts, and include it in the public build's scan for private books. Put the source and a note that its rights are unverified on the title page and in the PDF metadata. Do not use HelloAO's Wordproject Sinhala text.

**Later work item:** trace the provenance and rights of the 1938 Sinhala text in `qiqstart/sinhala-bible-reader`, including whether the Bible Society of Sri Lanka holds rights or whether the text and this digital edition are public domain. Record the findings before any public release. This later research does not block the private import or Phase 1.

### Arabic, Spanish, Chinese and Sinhala

Checked on 2026-12-29 against HelloAO's translation list, eBible's page for each text, and the READMEs of JTS's Sinhala and Chinese readers. Character counts are verse text from HelloAO.

| Language | Source and text | License check | First release |
|---|---|---|---|
| Arabic | HelloAO `arb_vdv`, Arabic Van Dyck Bible (Smith–Van Dyck), 66 books, 3.93M chars, vocalized | HelloAO: public domain. [eBible](https://ebible.org/Scriptures/details.php?id=arb-vd): Public Domain. | **Include**, about 6–8 MB (rough) |
| Spanish | HelloAO `spa_r09`, Reina-Valera 1909, 66 books, 3.78M chars | HelloAO: public domain. [eBible](https://ebible.org/Scriptures/details.php?id=spaRV1909): Public Domain. | **Include**, about 6 MB, about 3,700 pages |
| Chinese, simplified | HelloAO `cmn_cu1`, Chinese Union Version, 66 books, 1.07M chars, about 3,000 distinct characters | HelloAO: public domain. [eBible](https://ebible.org/Scriptures/details.php?id=cmn-cu89s): Public Domain. | **Include**, about 4–6 MB including the font |
| Chinese, traditional | HelloAO `cmn_cuv`, Chinese Union Version, 66 books, 1.07M chars | HelloAO: public domain. [eBible](https://ebible.org/Scriptures/details.php?id=cmn-cu89t): Public Domain. | **Include** as a separate opt-in download, similar size |
| Sinhala | JTS's Sinhala Bible reader: text appears to be the 1938 Sinhala Union (Old) Version, extracted from `claudezion/sinhala-holy-bible-api` | Unclear. That source repo has no license file, and its MIT claim covers only the code. Catalogs list the 1938 version as public domain, but the reader records the license as uncertain. | **Private**: generate locally and import on JTS's devices only |
| Sinhala | HelloAO `sin_wp`, Sinhala Bible (Wordproject), 66 books, 3.63M chars | Unclear despite HelloAO marking it public domain. [Wordproject's copyright page](https://www.wordproject.org/contact/new/copyrights.htm) says only that most versions are public domain and refers to fair use; it does not identify this translation's rights. | **Not used**; do not publish |

- The Chinese Union Version published in 1919 is the historical work. HelloAO's two public-domain entries carry the names 新标点和合本 and 新標點和合本; use exactly those entries, because eBible and HelloAO list them as public domain. HelloAO also has **other** Chinese Union Version editions (`cmn_cuvmps`, `cmn_cuvmpt`) under CC BY-NC-ND 4.0; exclude those.
- JTS's Chinese Bible reader has only the New Testament, shown as pinyin with characters, from the Faith Hope Love (FHL) API (`bible.fhl.net`). Its README says to check FHL's terms before public reuse, and that license check is still open in that repo. Its dictionaries include CC BY-SA and CC BY-ND data. Do not copy that data; use HelloAO's public-domain Chinese Union Version instead.
- **Only if private, on JTS's devices:** other HelloAO texts under CC BY-SA, such as the New Arabic Version (`ARBNAV`), Chinese Biblica editions (`cmn_cbs`, `cmn_cbt`) and some Spanish texts. These are later, and only through the same local-import path as the Hebrew Living NT.
- **Later:** further public-domain or CC BY translations, such as the World Chinese Bible (`cmn_swcb`, public domain) and Palabra de Dios para ti (`spa_pdt`, CC BY 4.0, verified on eBible). Exclude NC/ND translations. Spanish RVG and Valera Purificada entries on HelloAO have no license details; leave them out.
- No clear alternative Sinhala edition turned up in eBible's catalogue (it lists only a Sanskrit New Testament in Sinhala script, under CC BY-SA). The shaping spike can still use locally written Sinhala sample phrases without publishing a Bible.

## 4. Conversion pipeline

### What exists

`scripts/build-starter-pdfs.py` (run with `uv run --with reportlab python3 scripts/build-starter-pdfs.py`) builds the BSB PDF:

- Downloads HelloAO `/api/BSB/books.json` and each `/api/BSB/{book}/{chapter}.json`, cached in `/tmp/bsb-cache`.
- Uses the chapter `content` items: `heading`, `hebrew_subtitle`, `line_break`, and `verse` with poem levels. That is where paragraphs, section headings and line-by-line poetry come from. (Study Engine's bundled JSON is plain verse strings, and its ingest strips the ¶ marks, so it has no paragraph data.)
- 5.5 × 8.5 in pages, 13.5 pt Times, cover page, running headers, page numbers, testament divider pages.
- Bookmarks through a `Marker` flowable and `afterFlowable`. Folio's contents list shows at most **400 outline entries** (`js/pdfdoc.js`, `js/library.js`, `js/ui-book.js`, `js/ui-panel.js`), so the BSB PDF bookmarks testaments, books and a few Psalm landmarks only.
- `sanitize_winansi` keeps only cp1252 characters, because the fonts are the built-in Times family.

### Proposed design

Turn the script into a small pipeline, `scripts/library/`, driven by one manifest, `library/manifest.json`:

1. **Manifest entry per book:** id, title, author, language, direction, shelf, section, license, attribution, source (bundled path or API URL), layout (`bible` or `commentary`), split (`whole` by default, or a list of volumes if the Phase 4 experiment shows it is needed), output file name, and after building: sha256, bytes, pages.
2. **Readers** that produce one normalized stream of blocks (heading, paragraph break, verse, poetry line, note):
   - `helloao-bible`: BSB and WEB from HelloAO structured chapters (paragraphs and poetry), and Arabic, Spanish and Chinese (and Sinhala only if a later public release is cleared). Use each translation's own book names. HebMod and OSHB/WLC are also on HelloAO (`heb_mod`, `hbo_wlc`) if their structure is better than the bundled files.
   - `bundled-bible`: Study Engine `public/canon/<ID>/<Book>.json` verse arrays, for OSHB, TAHOT, BYZ, TAGNT, HEBSG, and the private HEBLB. Add a private-only reader for the 1938 Sinhala text in `qiqstart/sinhala-bible-reader`. Poetry is laid out by verse line using Study Engine's poetry book list (`src/study/poetry.ts`: Psalms, Proverbs, Song, Lamentations and listed songs).
   - `helloao-commentary`: `/api/c/{id}/complete.simple.json`. Each item is `{type: "verse", number, text}`, keyed to the verse where the note starts (notes can cover a range, e.g. verses 1–5 before the next note at 6). Books and chapters can carry an `introduction`. Text has line breaks inside notes.
   - `bundled-commentary`: MHCC, one text per chapter with "Chapter Outline", "Verses 1-2" headings.
3. **Layout: Bible.** Same as the BSB PDF: paragraphs, headings, poetry lines, verse numbers as superscripts.
4. **Layout: commentary.** **One PDF per commentary** by default. Title page, testaments (where the commentary covers both), books, book introduction, then each chapter with a "Chapter N" heading; each note starts with its verse reference in bold (e.g. **1:1** or **1:1–5**), then the note text. Chapter introductions in italic. Nested bookmarks: testament > book > chapter. No bookmark per verse.
   - Build large commentaries in a bounded-memory way: feed the document book by book or write sections and merge them into one PDF, rather than holding 46,000 pages of flowables in memory. Prefer one document so that fonts are embedded only once. Measure build time and peak memory on Calvin first.
5. **Fonts and scripts.**
   - Embed OFL fonts with ReportLab TTFonts, subset: a serif for Latin and Greek (e.g. Noto Serif), and a Hebrew serif with marks (e.g. Noto Serif Hebrew or SBL Hebrew). Folio's own bundled fonts are OFL too, but they are stored in Folio's internal format, so use the upstream TTF files.
   - Hebrew right-to-left: apply the Unicode bidi algorithm (`python-bidi`) and keep vowel points and accents attached to their letters. Check pointed text (OSHB, Salkinson) and cantillation carefully.
   - Mixed text: Hebrew or Greek quotes inside English commentary (Keil & Delitzsch has about 707,000 non-Latin characters, including book/chapter introductions; Clarke about 180,000, Barnes about 23,000 Greek). Use font fallback per run, and bidi for the Hebrew runs.
   - Spanish: the same embedded Latin serif, covering á, é, í, ó, ú, ü, ñ and ¿, ¡. The built-in Times fonts already cover these.
   - Arabic: Noto Naskh Arabic (OFL). Right-to-left text, contextual joined letter forms, lam-alef and other ligatures, and positioned vowel marks (the Van Dyck text is vocalized). Set the PDF's viewer direction to R2L, which Folio already detects in `js/turned.js`.
   - Chinese: Noto Serif CJK SC and TC (OFL), horizontal left-to-right lines. Chinese has no spaces between words, so use character-based line breaking and keep closing punctuation off the start of a line. The installed Noto Serif CJK collection is about 26 MB per weight; a test subset of that font containing the simplified text's characters was about 1.94 MB, or 1.62 MB compressed. Always subset, and prefer one or two weights. Do not use ReportLab's non-embedded CJK fonts, which depend on fonts on the reader's device. One rare character, ⶍ (U+2D8D), was missing from that test font; check coverage with the chosen font.
   - Sinhala: Noto Serif Sinhala or Noto Sans Sinhala (OFL), left to right. Vowel signs can appear before, above, below or around a consonant, and conjuncts use the zero-width joiner (for example ර්‍ය). Preserve joiners and break lines only between complete characters.
   - **Shaping support:** the current generator does no shaping. ReportLab 4.4 and later can shape text through HarfBuzz (`uharfbuzz`, using the paragraph style `shaping=1`), but it is off by default, and ReportLab introduced it as experimental, especially for Arabic and Indic scripts and mixed fonts. Folio's own typesetter handles Hebrew and joins Arabic letters (`js/type/rtl.js`), but has no Sinhala handling or Sinhala font. In Phase 1, test ReportLab with HarfBuzz early on Arabic and pointed Hebrew. Test Greek in Phase 2, and Chinese and Sinhala (with locally written Sinhala sample phrases) in Phase 3, before building those full books. If the result is wrong, typeset those languages with HarfBuzz-based engines such as headless Chromium (HTML to PDF), WeasyPrint or Typst, keeping bookmarks and extractable text. Check that text copied or searched in Folio still comes out in logical order.
   - Barnes has 68 replacement characters (U+FFFD) in the source. Leave them out or mark them, and list them in the build report.
   - Stop dropping characters silently: the build fails if a glyph is missing.
6. **Checks per output:** page count, file size, every book and chapter present in the outline (at most 2,000 entries, the proposed new limit), text extraction spot-checks (first and last verse of each book), rendered page images of Genesis 1, Psalm 23, and one page in each of the seven languages for review.
7. **Reproducible:** pin source versions (HelloAO sha256 from its catalogue, Study Engine commit), so a rebuild gives the same file unless the source changed. Use static, pinned fonts for reproducible builds.

### Alternative for Hebrew, Greek, Arabic and Sinhala

Folio can already make books from EPUB or text with its own typesetter (`js/textbook.js`, `js/type/`), which has Hebrew and Greek faces and right-to-left handling (`js/type/rtl.js`). Hebrew and Greek Bibles could ship as EPUB and be typeset on the device. Recommendation: try the PDF route first so every starter book behaves the same, and fall back to EPUB for Hebrew and Greek if Hebrew marks or RTL come out poorly in ReportLab. For Arabic and Sinhala, the fallback is another HarfBuzz-based PDF typesetter. Decide the Arabic and Hebrew approach in the Phase 1 spike, and the approach for the other scripts in the phase that builds them.

## 5. Commentary files, navigation and performance

### Estimated size of one PDF per commentary

Estimates scale the BSB starter PDF, as in section 2. Embedded Unicode fonts, book divisions and chapter headings can make the files somewhat larger, especially Keil & Delitzsch, Clarke and Barnes. The upper column allows roughly 30% more. Replace these with measured values after the first full build.

| Commentary | Characters | Pages | PDF est. | With up to ~30% more | Book + chapter bookmarks |
|---|---:|---:|---:|---:|---:|
| Calvin | 46.8M | ~46,300 | ~73 MB | ~95 MB | 865 |
| Gill | 45.4M | ~44,900 | ~71 MB | ~92 MB | 1,255 |
| Keil & Delitzsch | 22.6M | ~22,400 | ~35 MB | ~46 MB | 948 |
| Clarke | 19.7M | ~19,500 | ~31 MB | ~40 MB | 1,255 |
| Barnes | 14.9M | ~14,700 | ~23 MB | ~30 MB | 287 |
| JFB | 10.2M | ~10,100 | ~16 MB | ~21 MB | 1,253 |
| Matthew Henry, full (default) | 32.7M | ~32,400 | ~51 MB | ~66 MB | 1,232 |
| Matthew Henry's Concise (optional) | 3.9M | ~3,900 | ~6 MB | ~8 MB | 1,255 |
| **Total, including optional Concise** | **196.2M** | **~194,000** | **~306 MB** | **~396 MB** | |

Without the optional Concise, the seven default commentaries are about 192.3M characters, about 190,000 pages and about 300–388 MB.

For comparison, the largest book in Folio today is the BSB: 6 MB and 3,769 pages. Calvin would have about twelve times as many pages. None of these files is too large for the PDF format itself; the concern is Folio's and the iPad's memory and the time to read the whole book. Henry Concise, JFB and Barnes are the most likely to work as single files. Calvin and Gill are the most likely to need volumes; full Matthew Henry, Keil & Delitzsch and Clarke are in between.

### Outline limit

- PDF outlines are nested, and the generator already writes nested entries. Folio's `readOutline` in `js/pdfdoc.js` walks them depth-first, recording each entry's depth, down to depth 3 (four levels). It stops after collecting about 401 entries, resolving each entry's destination to a page as it goes.
- The result is cut to 400 again when saved (`js/library.js`, `js/textbook.js`) and when displayed (`js/ui-book.js`, `js/ui-panel.js`). Both contents views render a flat, indented list of every entry they show. So only Barnes would fit today.
- **Change in our fork:** replace all of these 400 limits with one shared limit of **2,000** entries. The existing testaments > books > chapters structure needs three levels, which the reader already supports; the largest commentary needs about 1,255 entries plus a few front-matter entries. Verse-level bookmarks are not needed.
- Make both contents views **collapsible**: show testaments and books, and expand only the current book or the book the reader taps. Render only visible rows, so a large outline stays quick. Add a "Go to book and chapter" picker (book list, then chapter) that jumps straight to the chapter; this is more reliable than relying on links printed inside PDF pages.
- When a book opens, `js/reader.js` already re-reads its outline. Save the full outline back to the book's metadata so books imported earlier lose their truncated saved copy.
- If a PDF somehow exceeds 2,000 entries, show a warning instead of silently hiding the rest. The build fails if a generated commentary would exceed the limit.

### Loading and memory on iPad

- **What is lazy today:** rendering. Folio uses pdf.js, and `js/pdfdoc.js` renders pages one at a time through a serial queue to keep memory flat on iPad. `DOC_OPTS` sets `disableAutoFetch: true`, but that only matters when pdf.js opens a URL.
- **What is not lazy:** the file itself. Folio downloads the whole file, stores it as a Blob, and passes all of its bytes to pdf.js (`openPdf(bytes)`). It never uses pdf.js URL loading or range requests, although the bundled pdf.js has `PDFDataRangeTransport`.
  - Import (`js/library.js`) reads the whole file into an ArrayBuffer and stores a Blob.
  - `openPdf` makes another copy of the bytes before handing them to pdf.js.
  - Opening a book (`js/reader.js`) reads the whole file again. On Chrome and Firefox a painter worker (`js/painter-worker.js`) can open its own copy too.
  - After opening, `BookText.start` in `js/text.js` reads the text of **every page** in the background, waiting 25 ms between pages by default, and keeps the text of all pages in memory and in IndexedDB for search. For Calvin that wait alone is about 19 minutes, before the actual extraction time. The extracted text is at least the size of the commentary (about 47M characters for Calvin), and searching builds another folded copy.
  - The extracted text is saved only when all pages are done, so closing the book earlier means starting over.
- **Changes:**
  - Pass the original ArrayBuffer to pdf.js instead of copying it where the caller no longer needs the buffer, and avoid keeping several copies open. Destroy closed documents promptly.
  - For large books, extract text only for visible pages at first. Start full-text search indexing only when the reader searches, limit it to the current book/Bible book or a range, and save extracted text in chunks so it can resume. Keep only a bounded amount in memory.
  - Store large PDFs in IndexedDB as now, and if the experiment shows memory pressure, read slices of the stored Blob through a custom `PDFDataRangeTransport`, in chunks of 64–256 KB. This lets pdf.js read parts of a local file without loading all of it.
  - Check free browser storage before downloading (`navigator.storage.estimate()`), request persistent storage, and let the reader remove a downloaded book.
  - Test backup and annotated export too: both read whole PDFs (`js/backup.js`, `exportAnnotated` in `js/library.js`).

### Volume experiment

JTS said on 2026-12-29: "We can experiment with volumes." Keep **one PDF per commentary as the default**. Before publishing all commentaries, run the experiment in Phase 4 on **Calvin**, the largest:

1. Build the same complete Calvin text three ways, with the same fonts and layout: (a) one PDF; (b) two volumes, Old Testament (about 46 MB, 29,000 pages) and New Testament (about 28 MB, 17,000 pages); (c) smaller volumes of roughly 10–15 MB, following Calvin's traditional print divisions where practical (for example Law, Psalms, Prophets, Gospels, Epistles).
2. Import each version into Folio on a real iPad in Safari and as a home-screen app, and repeat a shorter check on iPhone and desktop. Run the first pass with the current loader, then again after the memory and indexing changes.
3. Record download and import time, time to open at the beginning and at the last page, time to jump between books, page-turn smoothness, time to search one Bible book, storage used, and any tab reloads or crashes. Check that the contents list reaches every chapter.
4. **Decide from the result.** Proposed rule: the single file passes if it opens within about 5 seconds, turns pages and jumps without noticeable stalls, and survives opening, jumping and searching without the browser reloading the tab. If Calvin passes as one file, ship every commentary as one file. If it fails, apply the smaller volume format only to the commentaries that also fail or are close to failing; check Gill, full Matthew Henry, Keil & Delitzsch and Clarke on the same iPad before deciding those.
5. Record the measurements and the decision in a dated doc. When a commentary is split, group its volumes in a named section on the Commentaries shelf, give each volume its own stable id, and keep annotations anchored to book, chapter and verse so they can be moved if the split changes later.

If the experiment shows that even several smaller volumes are a problem, split along Bible-book boundaries for that commentary only. Do not split everything back into per-Bible-book files.

## 6. Hosting and distribution

- **Repo today:** about 59 MB checked out, 8 MB of it `starter/`. GitHub's repo size is about 64 MB.
- **All proposed PDFs:** roughly 25 MB of Study Engine Bibles, roughly 22–28 MB for Arabic, Spanish and the two Chinese Bibles, plus roughly 306–396 MB of commentaries (including the optional Concise), about 355–450 MB. Private books are not hosted. Committing that would make every clone and deploy heavy.
- **Limits:**
  - GitHub warns about files over 50 MiB and blocks files over 100 MiB in git. Calvin and Gill are expected to exceed 50 MiB, and could come close to 100 MiB with embedded fonts. Full Matthew Henry is also expected to be around or above 50 MiB.
  - Vercel lists a static file upload limit for CLI deployments of 100 MB on Hobby and 1 GB on Pro ([Vercel limits](https://vercel.com/docs/limits)). The whole collection is well over 100 MB, and serving every copy from each deployment adds bandwidth.
  - **GitHub Releases** allows up to 2 GB per file, but is not used for the library (see below).
  - **Vercel Blob** allows up to 5 TB per file; files over 100 MB need multipart upload. Storage and transfer count against the Vercel plan.
- **Chosen hosting:**
  - Keep the existing starter books in the repo as now. Other public Bibles and all commentaries go to external hosting, so the repo and deployments stay small.
  - Use **Vercel Blob** for large public files. It runs on the same platform as Folio. The manifest in the repo holds the versioned URLs, sha256 hashes and sizes.
  - **Why not GitHub Releases:** a download that Folio saves automatically must allow cross-origin requests (CORS). On 2026-12-29, a test request to a public GitHub Release asset supported byte ranges but its final response did not include `Access-Control-Allow-Origin`. JTS chose Vercel Blob. When setting up Blob in Phase 6, verify that its responses allow browser downloads from Folio, in Safari and in the home-screen app.
  - **Setup:** upload only public books. Use versioned Blob paths so a new build does not overwrite a file that a reader already has. Creating the Blob store and setting any production environment variables needs JTS's approval first; keep upload credentials on the server or build machine, never in the browser.
  - **Lazy download:** starter books are copied into the browser's IndexedDB on first visit. Don't auto-add the whole library. Add an "Add books" list (from the manifest) where the reader picks books, volumes or whole shelves; show each file's size and download only chosen books. Download one file at a time, show progress, verify the hash, allow cancelling and retrying, and then keep the book offline.
  - The first full download is still the whole PDF (or volume). Range loading from the host would let a reader start sooner, but offline reading still needs the full file; do not add remote range loading unless the experiment shows it is needed.
  - `sw.js` caches same-origin responses it fetches. Keep large external downloads out of that cache, and do not add large PDFs to its install list, so the same file is not stored twice.
  - Generate-on-demand in the browser is not needed: building a 46,000-page PDF on an iPad would be worse than downloading it.
- Phone and tablet storage: a reader who adds everything would hold about 355–450 MB in IndexedDB, plus extracted search text. One PDF per commentary means a reader downloads the whole commentary even to read one Bible book. Show the size before downloading.

## 7. Shelf layout

Folio shelves can have named sections.

| Shelf | Sections | Books |
|---|---|---|
| Bibles (exists) | English | BSB (exists), WEB |
| | Hebrew | Modern Hebrew Bible, Salkinson–Ginsburg NT; Hebrew Living NT only on JTS's devices after local import |
| | Greek & Hebrew originals | Westminster Leningrad Codex, Byzantine Greek NT, TAHOT, TAGNT |
| | Arabic | Smith–Van Dyck |
| | Spanish | Reina-Valera 1909 |
| | Chinese | Chinese Union Version, simplified and traditional |
| | Sinhala | 1938 Sinhala Bible only on JTS's devices after local import |
| Commentaries (new) | English; one section per commentary only if it has several volumes | Full Matthew Henry (default), Henry Concise (optional extra), Keil & Delitzsch, JFB, Calvin, Gill, Barnes, Clarke: one book each, unless the volume experiment splits a large one |
| Devotions (exists) | | Morning and Evening (exists) |
| Sermon Notes (exists) | | Sermon Notes (exists) |

Existing users: the starter loader (`js/starter.js`) adds missing starter books by title and never replaces books or marks. A new flag (e.g. `folio.starter.v3`) can add the new shelves without touching what is there. New books should be opt-in through "Add books", not auto-downloaded.

## 8. Phases and effort

| Phase | Work | Effort |
|---|---|---|
| 0 | This plan, reviewed by JTS | done (PR #2 merged) |
| 1 | Pipeline skeleton: manifest, readers, license gate (refuse anything not PD/CC0/CC BY), attribution on title pages and in credits, build report, checks. Rebuild BSB unchanged as a regression check. **World English Bible.** **Early Arabic and Hebrew font/RTL spike:** one sample chapter of the Arabic Van Dyck Bible and of pointed Hebrew; test Noto fonts, joining, vowel points, bidi, page direction, and copying/searching extracted text. Compare ReportLab with HarfBuzz against another typesetter, and choose PDF or fallback for these scripts. | 2–3 days |
| 2 | Hebrew and Greek Bibles: Greek font sample first, then HebMod, Salkinson–Ginsburg, OSHB, BYZ, TAHOT and TAGNT with attribution, building on the Phase 1 spike. Private local generation and import for the Hebrew Living NT, with checks that it stays out of public builds. | 3–3.5 days |
| 3 | Spanish, Arabic and Chinese Bibles, plus the **private** Sinhala Bible through the same local-import path. Spike Chinese and Sinhala samples before building those books; use only local Sinhala sample phrases for public testing. | 2–3.5 days |
| 4 | Large-book support and **volume experiment**: shared 2,000-entry limit, collapsible contents, book/chapter picker, reduced memory copies, on-demand search indexing. Build Calvin as one file and as volumes, test on iPad, and decide which commentaries, if any, to split. | 2–3 days |
| 5 | Commentaries: **full Matthew Henry** as the first commentary, then the other HelloAO commentaries (finalizing Calvin), and Matthew Henry's Concise as an optional extra, using the format chosen in Phase 4, with verse references and nested bookmarks; Hebrew/Greek quotes. | 3–4 days |
| 6 | Hosting and "Add books": set up **Vercel Blob** after JTS approves the setup, verify CORS, publish public PDFs, manifest URLs and hashes, lazy download, storage checks, new shelves and sections, upgrade flag. | 2–3 days |
| 7 | Review all seven languages on iPhone/iPad and desktop (private Sinhala and Hebrew Living NT only on JTS's devices), credits, fixes. | 1–1.5 days |

Total: roughly **15–21.5 working days** of agent work, in small PRs per phase. The previous Phases 1 and 2 are combined into Phase 1, moving Arabic and Hebrew ahead of the other script tests; the remaining script samples move to the phases that need them. Full Matthew Henry reuses the HelloAO commentary reader and private Sinhala reuses the private import path, so the overall estimate stays the same; the extra commentaries mainly add build time and storage.

| Previous phase | Current phase |
|---|---|
| 1 and 2 | 1 (with the Greek, Chinese and Sinhala samples moved to 2 and 3) |
| 3 | 2 |
| 4 | 3 |
| 5 | 4 |
| 6 | 5 |
| 7 | 6 |
| 8 | 7 |

Later, outside these phases: trace the provenance and rights of the 1938 Sinhala text before considering a public Sinhala release (section 3).

## 9. Adding texts later

Add a manifest entry (source, license, attribution, language, shelf) and run the pipeline. The license gate blocks anything not allowed on the public site. New HelloAO commentaries or Bibles only need an id. Study Engine and Folio can share the manifest format so a text added to one can be offered in the other. Languages other than the seven first-release languages wait until after this release.

## 10. Relation to Folio Neon sync

Folio keeps books and marks in IndexedDB today. A future Neon sync should sync the list of library books by **manifest id and sha256**, not the PDF bytes: each device downloads a library book from its hosted URL when needed. Marks and ink sync by book id plus page or word position, so regenerated PDFs must keep stable ids, and a changed layout needs a version so marks can be remapped (Folio already remaps marks for books it typesets). Private or CC BY-SA books are excluded from sync by default and stay on the devices where JTS imported them.

## 11. Risks

- **Hebrew rendering:** vowel points, cantillation and RTL in ReportLab may need extra work; fallback is Folio's typesetter via EPUB.
- **Arabic and Sinhala shaping:** ReportLab's shaping may be wrong for these scripts; fallback is Chromium, WeasyPrint or Typst.
- **Sinhala license:** no clearly licensed source found yet; Sinhala is a private on-device book for now. A public release needs the later provenance and rights check.
- **Commentary size:** about 194,000 pages in total, including the optional Concise; a single Calvin or Gill PDF may be too heavy for an iPad even after loader changes. The Phase 4 experiment decides whether to use volumes.
- **Outline limit:** 400 entries per book today; all commentaries except Barnes need the raised limit and collapsible contents.
- **Hosting CORS:** Vercel Blob is chosen; verify its CORS headers from Folio before publishing large files.
- **Source drift:** HelloAO or bundled texts can change; pin versions and hashes.
- **Licenses:** Sefaria/GetBible unsettled; SBL Greek on Sword Web is let through without a license check. Keep all of them out.
- **Public repo:** qiqstart/folio-reader is public, so every hosted file and every commit is public. Keep the Hebrew Living NT and the private Sinhala Bible entirely outside it and out of Vercel Blob.
- **Device storage and first load:** don't auto-download the library.

## 12. Open questions for JTS

1. Should Easton's dictionary and Daily Light be added later as extras?

## Decisions

- 2026-12-29: JTS chose the scope: all the Bibles, versions and commentaries Study Engine already has.
- 2026-12-29: Hebrew Living NT (CC BY-SA 4.0): a private book on JTS's own devices only, never on the public site.
- 2026-12-29: include TAHOT and TAGNT (STEPBible, CC BY 4.0) with attribution.
- 2026-12-29: one PDF per commentary.
- 2026-12-29: JTS: "We can experiment with volumes." Test large commentaries as single files and as volumes, and decide from the result.
- 2026-12-29: JTS: "For now focus on English Greek Hebrew Arab Spanish Chinese Sinhala." The first release covers these seven languages; commentaries remain English.
- 2026-12-29 18:20 (Asia/Amman): Sinhala is for now a private book on JTS's devices only, using the same local-import path as the Hebrew Living NT. Tracing the provenance and rights of the 1938 Sinhala text in `qiqstart/sinhala-bible-reader` is later work, required before any public release.
- 2026-12-29 18:20 (Asia/Amman): the full Matthew Henry commentary is the default; Matthew Henry's Concise is an optional extra.
- 2026-12-29 18:20 (Asia/Amman): host large files on Vercel Blob, because GitHub Release assets returned no CORS header.
- 2026-12-29 18:20 (Asia/Amman): JTS approved starting Phase 1: pipeline skeleton, manifest and license gate, the World English Bible, and an early Arabic and Hebrew font/RTL spike.
