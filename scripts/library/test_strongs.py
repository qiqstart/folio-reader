import hashlib
import json
import unittest
from pathlib import Path

from scripts.library import strongs_sidecar as ss


class StrongsSidecarTest(unittest.TestCase):
    def test_base_strongs_normalization(self):
        self.assertEqual(ss.base_strongs("H0430G"), "H430")
        self.assertEqual(ss.base_strongs("G0025"), "G25")
        self.assertIsNone(ss.base_strongs(""))

    def test_align_verse_words_handles_skips(self):
        pdf_w = ["in", "the", "beginning", "god", "created"]
        tbl_w = [("in", "H7225"), ("the", "H7225"), ("beginning", "H7225"), ("god", "H430"), ("created", "H1254")]
        aligned = ss.align_verse_words(pdf_w, tbl_w)
        self.assertEqual(aligned[3], ("god", "H430"))
        self.assertEqual(aligned[4], ("created", "H1254"))

    def test_lexicon_and_bsb_sidecars_exist_and_resolve(self):
        lex_path = ss.STRONGS_DIR / "lexicon.json"
        self.assertTrue(lex_path.exists())
        lex = json.loads(lex_path.read_text(encoding="utf-8"))
        self.assertEqual(lex["license"], "CC-BY-4.0")
        entries = lex["entries"]
        for code in ("H7225", "H430", "H1254", "G25", "G2316", "G2889"):
            self.assertIn(code, entries, f"lexicon missing {code}")

        idx_path = ss.STRONGS_DIR / "bsb" / "index.json"
        self.assertTrue(idx_path.exists())
        idx = json.loads(idx_path.read_text(encoding="utf-8"))
        self.assertEqual(len(idx["chunks"]), 66)
        pdf_path = ss.REPO_ROOT / "starter" / "holy-bible-bsb.pdf"
        self.assertEqual(idx["pdfSha256"], hashlib.sha256(pdf_path.read_bytes()).hexdigest())
        for chunk in idx["chunks"]:
            self.assertEqual(chunk["sha256"], hashlib.sha256((idx_path.parent / chunk["file"]).read_bytes()).hexdigest())

        gen = json.loads((ss.STRONGS_DIR / "bsb" / "Gen.json").read_text(encoding="utf-8"))
        p3 = gen["pages"]["3"]
        self.assertIn("beginning:H7225", p3)
        self.assertIn("god:H430", p3)
        self.assertIn("created:H1254", p3)

        john = json.loads((ss.STRONGS_DIR / "bsb" / "John.json").read_text(encoding="utf-8"))
        p3223 = john["pages"]["3223"]
        self.assertIn("loved:G25", p3223)
        self.assertIn("world:G2889", p3223)




class HebrewGreekStrongsTest(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[2]
    STRONGS = ROOT / "library" / "strongs"

    @classmethod
    def setUpClass(cls):
        cls.lex = json.loads((cls.STRONGS / "lexicon.json").read_text(encoding="utf-8"))["entries"]

    def _check_bundle(self, bid: str, pdf_rel: str, expected_books: int, min_cov: float = 95.0):
        idx_path = self.STRONGS / bid / "index.json"
        self.assertTrue(idx_path.exists(), f"{bid}/index.json missing")
        idx = json.loads(idx_path.read_text(encoding="utf-8"))
        pdf_path = self.ROOT / pdf_rel
        self.assertEqual(idx["pdfSha256"], hashlib.sha256(pdf_path.read_bytes()).hexdigest())
        self.assertEqual(len(idx["chunks"]), expected_books)

        total = tagged = 0
        for ch in idx["chunks"]:
            cp = self.STRONGS / bid / ch["file"]
            self.assertTrue(cp.exists(), f"{cp} missing")
            self.assertEqual(ch["sha256"], hashlib.sha256(cp.read_bytes()).hexdigest())
            data = json.loads(cp.read_text(encoding="utf-8"))
            for toks in data["pages"].values():
                for t in toks:
                    total += 1
                    if ":" in t:
                        _w, c = t.split(":", 1)
                        if c:
                            tagged += 1
                            self.assertIn(c, self.lex, f"{bid} code {c} missing from lexicon")
        cov = 100.0 * tagged / max(1, total)
        self.assertGreaterEqual(cov, min_cov, f"{bid} coverage {cov:.2f}% < {min_cov}%")

    def test_oshb_coverage_and_gen_1_1(self):
        self._check_bundle("oshb", "library/pdfs/hebrew-ot-wlc.pdf", 39)
        gen = json.loads((self.STRONGS / "oshb" / "Gen.json").read_text(encoding="utf-8"))
        p2 = gen["pages"]["2"]
        self.assertIn("בראשית:H7225", p2)
        self.assertIn("אלהים:H430", p2)

    def test_tahot_coverage_and_gen_1_1(self):
        self._check_bundle("tahot", "library/pdfs/hebrew-ot-tahot.pdf", 39)
        gen = json.loads((self.STRONGS / "tahot" / "Gen.json").read_text(encoding="utf-8"))
        p2 = gen["pages"]["2"]
        self.assertIn("ראשית:H7225", p2)
        self.assertIn("אלהים:H430", p2)

    def test_byz_coverage_and_john_3_16(self):
        self._check_bundle("byz", "library/pdfs/greek-nt-byz.pdf", 27)
        john = json.loads((self.STRONGS / "byz" / "John.json").read_text(encoding="utf-8"))
        found = any(
            "ηγαπησεν:G25" in toks and "κοσμον:G2889" in toks and "εδωκεν:G1325" in toks
            for toks in john["pages"].values()
        )
        self.assertTrue(found, "BYZ John 3:16 tokens not found")

    def test_tagnt_coverage_and_john_3_16(self):
        self._check_bundle("tagnt", "library/pdfs/greek-nt-tagnt.pdf", 27)
        john = json.loads((self.STRONGS / "tagnt" / "John.json").read_text(encoding="utf-8"))
        found = any(
            "ηγαπησεν:G25" in toks and "κοσμον:G2889" in toks and "εδωκεν:G1325" in toks
            for toks in john["pages"].values()
        )
        self.assertTrue(found, "TAGNT John 3:16 tokens not found")

    def test_sw_does_not_precache_strongs(self):
        sw = (self.ROOT / "sw.js").read_text(encoding="utf-8")
        self.assertNotIn("library/strongs/", sw)


if __name__ == "__main__":
    unittest.main()
