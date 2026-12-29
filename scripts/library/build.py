#!/usr/bin/env python3
"""
Folio library pipeline (qiqstart/folio-reader#3).

Driven by library/manifest.json. Commands:

  build.py list                  show every manifest entry and what the license gate allows
  build.py build [ID ...]        build books (default: every public entry with status "built")
  build.py check-bsb             rebuild the BSB and compare it with starter/holy-bible-bsb.pdf
  build.py report                write library/build-report.json for the built outputs

Options:
  --private DIR   private mode: also build "private" entries (CC BY-SA, unverified), but only
                  into DIR, which must be outside this repository.
  --out DIR       write public output under DIR instead of the repository (for checks).

License gate: public output is allowed only for public-domain, CC0 or CC BY texts.
CC BY-SA and unverified texts are private only (JTS's own devices); copyrighted, NC and ND
texts, and anything marked "excluded", are never built.

Run with:
  uv run --with reportlab python3 scripts/library/build.py list
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
MANIFEST = REPO_ROOT / "library" / "manifest.json"
REPORT = REPO_ROOT / "library" / "build-report.json"

PUBLIC_LICENSES = {"public-domain", "cc0", "cc-by"}
PRIVATE_ONLY_LICENSES = {"cc-by-sa", "unverified"}
NEVER_LICENSES = {"copyrighted", "cc-by-nc", "cc-by-nd", "cc-by-nc-sa", "cc-by-nc-nd"}
VISIBILITIES = {"public", "private", "excluded"}


class GateError(Exception):
    pass


def normalize_license(value: str | None) -> str:
    """Map license ids such as 'CC-BY-4.0', 'CC0 1.0' or 'Public Domain' to a gate class."""
    if not value:
        return "unverified"
    v = value.strip().lower().replace("_", "-").replace(" ", "-")
    if v in {"public-domain", "pd", "publicdomain"}:
        return "public-domain"
    if v.startswith("cc0"):
        return "cc0"
    if v.startswith("cc-by"):
        parts = [p for p in v.split("-") if p not in {"4.0", "3.0", "2.0", "2.5", "1.0"}]
        return "-".join(parts)
    return v


def gate(entry: dict, private_mode: bool = False) -> str:
    """Return 'public', 'private' or 'skip' for an entry, or raise GateError.

    - visibility "excluded": always skipped.
    - public license + visibility "public": public output allowed.
    - public license + visibility "private": private output only.
    - CC BY-SA / unverified: private output only; asking for public output is an error.
    - copyrighted / NC / ND: never built.
    """
    vis = entry.get("visibility")
    if vis not in VISIBILITIES:
        raise GateError(f"{entry.get('id')}: unknown visibility {vis!r}")
    lic = normalize_license((entry.get("license") or {}).get("status") or (entry.get("license") or {}).get("id"))
    if vis == "excluded":
        return "skip"
    if lic in NEVER_LICENSES:
        raise GateError(f"{entry['id']}: license {lic} is never built for Folio")
    if lic in PUBLIC_LICENSES:
        if vis == "public":
            return "public"
        return "private" if private_mode else "skip"
    if lic in PRIVATE_ONLY_LICENSES or lic.startswith("cc-by-sa"):
        if vis == "public":
            raise GateError(
                f"{entry['id']}: license {lic} is private only (JTS's devices); it cannot have visibility 'public'"
            )
        return "private" if private_mode else "skip"
    raise GateError(f"{entry['id']}: unrecognized license {lic!r}; treated as not cleared")


def load_manifest(path: Path = MANIFEST) -> dict:
    data = json.loads(path.read_text("utf-8"))
    ids = [b["id"] for b in data["books"]]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise GateError(f"duplicate ids in manifest: {sorted(dupes)}")
    return data


def is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pdf_pages(path: Path) -> int | None:
    try:
        from pypdf import PdfReader  # optional
        return len(PdfReader(str(path)).pages)
    except Exception:
        pass
    try:
        import pymupdf
        return pymupdf.open(str(path)).page_count
    except Exception:
        pass
    # Fallback without PDF libraries: ReportLab writes page objects uncompressed.
    n = len(re.findall(rb"/Type\s*/Page\b(?!s)", path.read_bytes()))
    return n or None


def normalize_pdf(data: bytes) -> bytes:
    """Drop the parts of a PDF that change between identical builds: dates and document id."""
    data = re.sub(rb"/ID\s*\[\s*<[0-9a-fA-F]+>\s*<[0-9a-fA-F]+>\s*\]", b"/ID", data)
    data = re.sub(rb"/(CreationDate|ModDate)\s*\(D:[^)]*\)", b"/DATE", data)
    return data


def english_spec(entry: dict) -> dict:
    import bible_pdf
    if entry["id"] == "BSB":
        return bible_pdf.BSB_SPEC
    src = entry["source"]
    cover = entry.get("cover", {})
    return {
        "tag": entry["id"],
        "translation": src["translation"],
        "cache": src["translation"],
        "max_order": src.get("maxOrder"),
        "cover_sub": cover["sub"],
        "cover_attr": cover["attr"],
        "pdf_title": cover["pdfTitle"],
        "pdf_author": cover["pdfAuthor"],
        "labels": cover.get("labels", {}),
        "chapter_heading_keep_lines": bool(cover.get("chapterHeadingKeepLines")),
    }


def rtl_spec(entry: dict) -> dict:
    src = entry["source"]
    cover = entry.get("cover", {})
    return {
        "reader": src["reader"],
        "translation": src.get("translation"),
        "path": src.get("path"),
        "max_order": src.get("maxOrder", 66),
        "lang": "ar" if entry["language"] == "ar" else "he",
        "cover_title": cover["title"],
        "cover_sub": cover["sub"],
        "cover_attr_html": cover["attr"],
        "pdf_title": cover["pdfTitle"],
        "pdf_author": cover["pdfAuthor"],
        "testament_names": cover.get("testaments", {}),
        "chapter_prefix": cover.get("chapterPrefix", ""),
        "psalm_prefix": cover.get("psalmPrefix", cover.get("chapterPrefix", "")),
    }


def greek_spec(entry: dict) -> dict:
    src = entry["source"]
    cover = entry.get("cover", {})
    return {
        "path": src["path"],
        "cover_title": cover["title"],
        "cover_sub": cover["sub"],
        "cover_attr_html": cover["attr"],
        "pdf_title": cover["pdfTitle"],
        "pdf_author": cover["pdfAuthor"],
    }


def cjk_spec(entry: dict) -> dict:
    src = entry["source"]
    cover = entry.get("cover", {})
    return {
        "tag": entry["id"],
        "translation": src["translation"],
        "max_order": src.get("maxOrder", 66),
        "lang": entry["language"],
        "font": "TC" if entry.get("script") == "Hant" else "SC",
        "cover_sub": cover["sub"],
        "cover_attr_html": cover["attr"],
        "pdf_title": cover["pdfTitle"],
        "pdf_author": cover["pdfAuthor"],
        "labels": cover["labels"],
    }


def build_entry(entry: dict, out_path: Path) -> tuple[int, int]:
    sys.path.insert(0, str(HERE))
    layout = entry.get("layout")
    if layout == "bible-english" and entry["source"].get("reader") == "helloao-bible":
        import bible_pdf
        out_path.parent.mkdir(parents=True, exist_ok=True)
        result = bible_pdf.build_bible_pdf(out_path, english_spec(entry))
        if entry.get("cover", {}).get("fixOutlinePages"):
            n = bible_pdf.fix_outline_pages(out_path)
            print(f"  [{entry['id']}] outline entries moved to their heading page: {n}")
        return result
    if layout == "bible-rtl" and entry["source"].get("reader") in ("helloao-bible", "bundled-bible"):
        import rtl_bible_pdf
        out_path.parent.mkdir(parents=True, exist_ok=True)
        return rtl_bible_pdf.build_rtl_bible_pdf(out_path, rtl_spec(entry))
    if layout == "bible-cjk" and entry["source"].get("reader") == "helloao-bible":
        import cjk_bible_pdf
        out_path.parent.mkdir(parents=True, exist_ok=True)
        return cjk_bible_pdf.build_cjk_bible_pdf(out_path, cjk_spec(entry))
    if layout == "bible-greek" and entry["source"].get("reader") == "bundled-bible":
        import greek_bible_pdf
        out_path.parent.mkdir(parents=True, exist_ok=True)
        return greek_bible_pdf.build_greek_bible_pdf(out_path, greek_spec(entry))
    raise SystemExit(f"{entry['id']}: no builder yet for layout {layout!r} / reader {entry['source'].get('reader')!r}")


def cmd_list(args) -> int:
    data = load_manifest()
    print(f"{'id':24} {'lang':8} {'dir':4} {'license':14} {'visibility':10} {'gate':13} {'status':9} shelf / section")
    rc = 0
    for e in data["books"]:
        try:
            g = gate(e)
            gp = gate(e, private_mode=True)
        except GateError as err:
            g = gp = "ERROR"
            rc = 1
            print(err, file=sys.stderr)
        shown = g if g == gp else f"{g}/{gp}"
        lic = (e.get("license") or {}).get("id", "")
        print(f"{e['id']:24} {e['language']:8} {e['direction']:4} {lic:14} {e['visibility']:10} {shown:13} {e.get('status',''):9} {e['shelf']} / {e['section']}")
    return rc


def cmd_build(args) -> int:
    data = load_manifest()
    by_id = {e["id"]: e for e in data["books"]}
    private_dir = Path(args.private).resolve() if args.private else None
    if private_dir and is_inside(private_dir, REPO_ROOT):
        raise SystemExit(f"--private DIR must be outside the repository ({REPO_ROOT})")
    public_root = Path(args.out).resolve() if args.out else REPO_ROOT

    if args.ids:
        entries = []
        for i in args.ids:
            if i not in by_id:
                raise SystemExit(f"unknown id {i}")
            entries.append(by_id[i])
    else:
        entries = [e for e in data["books"] if e.get("status") == "built"]

    built = []
    for e in entries:
        decision = gate(e, private_mode=bool(private_dir))
        if decision == "skip":
            msg = f"{e['id']}: skipped ({e['visibility']}, license {(e.get('license') or {}).get('id')})"
            if args.ids and e["visibility"] != "excluded" and not private_dir:
                raise SystemExit(msg + "; use --private DIR outside the repo to build private books")
            print(msg)
            continue
        if decision == "public" and e.get("status") not in ("built", "sample"):
            msg = f"{e['id']}: no builder yet (status {e.get('status')})"
            if args.ids:
                raise SystemExit(msg)
            print(msg)
            continue
        if decision == "private":
            out_path = private_dir / Path(e.get("output") or f"{e['id']}.pdf").name
        else:
            out_path = public_root / e["output"]
            if e.get("status") == "sample" and is_inside(out_path, REPO_ROOT / "starter"):
                raise SystemExit(f"{e['id']}: sample output must not go into starter/")
        pages, size = build_entry(e, out_path)
        built.append((e["id"], out_path, pages, size))
    for bid, p, pages, size in built:
        print(f"built {bid}: {p} — {pages} pages, {size:,} bytes, sha256 {sha256(p)}")
    return 0


def cmd_check_bsb(args) -> int:
    import tempfile
    sys.path.insert(0, str(HERE))
    import bible_pdf
    ref = REPO_ROOT / "starter" / "holy-bible-bsb.pdf"
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "holy-bible-bsb.pdf"
        bible_pdf.build_bible_pdf(out, bible_pdf.BSB_SPEC)
        a, b = normalize_pdf(out.read_bytes()), normalize_pdf(ref.read_bytes())
    if a == b:
        print(f"BSB rebuild is equivalent to {ref.relative_to(REPO_ROOT)} ({len(b):,} bytes; dates and document id ignored)")
        return 0
    print(f"BSB rebuild DIFFERS from {ref.relative_to(REPO_ROOT)}: rebuilt {len(a):,} bytes vs committed {len(b):,} bytes", file=sys.stderr)
    return 1


def cmd_report(args) -> int:
    data = load_manifest()
    rows = []
    for e in data["books"]:
        out = e.get("output")
        if not out or e["visibility"] != "public":
            continue
        p = REPO_ROOT / out
        if not p.exists():
            continue
        rows.append({"id": e["id"], "output": out, "bytes": p.stat().st_size, "pages": pdf_pages(p), "sha256": sha256(p)})
    REPORT.write_text(json.dumps({"books": rows}, indent=2) + "\n", "utf-8")
    for r in rows:
        print(f"{r['id']:8} {r['output']:40} {r['pages']} pages {r['bytes']:,} bytes {r['sha256'][:16]}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Folio library pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    b = sub.add_parser("build")
    b.add_argument("ids", nargs="*")
    b.add_argument("--private", metavar="DIR")
    b.add_argument("--out", metavar="DIR")
    sub.add_parser("check-bsb")
    sub.add_parser("report")
    args = ap.parse_args(argv)
    try:
        return {"list": cmd_list, "build": cmd_build, "check-bsb": cmd_check_bsb, "report": cmd_report}[args.cmd](args)
    except GateError as err:
        print(f"license gate: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
