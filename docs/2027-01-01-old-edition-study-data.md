Status: current as of 2027-01-01

# Study data for earlier BSB and WEB editions (#27)

## Problem

JTS reported that long-pressing a word in the BSB shows no Strong's pill. Since #25, `lookupPickedWord` (`js/strongs.js`) and the cross-reference loader (`js/links.js`) only use a sidecar when the SHA-256 of the stored PDF equals the current starter PDF. The #18 layout migration and the v4 migration keep the stored PDF of any copy that was opened, marked, bookmarked or moved, so a reader who used the BSB before #24 still has a 3,769-page edition. Its hash never matches, so the pill stays hidden and verse taps show no cross-references.

## Published editions

| PDF | commit | pages | SHA-256 |
|---|---|---|---|
| BSB, original starter | 0105da8 | 3,769 | 4251c706…0864 |
| BSB, with cross-reference links | 9635c5a | 3,769 | f31a5df9…1898 |
| BSB, layout rebuild before links | 877c724 | 3,768 | 711ea56e…fc0b |
| BSB, current | 4ee7145 | 3,768 | 9763c6bf…0d5 |
| WEB, first full WEB | 30dd274 | 3,474 | 8478e1d5…a752 |
| WEB, with cross-reference links | 9635c5a | 3,474 | 735ad445…b089 |
| WEB, layout rebuild before links | 877c724 | 3,474 | 2180e33d…37d7 |
| WEB, current | 4ee7145 | 3,474 | 3a007231…2c31 |

Adding cross-reference links did not move any words: extracted word boxes are identical between each pair. The layout rebuild did move words.

## Change

- `library/strongs/bsb-pre-layout/`: Strong's sidecars built with `scripts/library/strongs_sidecar.py` from the 0105da8 BSB.
- `library/xrefs/bsb-pre-layout-verses.json` and `web-pre-layout-verses.json`: verse maps extracted from the pre-layout PDFs with `scripts/library/xrefs.extract_verse_positions` (no PDF rewritten).
- `library/strongs/bsb/index.json` gains `editions`: earlier PDF hashes, each pointing at the sidecar directory for that layout. A different directory's index is checked against `indexSha256`, and chunks against their own hashes.
- `library/xrefs/{bsb,web}-edition.json` gain `editions`: earlier PDF hashes, each pointing at the verse map for that layout, checked against `versesSha256`.
- A PDF whose hash is not listed still gets no Strong's or cross-reference data, as #25 intended.
- No stored PDF, mark, bookmark or reading position is changed.

When the starter BSB or WEB is rebuilt again, add the outgoing PDF hash to these `editions` lists (pointing at the sidecar directory for its layout) so readers who keep it keep their study tools.

## Decisions

- 2027-01-01: JTS reported BSB Strong's not working and said "Yes go ahead" to adding Strong's for Hebrew and Greek. This change covers the BSB edition problem only.

## Hebrew and Greek earlier editions (after #29)

PR #29 added Strong's for OSHB, TAHOT, BYZ and TAGNT, bound to the current PDFs. Earlier PDFs published on main:

| Bible | commit | pages | SHA-256 | vs current word boxes |
|---|---|---|---|---|
| OSHB (hebrew-ot-wlc.pdf) | 979fe14 | 1,945 | f1301d4f…447a | different layout (current 1,976 pages) |
| TAHOT (hebrew-ot-tahot.pdf) | 979fe14 | 2,047 | f721c75a…af61 | different layout (current 2,062 pages) |
| BYZ (greek-nt-byz.pdf) | 7a6c5dc | 934 | 6fefa2a5…5416 | different layout (current 893 pages) |
| BYZ (greek-nt-byz.pdf) | 536064b | 893 | 123ee41b…c132 | same page count, words moved on 892 pages |
| TAGNT (greek-nt-tagnt.pdf) | 7a6c5dc | 917 | 734d7562…b904 | different layout (current 871 pages) |
| TAGNT (greek-nt-tagnt.pdf) | 536064b | 871 | cec98422…c3cad | same page count, words moved on 866 pages |

None of them matches the current layout, so each would need its own sidecar set. Generated sizes: BYZ about 2.6 MB per earlier layout, TAGNT about 2.6 MB per earlier layout, OSHB about 5.1 MB and TAHOT about 6.4 MB for the current layout. With the BSB/WEB data already added here (about 11.6 MB), adding them would exceed the 15 MB budget for this change. Also, the generalized `strongs_sidecar.py` produced empty sidecars for the pre-layout Hebrew PDFs (0 books), so those need builder work first. This change therefore covers BSB and WEB only; the Hebrew and Greek earlier editions stay without Strong's, as on current main.
