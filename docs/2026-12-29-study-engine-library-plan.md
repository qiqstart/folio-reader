Status: proposal

# Plan: every Study Engine Bible and commentary on Folio's shelves

Date: 2026-12-29
Issue: qiqstart/folio-reader#1
Source: JTS, 2026-12-29: "Can you help me develop a plan to include all my books on folio?" Scope he chose: "All the Bibles, versions and commentaries Study Engine already has."

This is a plan only. Nothing here is built yet.

## 1. Summary

- Study Engine (at `main` f877664, which includes PR #85) has **10 Bible texts** in its own list (7 bundled, plus ESV, Sefaria and GetBible fetched live) and **7 commentaries** (Matthew Henry's Concise bundled, plus 6 from HelloAO). Sword Web can add more Bibles and commentaries from an optional private server.
- **Proposed for the public Folio site:** 8 Bible texts (BSB, already there, plus 7 new: WEB, OSHB, TAHOT, BYZ, TAGNT, HebMod, Salkinson–Ginsburg) and 7 commentaries (Henry Concise, Keil & Delitzsch, JFB, Calvin, Gill, Barnes, Clarke). All are public domain, or CC BY 4.0 with attribution printed in the book.
- **Held back:** the Hebrew Living New Testament (CC BY-SA 4.0). Under Study Engine #29, CC BY-SA may be cached on a device with attribution, but the Folio site is public.
- **Excluded:** ESV (copyrighted, the reader's own key), Sefaria and GetBible (fetched live, license not settled), Sword Web modules (optional private server), lexicons and morphology tables (not books), and Easton's dictionary and the devotions (outside the chosen scope, easy to add later).
- **Size:** the English Bibles are small. The commentaries are large: about 160 million characters in total, which at the BSB PDF's density is roughly 250 MB of PDF and about 160,000 pages. So commentaries should be **one PDF per Bible book**, **not committed to git**, and **downloaded only when a reader adds them**.
- **Main technical gap:** the current generator uses the built-in Times fonts (WinAnsi only) and drops every other character. Hebrew and Greek Bibles, and the Hebrew and Greek quoted in Keil & Delitzsch, Barnes and Clarke, need embedded Unicode fonts and right-to-left layout.

## 2. Inventory

Sizes are measured from the repo or from the HelloAO API on 2026-12-29. "PDF est." scales the BSB starter PDF (3.81M characters of text, 3,769 pages, 5.95 MB), so about 990 pages and 1.6 MB per million characters. Treat these as rough.

### Bibles and original-language texts

| Id | Name | Language | Where Study Engine gets it | License | Source size | PDF est. | Decision for public Folio |
|---|---|---|---|---|---|---|---|
| BSB | Berean Standard Bible | English | Bundled `public/canon/BSB` (66 books); HelloAO `BSB` | Public domain (CC0 dedication 2023) | 3.8M chars | 6.0 MB, 3,769 pp (actual) | **Already on Folio** |
| WEB | World English Bible | English | Bundled `public/canon/WEB` (66) | Public domain | 4.8M chars | ~7.5 MB, ~4,700 pp | **Include** |
| OSHB | Westminster Leningrad Codex (Open Scriptures) | Biblical Hebrew, pointed, RTL | Bundled `public/canon/OSHB` (39) | Text public domain; lemma/morphology CC BY 4.0 (Genesis 1 only) | 2.8M chars | ~4.5 MB | **Include** the text; leave morphology out |
| TAHOT | STEPBible Translators Amalgamated Hebrew OT | Biblical Hebrew, pointed, RTL | Bundled `public/canon/TAHOT` (39) | CC BY 4.0 | 3.0M chars of text (24.7 MB JSON with word data) | ~5 MB | **Include** the reading text with STEPBible attribution, or skip as a near-duplicate of OSHB (question for JTS) |
| BYZ | Robinson–Pierpont Byzantine Textform | Greek, LTR | Bundled `public/canon/BYZ` (27) | Public domain | 0.85M chars | ~1.4 MB | **Include** |
| TAGNT | STEPBible Translators Amalgamated Greek NT | Greek, LTR | Bundled `public/canon/TAGNT` (27) | CC BY 4.0 | 0.83M chars of text (7.5 MB JSON with word data) | ~1.4 MB | **Include** the reading text with attribution, or skip as a near-duplicate of BYZ (question for JTS) |
| HEBMOD | Modern Hebrew Bible (eBible heb, incl. Delitzsch NT) | Hebrew, unpointed, RTL | Bundled `public/canon/HEBMOD` (66) | Public domain | 2.0M chars | ~3.3 MB | **Include** |
| HEBSG | Salkinson–Ginsburg Hebrew NT (1886) | Hebrew, pointed, RTL | Bundled `public/canon/HEBSG` (27) | Public domain | 0.92M chars | ~1.5 MB | **Include** |
| HEBLB | Hebrew Living New Testament (Biblica) | Hebrew, RTL | Bundled `public/canon/HEBLB` (27) | CC BY-SA 4.0, © Biblica | 0.71M chars | ~1.2 MB | **Hold back** from the public site (#29: on-device only) |
| ESV | English Standard Version | English | Live from Crossway with the reader's own API key, max 500 verses kept | Copyrighted | n/a | n/a | **Exclude** |
| SEFARIA | Sefaria Hebrew Tanakh | Biblical Hebrew | Live per chapter from sefaria.org | Reported "Public Domain", not treated as cleared | n/a | n/a | **Exclude** (also duplicates OSHB) |
| GETBIBLE | GetBible Modern Hebrew | Hebrew | Live per chapter from api.getbible.net | License field empty | n/a | n/a | **Exclude** (also duplicates HebMod) |
| sword:* | Sword Web Bibles | Any | Optional private Sword server the reader sets up | Only PD/CC0 modules are offered (SBL Greek is let through without a license check) | n/a | n/a | **Exclude for now**; later, only named PD/CC0 modules |

### Commentaries

| Id | Name | Language | Where Study Engine gets it | License | Source size | PDF est. | Decision |
|---|---|---|---|---|---|---|---|
| MHCC | Matthew Henry's Concise Commentary (default) | English | Bundled `public/canon/MHCC` (66 books, one text per chapter) | Public domain | 3.9M chars | ~6 MB, ~3,900 pp | **Include** |
| keil-delitzsch | Keil & Delitzsch (OT) | English, with Hebrew and Greek quotes | HelloAO `/api/c/keil-delitzsch` (39 books) | Public domain | 22.6M chars (24.4 MB JSON) | ~35 MB, ~22,000 pp | **Include** |
| jamieson-fausset-brown | Jamieson-Fausset-Brown | English | HelloAO (66) | Public domain | 10.2M chars (11.8 MB) | ~16 MB, ~10,000 pp | **Include** |
| john-calvin | John Calvin's Commentaries | English | HelloAO (48 books) | Public domain | 46.8M chars (47.6 MB) | ~73 MB, ~46,000 pp | **Include** |
| john-gill | John Gill | English | HelloAO (66) | Public domain | 45.4M chars (47.6 MB) | ~71 MB, ~45,000 pp | **Include** |
| barnes | Barnes' Notes (NT) | English, with Greek quotes | HelloAO (27) | Public domain | 14.9M chars (15.5 MB) | ~23 MB, ~15,000 pp | **Include** |
| adam-clarke | Adam Clarke | English, with Hebrew and Greek quotes | HelloAO (66) | Public domain | 19.7M chars (21.2 MB) | ~31 MB, ~19,000 pp | **Include** |
| sefaria | Sefaria commentaries (e.g. Rashi) | Hebrew/English | Live per verse, kept in memory only | Per text; API terms not reviewed | n/a | n/a | **Exclude** |
| sword:* | Sword Web commentaries | Any | Optional private Sword server | PD/CC0 only | n/a | n/a | **Exclude for now** |

### Other Study Engine texts (outside the chosen scope, listed so nothing is missed)

| Id | Name | License | Note |
|---|---|---|---|
| EASTON | Easton's Bible Dictionary (3,961 entries, `public/canon/easton.json`) | Public domain | Reference book, not a Bible or commentary. Could go on a later "Reference" shelf. |
| DODSON, TBESG, TBESH, HEBSTRONG | Lexicons | PD, CC BY 4.0, CC BY-SA 4.0 (HebStrong) | Word-study data, not books. Out. |
| TAHOT/TAGNT word data, OSHB morphology | Morphology | CC BY 4.0 | Study data, not books. Out. |
| Devotions | Spurgeon's Morning and Evening, Daily Light, My Utmost for His Highest | Spurgeon and Daily Light public domain; Utmost read live from utmost.org | Spurgeon is already on Folio. Daily Light could join the Devotions shelf later. |
| Library imports | PDFs/EPUBs the reader adds in Study Engine | Varies | Personal files, excluded by JTS's scope. |
| Sinhala, Chinese | none | n/a | Study Engine has no Sinhala or Chinese Bible text. Those live in separate repos. |

No GPL code is involved: the plan reads Study Engine's data files and public APIs only, and copies no code from sword-study-server.

## 3. License decisions

Rule for the public Folio site: public domain or CC0, or CC BY with the attribution printed on the book's copyright page and listed in `starter/ATTRIBUTION.txt`. CC BY-SA only on a device, with attribution (#29). Nothing NC, ND or copyrighted.

- **Public domain, include:** BSB, WEB, OSHB text, BYZ, HebMod, Salkinson–Ginsburg, MHCC, and the six HelloAO commentaries.
- **CC BY 4.0, include with attribution:** TAGNT and TAHOT reading texts ("TAGNT / TAHOT, STEP Bible (stepbible.org), CC BY 4.0"). Only the running text goes in; the word-level morphology stays out.
- **CC BY-SA 4.0, hold back:** Hebrew Living NT. Options: leave it out; or let JTS import it himself on his own device; or, later, a private per-user library once Folio has accounts. Needs JTS's decision.
- **Excluded:** ESV, Sefaria, GetBible, Sword Web modules, lexicons, morphology.

## 4. Conversion pipeline

### What exists

`scripts/build-starter-pdfs.py` (run with `uv run --with reportlab python3 scripts/build-starter-pdfs.py`) builds the BSB PDF:

- Downloads HelloAO `/api/BSB/books.json` and each `/api/BSB/{book}/{chapter}.json`, cached in `/tmp/bsb-cache`.
- Uses the chapter `content` items: `heading`, `hebrew_subtitle`, `line_break`, and `verse` with poem levels. That is where paragraphs, section headings and line-by-line poetry come from. (Study Engine's bundled JSON is plain verse strings, and its ingest strips the ¶ marks, so it has no paragraph data.)
- 5.5 × 8.5 in pages, 13.5 pt Times, cover page, running headers, page numbers, testament divider pages.
- Bookmarks through a `Marker` flowable and `afterFlowable`. Folio's contents list shows at most **400 outline entries** (`js/ui-book.js`), so the BSB PDF bookmarks testaments, books and a few Psalm landmarks only.
- `sanitize_winansi` keeps only cp1252 characters, because the fonts are the built-in Times family.

### Proposed design

Turn the script into a small pipeline, `scripts/library/`, driven by one manifest, `library/manifest.json`:

1. **Manifest entry per book:** id, title, author, language, direction, shelf, section, license, attribution, source (bundled path or API URL), layout (`bible` or `commentary`), split (`whole` or `per-book`), output file name, and after building: sha256, bytes, pages.
2. **Readers** that produce one normalized stream of blocks (heading, paragraph break, verse, poetry line, note):
   - `helloao-bible`: BSB and WEB from HelloAO structured chapters (paragraphs and poetry). HebMod and OSHB/WLC are also on HelloAO (`heb_mod`, `hbo_wlc`) if their structure is better than the bundled files.
   - `bundled-bible`: Study Engine `public/canon/<ID>/<Book>.json` verse arrays, for BYZ, TAGNT, HEBSG, and any Hebrew text not on HelloAO. Poetry is laid out by verse line using Study Engine's poetry book list (`src/study/poetry.ts`: Psalms, Proverbs, Song, Lamentations and listed songs).
   - `helloao-commentary`: `/api/c/{id}/complete.simple.json`. Each item is `{type: "verse", number, text}`, keyed to the verse where the note starts (notes can cover a range, e.g. verses 1–5 before the next note at 6). Books and chapters can carry an `introduction`. Text has line breaks inside notes.
   - `bundled-commentary`: MHCC, one text per chapter with "Chapter Outline", "Verses 1-2" headings.
3. **Layout: Bible.** Same as the BSB PDF: paragraphs, headings, poetry lines, verse numbers as superscripts.
4. **Layout: commentary.** One PDF per Bible book. Book introduction, then each chapter with a "Chapter N" heading and a bookmark; each note starts with its verse reference in bold (e.g. **1:1** or **1:1–5**), then the note text. Chapter introductions in italic. Keeps the outline small (one entry per chapter).
5. **Fonts and scripts.**
   - Embed OFL fonts with ReportLab TTFonts, subset: a serif for Latin and Greek (e.g. Noto Serif), and a Hebrew serif with marks (e.g. Noto Serif Hebrew or SBL Hebrew). Folio's own bundled fonts are OFL too, but they are stored in Folio's internal format, so use the upstream TTF files.
   - Hebrew right-to-left: apply the Unicode bidi algorithm (`python-bidi`) and keep vowel points and accents attached to their letters. Check pointed text (OSHB, Salkinson) and cantillation carefully.
   - Mixed text: Hebrew or Greek quotes inside English commentary (Keil & Delitzsch has about 450,000 non-Latin characters, Clarke about 180,000, Barnes about 23,000 Greek). Use font fallback per run, and bidi for the Hebrew runs.
   - Barnes has 68 replacement characters (U+FFFD) in the source. Leave them out or mark them, and list them in the build report.
   - Stop dropping characters silently: the build fails if a glyph is missing.
6. **Checks per output:** page count, file size, outline count ≤ 400, every book and chapter present, text extraction spot-checks (first and last verse of each book), rendered page images of Genesis 1, Psalm 23, and a Hebrew and a Greek page for review.
7. **Reproducible:** pin source versions (HelloAO sha256 from its catalogue, Study Engine commit), so a rebuild gives the same file unless the source changed.

### Alternative for Hebrew and Greek

Folio can already make books from EPUB or text with its own typesetter (`js/textbook.js`, `js/type/`), which has Hebrew and Greek faces and right-to-left handling (`js/type/rtl.js`). Hebrew and Greek Bibles could ship as EPUB and be typeset on the device. Recommendation: try the PDF route first so every starter book behaves the same, and fall back to EPUB if Hebrew marks or RTL come out poorly in ReportLab. Decide in the spike in Phase 2.

## 5. Hosting and size

- **Repo today:** about 59 MB checked out, 8 MB of it `starter/`. GitHub's repo size is about 64 MB.
- **All proposed PDFs:** roughly 25 MB of Bibles plus roughly 255 MB of commentaries, about 280 MB. Committing that would make every clone and deploy heavy, and Calvin or Gill as one whole-commentary PDF could approach GitHub's 50 MB warning per file.
- **Proposal:**
  - Keep small, core books in the repo as now: the Bibles and Henry's Concise (about 30 MB total).
  - Put commentary PDFs (per Bible book, a few hundred files, each small) in **GitHub Releases** on qiqstart/folio-reader, or in **Vercel Blob**. Releases are free, versioned and need no new service; Vercel Blob serves from the same platform. Either way the manifest in the repo holds the URLs and hashes.
  - **Lazy download:** starter books are copied into the browser's IndexedDB on first visit. Don't auto-add the whole library. Add an "Add books" list (from the manifest) where the reader picks books or whole shelves; only chosen books are downloaded.
  - Generate-on-demand (build a PDF in the browser from source JSON) is possible but adds complexity; not needed if per-book PDFs are small.
- Phone storage: a reader who adds everything would hold about 280 MB in IndexedDB. Per-book commentaries let them add only what they study.

## 6. Shelf layout

Folio shelves can have named sections.

| Shelf | Sections | Books |
|---|---|---|
| Bibles (exists) | English | BSB (exists), WEB |
| | Hebrew | Modern Hebrew Bible, Salkinson–Ginsburg NT, (Hebrew Living NT only if JTS allows) |
| | Greek & Hebrew originals | Westminster Leningrad Codex, Byzantine Greek NT, (TAHOT, TAGNT if wanted) |
| Commentaries (new) | one section per commentary, or per Bible book | Henry Concise, Keil & Delitzsch, JFB, Calvin, Gill, Barnes, Clarke, each split per Bible book |
| Devotions (exists) | | Morning and Evening (exists) |
| Sermon Notes (exists) | | Sermon Notes (exists) |

Per-book commentary PDFs mean many spines (up to about 66 per commentary). Sections keep them tidy. If that is too many books, an alternative is one PDF per commentary per testament, if it stays within size and outline limits.

Existing users: the starter loader (`js/starter.js`) adds missing starter books by title and never replaces books or marks. A new flag (e.g. `folio.starter.v3`) can add the new shelves without touching what is there. New books should be opt-in through "Add books", not auto-downloaded.

## 7. Phases and effort

| Phase | Work | Effort |
|---|---|---|
| 0 | This plan, reviewed by JTS | done (this PR) |
| 1 | Pipeline skeleton: manifest, readers, license gate (refuse anything not PD/CC0/CC BY), build report, checks. Rebuild BSB unchanged as a regression check. | 1–1.5 days |
| 2 | English: WEB Bible. Spike Hebrew/Greek fonts and RTL (one chapter each of OSHB and BYZ), choose PDF vs EPUB. | 1–2 days |
| 3 | Hebrew and Greek Bibles: HebMod, Salkinson–Ginsburg, OSHB, BYZ, and TAHOT/TAGNT if wanted. | 2–3 days |
| 4 | Commentaries: MHCC, then the six HelloAO commentaries, per Bible book, with verse references and chapter bookmarks; Hebrew/Greek quotes. | 3–4 days |
| 5 | Hosting and "Add books": publish commentary PDFs to Releases or Blob, manifest URLs and hashes, lazy download, new shelves and sections, upgrade flag. | 2–3 days |
| 6 | Review on iPhone/iPad and desktop, attribution page, fixes. | 1 day |

Total: roughly 10–14 working days of agent work, in small PRs per phase.

## 8. Adding texts later

Add a manifest entry (source, license, attribution, shelf) and run the pipeline. The license gate blocks anything not allowed on the public site. New HelloAO commentaries or Bibles only need an id. Study Engine and Folio can share the manifest format so a text added to one can be offered in the other.

## 9. Relation to Folio Neon sync

Folio keeps books and marks in IndexedDB today. A future Neon sync should sync the list of library books by **manifest id and sha256**, not the PDF bytes: each device downloads a library book from its hosted URL when needed. Marks and ink sync by book id plus page or word position, so regenerated PDFs must keep stable ids, and a changed layout needs a version so marks can be remapped (Folio already remaps marks for books it typesets). Private or CC BY-SA books would only sync inside a signed-in user's own library, never to the public site.

## 10. Risks

- **Hebrew rendering:** vowel points, cantillation and RTL in ReportLab may need extra work; fallback is Folio's typesetter via EPUB.
- **Commentary size:** about 160,000 pages in total; per-book files and lazy download keep it manageable.
- **Outline limit:** 400 entries per book in Folio; per-book commentary PDFs and book-level Bible bookmarks stay under it.
- **Source drift:** HelloAO or bundled texts can change; pin versions and hashes.
- **Licenses:** Sefaria/GetBible unsettled; SBL Greek on Sword Web is let through without a license check. Keep all of them out.
- **Public repo:** qiqstart/folio-reader is public, so every hosted file is public.
- **Device storage and first load:** don't auto-download the library.

## 11. Open questions for JTS

1. Hebrew Living NT (CC BY-SA): leave it out of public Folio, or make it a private book only on your devices?
2. TAHOT and TAGNT: include them, or skip them as near-duplicates of the Leningrad Codex and the Byzantine text?
3. Commentaries: one PDF per Bible book (recommended), or one PDF per commentary?
4. Matthew Henry: the Concise commentary Study Engine bundles (proposed), or also the full Matthew Henry, which HelloAO has as public domain but Study Engine does not offer?
5. Hosting for the large commentary files: GitHub Releases or Vercel Blob?
6. Should Easton's dictionary and Daily Light be added later as extras?

## Decisions

- 2026-12-29: JTS chose the scope: all the Bibles, versions and commentaries Study Engine already has. Other decisions pending.
