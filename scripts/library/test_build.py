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
