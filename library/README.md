# Folio library

`manifest.json` lists every book planned for Folio's shelves (plan: `docs/2026-12-29-study-engine-library-plan.md`), including books not built yet. Each entry has an id, title, language, script, direction, source, license, attribution, visibility (`public`, `private` or `excluded`), shelf and section.

`scripts/library/build.py` builds books from the manifest:

```
python3 scripts/library/build.py list
uv run --with reportlab python3 scripts/library/build.py build WEB
uv run --with reportlab python3 scripts/library/build.py check-bsb
python3 -m unittest scripts/library/test_build.py
```

License gate: public output only for public-domain, CC0 or CC BY texts. CC BY-SA and unverified texts are private only and are built only with `--private DIR`, where DIR is outside this repository. Copyrighted, NC and ND texts are never built.

`scripts/library/rtl_spike.py` builds the Arabic and Hebrew samples in `samples/font-rtl-spike/` (see `docs/2026-12-29-font-rtl-spike.md`).
