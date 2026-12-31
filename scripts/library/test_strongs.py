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


if __name__ == "__main__":
    unittest.main()
