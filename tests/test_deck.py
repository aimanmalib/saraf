"""Judge deck: the committed PDF is the one the shared deck engine recorded, from the content file as it is now, and
every figure on a slide still appears in the evidence it cites. Editing the evidence or the slides without a re-render
turns this red. Pattern adapted from the author's Sekejap entry (MIT)."""

import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECK = ROOT / "docs" / "hantar" / "deck"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Deck(unittest.TestCase):
    def setUp(self):
        self.jana = json.loads((DECK / "JANA.json").read_text(encoding="utf-8"))
        self.content = json.loads((DECK / "kandungan.json").read_text(encoding="utf-8"))

    def test_pdf_matches_build_record(self):
        pdf = ROOT / self.jana["pdf"]
        self.assertTrue(pdf.is_file(), pdf)
        self.assertEqual(sha256(pdf), self.jana["sha256_pdf"])
        self.assertEqual(pdf.stat().st_size, self.jana["bait_pdf"])
        self.assertEqual(self.jana["slaid"], len(self.content["slaid"]))
        self.assertEqual(self.jana["enjin"], "pakej-juri")

    def test_content_unchanged_since_build(self):
        self.assertEqual(sha256(ROOT / self.jana["kandungan"]["fail"]), self.jana["kandungan"]["sha256"])

    def test_figures_still_in_sources(self):
        text = "\n".join((ROOT / s).read_text(encoding="utf-8") for s in self.content["sumber"])
        figures = [a["nilai"] for s in self.content["slaid"] for a in s.get("angka", [])]
        self.assertTrue(figures)
        for value in figures:
            for number in re.findall(r"\d+(?:\.\d+)?", value):
                self.assertIn(number, text, f"deck figure {value!r} not in {self.content['sumber']}")

    def test_synthetic_data_said_on_model_slide(self):
        model = [s for s in self.content["slaid"] if "0.8129" in json.dumps(s)]
        self.assertTrue(model)
        for s in model:
            self.assertIn("synthetic", json.dumps(s).lower())

    def test_readme_heads_link_the_pdf(self):
        for readme in ("README.md", "README.ms.md"):
            head = "\n".join((ROOT / readme).read_text(encoding="utf-8").splitlines()[:25])
            self.assertIn(f'href="{self.jana["pdf"]}"', head, readme)


if __name__ == "__main__":
    unittest.main()
