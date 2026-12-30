#!/usr/bin/env python3
"""Tests for the Folio library license gate and manifest (scripts/library/build.py).

Run:  python3 -m unittest scripts/library/test_build.py
"""

import importlib.util
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("library_build", HERE / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def entry(id_, status, visibility):
    return {"id": id_, "license": {"status": status}, "visibility": visibility}


class LicenseGate(unittest.TestCase):
    def test_public_domain_and_cc_by_can_be_public(self):
        for lic in ("public-domain", "cc0", "cc-by"):
            self.assertEqual(build.gate(entry("X", lic, "public")), "public")

    def test_cc_by_sa_and_unverified_are_private_only(self):
        for lic in ("cc-by-sa", "unverified"):
            self.assertEqual(build.gate(entry("X", lic, "private")), "skip")
            self.assertEqual(build.gate(entry("X", lic, "private"), private_mode=True), "private")
            with self.assertRaises(build.GateError):
                build.gate(entry("X", lic, "public"))

    def test_copyrighted_and_nc_nd_are_never_built(self):
        for lic in ("copyrighted", "cc-by-nc", "cc-by-nd", "cc-by-nc-nd"):
            with self.assertRaises(build.GateError):
                build.gate(entry("X", lic, "private"), private_mode=True)

    def test_excluded_is_skipped(self):
        self.assertEqual(build.gate(entry("X", "public-domain", "excluded")), "skip")
        self.assertEqual(build.gate(entry("X", "copyrighted", "excluded"), private_mode=True), "skip")

    def test_unknown_license_is_refused(self):
        with self.assertRaises(build.GateError):
            build.gate(entry("X", "some-custom-license", "public"))

    def test_license_ids_normalize(self):
        self.assertEqual(build.normalize_license("CC-BY-4.0"), "cc-by")
        self.assertEqual(build.normalize_license("CC BY-SA 4.0"), "cc-by-sa")
        self.assertEqual(build.normalize_license("CC0 1.0"), "cc0")
        self.assertEqual(build.normalize_license("Public Domain"), "public-domain")
        self.assertEqual(build.normalize_license(None), "unverified")


class Manifest(unittest.TestCase):
    def setUp(self):
        self.data = build.load_manifest()
        self.by_id = {b["id"]: b for b in self.data["books"]}

    def test_every_entry_passes_the_gate_check(self):
        for b in self.data["books"]:
            build.gate(b)
            build.gate(b, private_mode=True)

    def test_required_fields(self):
        for b in self.data["books"]:
            for k in ("id", "title", "language", "script", "direction", "source", "license", "attribution", "visibility", "shelf", "section"):
                self.assertIn(k, b, f"{b['id']} lacks {k}")
            self.assertIn(b["direction"], ("ltr", "rtl"))

    def test_planned_texts_are_listed(self):
        for i in ("BSB", "WEB", "OSHB", "TAHOT", "BYZ", "TAGNT", "HEBMOD", "HEBSG", "HEBLB", "ARBVDV",
                  "SPARV1909", "CUVS", "CUVT", "SINHALA", "MHCC", "keil-delitzsch", "jamieson-fausset-brown",
                  "john-calvin", "john-gill", "barnes", "adam-clarke"):
            self.assertIn(i, self.by_id)

    def test_private_and_held_texts(self):
        self.assertEqual(self.by_id["HEBLB"]["visibility"], "private")
        self.assertEqual(build.gate(self.by_id["HEBLB"], private_mode=True), "private")
        self.assertEqual(self.by_id["SINHALA"]["visibility"], "private")
        for i in ("ESV", "SEFARIA", "GETBIBLE"):
            self.assertEqual(build.gate(self.by_id[i], private_mode=True), "skip")

    def test_cc_by_texts_carry_attribution(self):
        for i in ("TAHOT", "TAGNT"):
            self.assertIn("CC BY 4.0", self.by_id[i]["attribution"])

    def test_built_outputs_exist_and_samples_are_not_starters(self):
        for b in self.data["books"]:
            if b.get("status") == "built":
                self.assertTrue((build.REPO_ROOT / b["output"]).exists(), b["output"])
            if b.get("status") == "sample" and b.get("output"):
                self.assertFalse(b["output"].startswith("starter/"))

    def test_private_dir_inside_repo_is_refused(self):
        rc = None
        with self.assertRaises(SystemExit):
            build.main(["build", "HEBLB", "--private", str(build.REPO_ROOT / "private")])


class ChinesePipelineTests(unittest.TestCase):
    editions = {
        "CUVS": ("cmn_cu1", "cmn-cu89s", "SC", "library/pdfs/chinese-union-simplified.pdf", "起初", (2730, 4)),
        "CUVT": ("cmn_cuv", "cmn-cu89t", "TC", "library/pdfs/chinese-union-traditional.pdf", "起初", (2758, 4)),
    }

    def test_chinese_manifest_entries_are_opt_in_public_domain(self):
        by_id = {b["id"]: b for b in build.load_manifest()["books"]}
        attribution = (build.REPO_ROOT / "starter" / "ATTRIBUTION.txt").read_text(encoding="utf-8")
        for bid, (tr, eb, font, output, _, _) in self.editions.items():
            with self.subTest(book=bid):
                e = by_id[bid]
                self.assertEqual(build.gate(e), "public")
                self.assertEqual(e["license"]["status"], "public-domain")
                self.assertIn(eb, e["license"]["url"])
                self.assertEqual(e["source"]["reader"], "helloao-bible")
                self.assertEqual(e["source"]["translation"], tr)
                self.assertEqual(e["source"]["maxOrder"], 66)
                self.assertEqual(e["status"], "built")
                self.assertEqual(e["visibility"], "public")
                self.assertEqual(e["section"], "Chinese")
                self.assertEqual(e["shelf"], "bibles")
                self.assertEqual(e["direction"], "ltr")
                self.assertEqual(e["layout"], "bible-cjk")
                self.assertEqual(e["output"], output)
                self.assertIn(output, attribution)
                self.assertIn(tr, attribution)
                spec = build.cjk_spec(e)
                self.assertEqual(spec["translation"], tr)
                self.assertEqual(spec["font"], font)
        license_text = (HERE / "fonts" / "OFL-NotoSerifCJK.txt").read_text(encoding="utf-8")
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", license_text)
        self.assertIn("Noto Serif CJK", license_text)

    def test_chinese_html_preserves_prose_and_poetry(self):
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        import cjk_bible_pdf
        e = next(b for b in build.load_manifest()["books"] if b["id"] == "CUVS")
        spec = build.cjk_spec(e)
        books = [
            {"id": "PSA", "name": "诗篇", "testament": "OT", "chapters": [
                {"num": 1, "content": [{"type": "verse", "number": 1, "content": ["起初， 神。"]}]},
                *[{"num": n, "content": []} for n in range(2, 23)],
                {"num": 23, "content": [{"type": "verse", "number": 1, "content": [
                    {"text": "耶和华是我的牧者，", "poem": 1},
                    {"lineBreak": True},
                    {"text": "我必不致缺乏。", "poem": 2},
                    {"noteId": 1},
                ]}]},
            ]},
            {"id": "JHN", "name": "约翰福音", "testament": "NT", "chapters": [
                {"num": 1, "content": [{"type": "verse", "number": 1, "content": ["太初有道 & < >"]}]},
            ]},
        ]
        html, toc, _ = cjk_bible_pdf.build_html(
            books, spec, {"regular": Path("/tmp/regular.otf"), "bold": Path("/tmp/bold.otf")}
        )
        self.assertEqual(toc, [
            (1, "旧 约"), (2, "诗篇"), (3, "第 1 篇"), (3, "第 23 篇"),
            (1, "新 约"), (2, "约翰福音"),
        ])
        # Punctuation is tied to its word with U+2060 word joiners, and a verse number
        # is kept with the first character of its verse (#18). Compare the text itself.
        plain = html.replace("\u2060", "").replace('<span class="nw">', "").replace("</span>", "")
        self.assertIn("起初， 神。", plain)
        self.assertIn("耶和华是我的牧者，</p>", plain)
        self.assertIn('<p class="poem l2">我必不致缺乏。</p>', plain)
        self.assertIn("太初有道 &amp; &lt; &gt;", plain)
        self.assertIn('<span class="nw"><span class="vn">1</span>\u2060起</span>', html)
        self.assertIn("line-break: strict", html)
        self.assertTrue(set("诗篇起初耶和华约翰福音").issubset(cjk_bible_pdf.collect_chars(books, spec)))

    def test_chinese_postprocessing_preserves_outline_and_text(self):
        try:
            import pikepdf
            import pymupdf
        except ImportError:
            self.skipTest("pikepdf and pymupdf are not installed")
        import tempfile
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        import cjk_bible_pdf
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sample.pdf"
            doc = pymupdf.open()
            page = doc.new_page()
            page.insert_text((72, 72), "Searchable text")
            page = doc.new_page()
            page.insert_text((72, 72), "Second page")
            doc.set_toc([[1, "Old", 1], [2, "Book", 2]])
            doc.save(path)
            doc.close()
            with self.assertRaises(RuntimeError):
                cjk_bible_pdf.postprocess(path, [(1, "Wrong")], "Title", "Author")
            pages, size = cjk_bible_pdf.postprocess(
                path, [(1, "旧 约"), (2, "创世记")], "圣经", "Chinese Union Version"
            )
            self.assertEqual(pages, 2)
            self.assertEqual(size, path.stat().st_size)
            with pymupdf.open(path) as result:
                self.assertEqual(result.get_toc(), [[1, "旧 约", 1], [2, "创世记", 2]])
                self.assertIn("Searchable text", result[0].get_text())
                self.assertEqual(result.metadata["title"], "圣经")

    def test_committed_chinese_pdfs(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("pymupdf is not installed")
        import hashlib
        import json
        report = {b["id"]: b for b in json.loads(build.REPORT.read_text())["books"]}
        for bid, (_, _, _, output, genesis, (pages, gen_page)) in self.editions.items():
            with self.subTest(book=bid):
                path = build.REPO_ROOT / output
                raw = path.read_bytes()
                self.assertLessEqual(len(raw), 12_000_000)
                self.assertEqual(report[bid]["bytes"], len(raw))
                self.assertEqual(report[bid]["sha256"], hashlib.sha256(raw).hexdigest())
                with pymupdf.open(path) as doc:
                    self.assertEqual(len(doc), pages)
                    self.assertEqual(report[bid]["pages"], pages)
                    toc = doc.get_toc()
                    self.assertEqual(sum(level == 1 for level, _, _ in toc), 2)
                    self.assertEqual(sum(level == 2 for level, _, _ in toc), 66)
                    self.assertEqual(sum(level == 3 for level, _, _ in toc), 8)
                    self.assertEqual(toc[0][0], 1)
                    self.assertIn(genesis, doc[gen_page - 1].get_text())
                    psalm = next(n for level, title, n in toc if level == 3 and title == "第 23 篇")
                    self.assertIn("牧者", doc[psalm - 1].get_text())



class LayoutTests(unittest.TestCase):
    """qiqstart/folio-reader#18: books start on their own page, and punctuation stays with its word."""

    editions = {
        "BSB": ("starter/holy-bible-bsb.pdf", False, False),
        "WEB": ("starter/holy-bible-web.pdf", False, False),
        "ME": ("starter/morning-and-evening.pdf", False, False),
        "SPARV1909": ("library/pdfs/santa-biblia-rv1909.pdf", False, False),
        "BYZ": ("library/pdfs/greek-nt-byz.pdf", False, False),
        "TAGNT": ("library/pdfs/greek-nt-tagnt.pdf", False, False),
        "CUVS": ("library/pdfs/chinese-union-simplified.pdf", False, False),
        "CUVT": ("library/pdfs/chinese-union-traditional.pdf", False, False),
        "OSHB": ("library/pdfs/hebrew-ot-wlc.pdf", True, False),
        "TAHOT": ("library/pdfs/hebrew-ot-tahot.pdf", True, False),
        "HEBMOD": ("library/pdfs/hebrew-bible-modern.pdf", True, False),
        "HEBSG": ("library/pdfs/hebrew-nt-salkinson-ginsburg.pdf", True, False),
        "ARBVDV": ("library/pdfs/holy-bible-arabic-vdv.pdf", True, True),
    }

    def test_punctuation_binding(self):
        sys.path.insert(0, str(HERE))
        import punctuation as punct

        self.assertEqual(punct.bind_latin("word , next"), "word, next")
        self.assertIn("\u00a0", punct.bind_latin("earth — void"))
        self.assertEqual(punct.bind_latin("said “ hello"), "said “hello")
        joined = punct.bind_verse_number_html('<span class="vn">1</span> ', "In the beginning")
        self.assertIn("nw", joined)

    def test_generated_pdfs_line_by_line(self):
        try:
            import pymupdf  # noqa: F401
        except ImportError:
            self.skipTest("pymupdf is not installed")
        sys.path.insert(0, str(HERE))
        import pdf_lines

        for bid, (rel, rtl, arabic) in self.editions.items():
            with self.subTest(book=bid):
                path = build.REPO_ROOT / rel
                self.assertTrue(path.exists(), rel)
                books, problems = pdf_lines.book_start_problems(path)
                if bid != "ME":
                    self.assertGreaterEqual(books, 27, bid)
                self.assertEqual(problems, [], f"{bid} books that do not start at the top of a page")
                found = pdf_lines.scan_layout(path, rtl, arabic=arabic)
                self.assertEqual(found["start"], [], f"{bid} lines starting with closing punctuation")
                self.assertEqual(found["end"], [], f"{bid} lines ending with an opening quote or bracket")
                self.assertEqual(found["verse"], [], f"{bid} verse numbers left at the end of a line")

if __name__ == "__main__":
    unittest.main()


class RtlPipelineTests(unittest.TestCase):
    def test_arabic_van_dyck_manifest_and_rtl_helpers(self):
        from scripts.library import rtl_bible_pdf
        data = build.load_manifest()
        arb = next(b for b in data["books"] if b["id"] == "ARBVDV")
        self.assertEqual(build.gate(arb), "public")
        self.assertEqual(arb["direction"], "rtl")
        self.assertEqual(arb["status"], "built")
        self.assertEqual(arb["output"], "library/pdfs/holy-bible-arabic-vdv.pdf")
        self.assertTrue(rtl_bible_pdf.is_poetry("Ps", 23, 1))
        self.assertTrue(rtl_bible_pdf.is_poetry("Job", 3, 1))
        self.assertFalse(rtl_bible_pdf.is_poetry("Job", 1, 1))
        self.assertFalse(rtl_bible_pdf.is_poetry("Gen", 1, 1))


class GreekPipelineTests(unittest.TestCase):
    def test_greek_manifest_entries_and_cc_by_attribution(self):
        data = build.load_manifest()
        by_id = {b["id"]: b for b in data["books"]}
        for bid in ("BYZ", "TAGNT"):
            e = by_id[bid]
            self.assertEqual(build.gate(e), "public")
            self.assertEqual(e["direction"], "ltr")
            self.assertEqual(e["status"], "built")
            self.assertTrue(e["output"].startswith("library/pdfs/"))
        self.assertIn("STEPBible", by_id["TAGNT"]["cover"]["attr"])
        self.assertIn("CC BY 4.0", by_id["TAGNT"]["cover"]["attr"])


class HebrewPipelineTests(unittest.TestCase):
    def test_hebrew_manifest_entries_and_cc_by_attribution(self):
        data = build.load_manifest()
        by_id = {b["id"]: b for b in data["books"]}
        for bid in ("OSHB", "TAHOT", "HEBMOD", "HEBSG"):
            e = by_id[bid]
            self.assertEqual(build.gate(e), "public")
            self.assertEqual(e["direction"], "rtl")
            self.assertEqual(e["status"], "built")
            self.assertTrue(e["output"].startswith("library/pdfs/"))
        self.assertIn("STEPBible", by_id["TAHOT"]["cover"]["attr"])
        self.assertIn("CC BY 4.0", by_id["TAHOT"]["cover"]["attr"])
        # Private Hebrew Living NT must stay private
        self.assertEqual(build.gate(by_id["HEBLB"], private_mode=False), "skip")
        self.assertEqual(build.gate(by_id["HEBLB"], private_mode=True), "private")


class SpanishBibleTests(unittest.TestCase):
    def setUp(self):
        self.data = build.load_manifest()
        self.by_id = {b["id"]: b for b in self.data["books"]}

    def test_reina_valera_1909_manifest(self):
        es = self.by_id["SPARV1909"]
        self.assertEqual(build.gate(es), "public")
        self.assertEqual(es["source"]["translation"], "spa_r09")
        self.assertEqual(es["status"], "built")
        self.assertEqual(es["section"], "Spanish")
        self.assertEqual(es["output"], "library/pdfs/santa-biblia-rv1909.pdf")
        self.assertFalse(es["output"].startswith("starter/"), "opt-in, not seeded")
        self.assertEqual(es["cover"]["labels"]["psalm"], "Salmo")

    def test_spanish_characters_survive_winansi(self):
        try:
            import reportlab  # noqa: F401
        except ImportError:
            self.skipTest("reportlab not installed")
        sys.path.insert(0, str(HERE))
        import bible_pdf
        sample = "¿Quién subirá al monte de Jehová? ¡Ay Señor! ñ Ñ á é í ó ú ü â ê î ô û"
        self.assertEqual(bible_pdf.sanitize_winansi(sample), sample)

    def test_default_labels_keep_english_output(self):
        try:
            import reportlab  # noqa: F401
        except ImportError:
            self.skipTest("reportlab not installed")
        sys.path.insert(0, str(HERE))
        import bible_pdf
        self.assertEqual(bible_pdf.DEFAULT_LABELS["cover_title"], "THE HOLY BIBLE")
        self.assertEqual(bible_pdf.DEFAULT_LABELS["chapter"], "Chapter")
        self.assertNotIn("labels", bible_pdf.BSB_SPEC)
