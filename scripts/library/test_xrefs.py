import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.library import xrefs


class XrefsPipelineTest(unittest.TestCase):
    def test_parse_openbible_ranks_and_normalizes(self):
        sample = (
            "From Verse\tTo Verse\tVotes\t#www.openbible.info CC-BY\n"
            "Gen.1.1\tIsa.42.5\t164\n"
            "Gen.1.1\tJohn.1.1\t500\n"
            "Gen.1.1\tRom.1.19-Rom.1.20\t60\n"
            "Gen.1.1\tGen.1.1\t999\n"
            "Gen.1.1\tLow.1.1\t0\n"
            "Gen.1.1\tRev.4.11\t208\n"
        )
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cross_references.txt"
            p.write_text(sample, encoding="utf-8")
            parsed = xrefs.parse_openbible(p, max_per_verse=3, min_votes=1)
        self.assertEqual(parsed["Gen.1.1"], ["John.1.1", "Rev.4.11", "Isa.42.5"])
        self.assertEqual(xrefs.target_start_osis("Rom.1.19-20"), "Rom.1.19")

    def test_bsb_and_web_sidecars_and_goto_links(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("pymupdf is not installed")

        refs_path = xrefs.XREFS_DIR / "refs.json"
        self.assertTrue(refs_path.exists(), "library/xrefs/refs.json missing")
        refs_data = json.loads(refs_path.read_text(encoding="utf-8"))
        self.assertEqual(refs_data["license"], "CC-BY-4.0")
        self.assertIn("John.3.16", refs_data["refs"])
        self.assertGreater(len(refs_data["refs"]), 25000)

        for bid, pdf_name in [("bsb", "holy-bible-bsb.pdf"), ("web", "holy-bible-web.pdf")]:
            vpath = xrefs.XREFS_DIR / f"{bid}-verses.json"
            self.assertTrue(vpath.exists(), f"{vpath.name} missing")
            vdata = json.loads(vpath.read_text(encoding="utf-8"))
            edition = json.loads((xrefs.XREFS_DIR / f"{bid}-edition.json").read_text(encoding="utf-8"))
            pdf_path = xrefs.REPO_ROOT / "starter" / pdf_name
            self.assertEqual(edition["pdfSha256"], hashlib.sha256(pdf_path.read_bytes()).hexdigest())
            self.assertEqual(edition["versesSha256"], hashlib.sha256(vpath.read_bytes()).hexdigest())
            verses = vdata["verses"]
            self.assertGreater(len(verses), 30500)
            for key in ("Gen.1.1", "Ps.23.1", "Obad.1.1", "John.3.16", "Jude.1.1", "Rev.22.21"):
                self.assertIn(key, verses, f"{bid} missing {key}")

            doc = pymupdf.open(str(xrefs.REPO_ROOT / "starter" / pdf_name))
            j316_page = verses["John.3.16"][0]
            links = [l for l in doc[j316_page - 1].get_links() if l.get("kind") == pymupdf.LINK_GOTO]
            self.assertGreater(len(links), 0, f"{bid} John 3:16 page should have GoTo links")
            doc.close()


if __name__ == "__main__":
    unittest.main()
