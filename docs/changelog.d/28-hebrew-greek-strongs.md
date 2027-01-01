#28 — Add Strong's word study to Hebrew (OSHB, TAHOT) and Greek (BYZ, TAGNT) Bibles:

- Generalized `js/strongs.js` and `scripts/library/strongs_sidecar.py` to support multiple Bibles across Latin, RTL Hebrew, and polytonic Greek scripts, reusing the single lazy-loaded STEPBible lexicon (`library/strongs/lexicon.json`).
- Generated lazy-loaded per-book Strong's sidecars under `library/strongs/{oshb,tahot,byz,tagnt}/` (98.05%–100% word coverage, 0 missing lexicon entries, not precached in `sw.js`).
- Updated `js/ui-book.js` to display each Bible's tagging source attribution dynamically on the Strong's word study card, and documented sidecar attributions in `library/README.md`.
