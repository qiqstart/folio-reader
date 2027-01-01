Status: current as of 2027-01-01

# Issue #28 — Strong's word study for Hebrew and Greek Bibles

- Built per-book Strong's sidecars for OSHB (39 books, 98.05% coverage, 1.04 MB gz), TAHOT (39 books, 100.00%, 1.13 MB gz), BYZ (27 books, 100.00%, 0.52 MB gz), and TAGNT (27 books, 100.00%, 0.51 MB gz).
- Added RTL Hebrew x-coordinate character reordering and proclitic prefix fallback in `js/strongs.js` so long-pressing pointed Hebrew words (including maqqef-joined and prefixed words) resolves reliably against logical sidecar tokens.
- Verified with unit tests (`test_strongs.py`, `test_edition_safety.mjs`) and headless Chrome iPad touch long-press checks on all four Bibles.
