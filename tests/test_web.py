"""The live-decisions page (web/): its words, sources and contract reads stay in step with the repo (ADR 0014)."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class TestWebText(unittest.TestCase):
    def setUp(self):
        self.text = load(WEB / "text.json")
        self.html = (WEB / "index.html").read_text(encoding="utf-8")
        self.js = (WEB / "app.js").read_text(encoding="utf-8")

    def test_both_languages_carry_the_same_keys(self):
        self.assertEqual(set(self.text["en"]), set(self.text["ms"]))
        for lang in ("en", "ms"):
            self.assertTrue(all(v.strip() for v in self.text[lang].values()), lang)

    def test_every_key_the_page_uses_exists(self):
        keys = set(re.findall(r'data-t="(\w+)"', self.html)) | set(re.findall(r'\bt\("(\w+)"', self.js))
        self.assertTrue(keys)
        self.assertEqual(sorted(keys - set(self.text["en"])), [])

    def test_dynamic_keys_cover_config_tiers_and_recorded_phases(self):
        cfg = load(ROOT / "config" / "saraf.json")
        live = load(ROOT / "docs" / "evidence" / "live.json")
        names = [t["name"] for t in cfg["fees"]["tiers"]]
        phases = {r["phase"] for r in live["records"] if r["kind"] == "swap"}
        wanted = {f"tier_{n}" for n in names} | {f"legend_{n}" for n in names} | {f"phase_{p}" for p in phases}
        self.assertEqual(sorted(wanted - set(self.text["en"])), [])
        css = (WEB / "style.css").read_text(encoding="utf-8")
        for n in names:  # legend swatches use var(--<tier name>)
            self.assertIn(f"--{n}:", css)


class TestWebSources(unittest.TestCase):
    def setUp(self):
        self.reads = load(WEB / "reads.json")

    def test_sources_resolve_inside_the_repo(self):
        for key, rel in self.reads["sources"].items():
            path = (WEB / rel).resolve()
            self.assertTrue(path.is_file(), f"{key}: {rel}")
            self.assertTrue(path.is_relative_to(ROOT), rel)

    def test_calls_name_deployed_contracts(self):
        dep = load((WEB / self.reads["sources"]["deployment"]).resolve())
        cfg = load(ROOT / "config" / "saraf.json")
        self.assertIn(self.reads["chain"], cfg["chains"])
        self.assertEqual(dep["chain_id"], cfg["chains"][self.reads["chain"]]["chain_id"])
        for c in self.reads["calls"]:
            self.assertIn(c["contract"], dep["contracts"], c)

    def test_selectors_match_the_compiled_abi(self):
        names = {"pool": "SarafPool", "registry": "ModelRegistry"}
        for c in self.reads["calls"]:
            art = ROOT / "out" / f"{names[c['contract']]}.sol" / f"{names[c['contract']]}.json"
            if not art.is_file():
                self.skipTest("run forge build first (scripts/gerbang-ujian.sh does)")
            ids = load(art)["methodIdentifiers"]
            self.assertEqual(c["selector"], "0x" + ids[c["sig"]], c)


class TestWebFiles(unittest.TestCase):
    def test_no_address_is_written_into_the_page(self):
        for f in WEB.iterdir():
            self.assertIsNone(re.search(r"0x[0-9a-fA-F]{40}", f.read_text(encoding="utf-8")), f.name)

    def test_small_files_and_no_animated_blur(self):
        for f in WEB.iterdir():
            self.assertLessEqual(len(f.read_text(encoding="utf-8").splitlines()), 300, f.name)
        css = (WEB / "style.css").read_text(encoding="utf-8")
        self.assertFalse(re.search(r"backdrop-filter|blur\(", css), "style.css must not use blur filters")


if __name__ == "__main__":
    unittest.main()
