# Folio library

`manifest.json` lists every book planned for Folio's shelves (plan: `docs/2026-12-29-study-engine-library-plan.md`), including books not built yet. Each entry has an id, title, language, script, direction, source, license, attribution, visibility (`public`, `private` or `excluded`), shelf and section.

`scripts/library/build.py` builds books from the manifest:

```
python3 scripts/library/build.py list
uv run --with reportlab python3 scripts/library/build.py build WEB
uv run --with reportlab python3 scripts/library/build.py check-bsb
python3 -m unittest scripts/library/test_build.py
```

To rebuild the Chinese Union Version, install Chrome/Chromium and fonts-noto-cjk
(Noto Serif CJK SC and TC; SIL Open Font License 1.1, see scripts/library/fonts/OFL-NotoSerifCJK.txt):

```
uv run --with reportlab --with fonttools --with pikepdf python3 scripts/library/build.py build CUVS CUVT
uv run --with pymupdf python3 scripts/library/build.py report
```

The Chinese builder subsets the fonts, then uses pikepdf to remove tagging metadata,
recompress streams and generate object streams, preserving searchable text and bookmarks.

License gate: public output only for public-domain, CC0 or CC BY texts. CC BY-SA and unverified texts are private only and are built only with `--private DIR`, where DIR is outside this repository. Copyrighted, NC and ND texts are never built.

`scripts/library/rtl_spike.py` builds the Arabic and Hebrew samples in `samples/font-rtl-spike/` (see `docs/2026-12-29-font-rtl-spike.md`).

## Strong's word-study sidecars (`library/strongs/`)

Per-book Strong's sidecars are lazy-loaded on demand (not precached by `sw.js`) and share the trimmed STEPBible lexicon (`library/strongs/lexicon.json`):

- **Lexicon (`lexicon.json`):** STEPBible Brief Lexicons (TBESG & TBESH glosses), stepbible.org, Tyndale House, Cambridge (CC BY 4.0). Source: https://github.com/STEPBible/STEPBible-Data
- **BSB (`bsb/`):** Berean Standard Bible Translation Tables (Public Domain, CC0 1.0). Source: https://bereanbible.com/bsb_tables.tsv
- **OSHB (`oshb/`):** Open Scriptures Hebrew Bible (morphhb, CC BY 4.0). Source: https://github.com/openscriptures/morphhb
- **TAHOT (`tahot/`):** STEPBible Translators Amalgamated Hebrew OT (CC BY 4.0). Source: https://github.com/STEPBible/STEPBible-Data
- **BYZ (`byz/`):** Robinson–Pierpont Byzantine Majority Text (Public Domain). Source: https://github.com/byztxt/byzantine-majority-text
- **TAGNT (`tagnt/`):** STEPBible Translators Amalgamated Greek NT (CC BY 4.0). Source: https://github.com/STEPBible/STEPBible-Data
