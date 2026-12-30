Status: current as of 2026-12-30

# PDF layout fixes and readers' marks (2026-12-30)

Issue: qiqstart/folio-reader#18. JTS asked that each new Bible book start on its own page, and that punctuation stay with the word it belongs to (with the previous word usually, or with the next word for an opening quote).

## What changed in the PDFs

The builders now start every Bible book at the top of a new page, and they tie punctuation and verse numbers to the neighbouring word (a no-break space in the ReportLab builders, U+2060 WORD JOINER in the Chrome builders). The rebuilt files are the BSB, WEB and Morning and Evening starters, and the library Bibles: Greek BYZ and TAGNT, Hebrew WLC, TAHOT, Modern Hebrew and Salkinson–Ginsburg, Arabic Van Dyck, and Chinese Union simplified and traditional. The Spanish Reina-Valera 1909 text came out the same, apart from the PDF date stamp, so the committed Spanish file is unchanged.

Page numbers moved in most of these editions. Reader marks, highlights, notes, bookmarks and the reading position are stored by page number, in coordinates relative to the page. Putting the new PDF under an existing copy would move those marks onto the wrong pages.

## How existing marks are protected

Stored books are copies in IndexedDB. Folio does not replace a stored PDF just because the file on the server changed, so every reader who already has a copy keeps the old edition and their marks stay where they were.

A new one-time migration, `migrateLayoutEdition` in `js/starter.js` (flag `folio.layout.18`), then offers the rebuilt edition only to a stored copy that has nothing tied to a page:

- no pen marks, highlights or notes;
- no bookmarks or page numbering set by hand;
- the reading position is still at the start. Hebrew and Arabic books read from right to left start at the other end, so the start is determined for each book's direction.

Such a copy is replaced in place, keeping its book id, shelf, direction and section. Right-to-left page counts, starting positions and contents entries are updated for the new PDF, and cached page numbers are read again. The latest bookmarks, reading position and marks are checked in the same IndexedDB transaction that writes the replacement, so a change made in another tab prevents the upgrade. A copy with any marks, bookmarks or a reading position is left exactly as it is. New readers import the rebuilt files directly. Books in the bin are not touched.

This migration does not move marks to the new pages. A reader who keeps an old copy continues to see the old layout in that copy.

A new book id was not used. Marks are keyed by book id, so a second id would show the same Bible twice on the shelf and would not move anyone's marks. Replacing only unused copies gives the same protection without a duplicate.

## Open PR #19

PR #19 adds cross-reference link annotations to the BSB and WEB starters. Its `migrateStarterV4` replaces a stored BSB or WEB only when the page count matches, and keeps the marks. This rebuild changes the BSB page count (3769 to 3768) and the layout of both. Whichever of #18 and #19 merges second must regenerate the link annotations and verse maps on the rebuilt PDFs. If #19's migration has already given a reader the linked edition, this migration leaves that copy alone when it has marks, bookmarks or a reading position. An unused copy may be replaced by the layout edition, which would drop the links until #19 is regenerated. After both are merged, regenerate the links on the layout editions so new and unused copies get both changes.

PR #19's migration only compares page counts. WEB stays at 3474 pages even though its layout changes, so if #19 merges later its migration must not replace retained old WEB copies that have marks. The second merge should preserve both migrations.

PR #20 builds BSB Strong's sidecars keyed by page number. Those sidecars also need to be regenerated for the rebuilt BSB.

Open PRs #17, #19, #20, #21 and #23 also change sw.js. This branch bumps the service-worker version to b6207429f369-layout18 so readers pick up the new js/starter.js and js/store.js. The later merge should keep one version string that differs from the previous one.

## Decisions

- 2026-12-30: JTS asked for each new Bible book to start on its own page, and for punctuation to stay attached to the previous word, or to the next word for an opening quote.
- The upgrade behavior above is the implementation's choice to protect existing marks. JTS can decide later whether to add a way to transfer marks to the rebuilt edition.
