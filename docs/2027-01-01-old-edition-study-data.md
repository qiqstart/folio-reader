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
