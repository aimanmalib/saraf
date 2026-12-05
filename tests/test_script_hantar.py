"""Submission material: BUIDL text, film script and cards are rendered from evidence-shaped fixtures, and the repo's
generated files are in sync with docs/evidence/ (the same checks buidl.py / video_script.py --check run)."""
import copy
import io
import json
import re
import struct
import unittest
from contextlib import redirect_stdout

import tests.fakes  # noqa: F401  (puts scripts/ and scripts/lib on sys.path)

import buidl
import cards
import filmdata
import video_script
from cardpage import cells
from common import ROOT, load_config
from subvalues import render, values
from tests.test_script_readme import fixture
from videotext import spoken


def data():
    d = copy.deepcopy(fixture())
    row = {"lp_vs_hold_bps": -2.5, "noise_fee_bps_paid": 30.0, "noise_volume_per_episode": 900.0}
    d["model"]["backtest"] = {"static_calm_5bps": dict(row, lp_vs_hold_bps=-9.0),
                              "static_normal_30bps": row,
                              "static_toxic_100bps": dict(row, lp_vs_hold_bps=4.0, noise_volume_per_episode=500.0),
                              "neural": dict(row, lp_vs_hold_bps=1.0)}
    return d


def swap(n, sent, tier, phase="calm", callback=None, late=0):
    r = {"kind": "swap", "phase": phase, "sent_ms": sent,
         "origin": {"tx": "0x1", "block": 100 + n, "block_ts": sent // 1000 + 1, "seen_ms": sent + 2000},
         "rvm": {"tx": "0x2", "block": 9 + n, "block_ts": sent // 1000 + 1, "seen_ms": sent + 3000 + late, "swap": n,
                 "tier": tier, "logits": [65536, 0, -65536], "features": [0, 0, 0, 0, 0]}}
    if callback is not None:
        r["callback"] = {"tx": "0x3", "block": 200 + n, "block_ts": sent // 1000 + 3, "seen_ms": sent + callback,
                         "tier": tier, "fee_bps": 100}
    return r


class Values(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def test_figures_come_from_the_evidence(self):
        v = values(data(), self.cfg)
        self.assertEqual((v["decisions"], v["swaps"], v["fee_loops_complete"]), ("8", "9", "2"))
        self.assertEqual(v["static_best"], "static_toxic_100bps")
        self.assertEqual((v["neural_lp"], v["static_normal_lp"], v["static_best_lp"]), ("+1.00 bps", "-2.50 bps", "+4.00 bps"))
        self.assertEqual(v["parity_count"], "13")

    def test_early_callback_count_comes_from_the_records(self):
        d = data()
        late = {"rvm": {"seen_ms": 9, "rpc_late_ms": 4}, "callback": {"seen_ms": 9}}
        d["live"]["records"] = [late, {"rvm": {"seen_ms": 5}, "callback": {"seen_ms": 8}}, {"rvm": {"seen_ms": 5}}]
        v = values(d, self.cfg)
        self.assertEqual((v["early_callbacks"], v["callback_loops"]), ("1", "2"))

    def test_form_text_shape(self):
        text = (ROOT / self.cfg["submission"]["out"]).read_text(encoding="utf-8")
        vision = text.split("## Vision\n\n", 1)[1].split("\n\n## ", 1)[0]
        self.assertLessEqual(len(vision), 256)
        self.assertLess(text.index("## What already exists"), text.index("## Limits"))
        form = text.split("## Form questions", 1)[1]
        self.assertEqual(form.count("\n### "), 3)
        self.assertNotIn("before I pressed Submit", text)

    def test_missing_video_link_is_a_pending_mark_not_a_guess(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["submission"]["video_url"] = ""
        self.assertIn(cfg["submission"]["pending_mark"], values(data(), cfg)["video_url"])
        cfg["submission"]["video_url"] = "https://youtu.be/x"
        self.assertEqual(values(data(), cfg)["video_url"], "https://youtu.be/x")
        cfg["submission"]["youtube_url"] = ""
        self.assertIn(cfg["submission"]["pending_mark"], values(data(), cfg)["youtube_url"])
        del cfg["submission"]["youtube_url"]
        self.assertIn(cfg["submission"]["pending_mark"], values(data(), cfg)["youtube_url"])

    def test_deck_and_ci_links_point_at_repo_files(self):
        v = buidl.links(self.cfg)
        repo = self.cfg["submission"]["repo_url"]
        self.assertEqual(v["deck_url"], repo + "/blob/main/" + v["deck_path"])
        self.assertTrue(v["ci_url"].startswith(repo + "/actions/workflows/"))
        self.assertTrue((ROOT / v["deck_path"]).is_file() and (ROOT / v["ci_path"]).is_file())

    def test_missing_linked_file_is_an_error_not_a_dead_link(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["submission"]["links"]["deck"] = "docs/hantar/no-such-deck.pdf"
        with self.assertRaises(FileNotFoundError):
            buidl.links(cfg)

    def test_unknown_placeholder_is_an_error(self):
        with self.assertRaises(KeyError):
            render("{{nope}}", {})

    def test_spoken_reads_units(self):
        self.assertEqual(spoken("from 5 to 100 bps"), "from five to one hundred basis points")
        self.assertEqual(spoken("2.0 s by block time"), "Two point zero seconds by block time")


class Take(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(load_config())
        self.cfg["video"]["take"].update(first_swap=1, last_swap=2, lead_s=0.5, tail_s=2.0)
        self.names = ["calm", "normal", "toxic"]

    def test_events_keep_the_recorded_seconds(self):
        live = {"records": [swap(1, 10_000, 0), swap(2, 14_000, 2, "toxic", callback=6500)]}
        tk = filmdata.take(live, self.cfg, self.cfg["chains"], self.names)
        at = {(e["k"], e.get("swap")): e["t"] for e in tk["events"]}
        self.assertEqual(tk["events"][0]["t"], 0.5)
        self.assertEqual(at[("decided", 2)], 7.5)
        self.assertEqual(tk["end_t"], 11.0)
        self.assertEqual(tk["len"], 13.0)
        self.assertEqual(tk["block_s"], 2)
        self.assertEqual(tk["fee_before"], 5)
        self.assertEqual([e["t"] for e in tk["events"]], sorted(e["t"] for e in tk["events"]))

    def test_window_must_end_on_a_fee_callback(self):
        live = {"records": [swap(1, 10_000, 0), swap(2, 14_000, 2)]}
        with self.assertRaises(ValueError):
            filmdata.take(live, self.cfg, self.cfg["chains"], self.names)

    def test_card_cells_mark_applied_decisions(self):
        live = {"records": [swap(1, 10_000, 0), {"kind": "model"}, swap(2, 14_000, 2, callback=6000)]}
        self.assertEqual(cells(live), [(0, False), (2, True)])


class PagesUrl(unittest.TestCase):
    def test_pages_url_must_be_this_repos_web_folder(self):
        sub = copy.deepcopy(load_config()["submission"])
        self.assertTrue(buidl.pages_url(sub).endswith(".github.io/saraf/web/"))
        for bad in ("", "https://aimanmalib.github.io/saraf/", "http://localhost:8000/web/",
                    "https://aimanmalib.github.io/other/web/"):
            sub["pages_url"] = bad
            with self.assertRaises(ValueError, msg=bad):
                buidl.pages_url(sub)


class RepoInSync(unittest.TestCase):
    def run_main(self, fn, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = fn(list(argv), out=print) if fn is not cards.main else fn(list(argv))
        return rc, buf.getvalue()

    def test_buidl_text_matches_evidence(self):
        cfg = load_config()
        rc, out = self.run_main(buidl.main, "--check")
        self.assertNotIn("stale", out)
        pending = [ln for ln in out.splitlines() if ln.startswith("pending")]
        self.assertEqual(rc, 1 if pending else 0)
        sub = cfg["submission"]
        self.assertLessEqual(len(pending), int(not sub["video_url"]) + int(not sub.get("youtube_url")))

    def test_readme_heads_open_with_the_film_link(self):
        """PL-54: the first link under each README tagline is the YouTube film, with its recorded length; the MP4
        release asset stays in the same row as the fallback (ADR 0012)."""
        cfg = load_config()
        url, mp4, secs = cfg["submission"]["youtube_url"], cfg["submission"]["video_url"], buidl.video_seconds(cfg)
        if not url:
            self.skipTest("video not uploaded yet")
        for readme in ("README.md", "README.ms.md"):
            head = (ROOT / readme).read_text(encoding="utf-8").splitlines()[:25]
            first = next(ln for ln in head if "<a href=" in ln and "img.shields.io" not in ln and "brand/" not in ln
                         and "aimanmalib.com" not in ln)
            m = re.search(r'<a href="([^"]+)">\u25b6\ufe0e ([^<]+)</a>', first)
            self.assertIsNotNone(m, f"{readme}: link row does not open with the film")
            self.assertEqual(m.group(1), url, readme)
            self.assertIn(f"{secs} s", m.group(2), readme)
            self.assertEqual(first.find(m.group(0)), first.find("<a href="), f"{readme}: the film is not the first link")
            self.assertIn(f'<a href="{mp4}">', first, f"{readme}: the MP4 fallback left the link row")

    def test_film_script_matches_evidence_and_fits(self):
        rc, out = self.run_main(video_script.main, "--check")
        self.assertEqual(rc, 0, out)

    def test_template_uses_only_known_values(self):
        cfg = load_config()
        teks = json.loads((ROOT / cfg["video"]["filem"]).read_text())["teks"]
        used = set(re.findall(r"\{\{(\w+)\}\}", (ROOT / "video/index.tmpl").read_text()))
        self.assertEqual(sorted(used - set(teks) - {"tempoh"}), [])

    def test_film_repeats_the_theme_tokens(self):
        cfg = load_config()
        theme = (ROOT / cfg["cards"]["theme"]).read_text()
        tmpl = (ROOT / "video/index.tmpl").read_text()
        tokens = re.findall(r"(--[\w-]+: [^;]+);", theme)
        self.assertGreater(len(tokens), 5)
        for t in tokens:
            self.assertIn(t, tmpl)


class Cards(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.rec = json.loads((ROOT / self.cfg["cards"]["record"]).read_text())

    def test_pages_match_the_generator(self):
        for name, text in cards.pages(self.cfg).items():
            self.assertEqual((ROOT / self.rec["cards"][name]["page"]).read_text(encoding="utf-8"), text,
                             f"{name}: run python3 scripts/cards.py")

    def test_record_matches_files_and_limits(self):
        for p, h in self.rec["inputs"].items():
            self.assertEqual(cards.sha256(ROOT / p), h, f"{p} changed after the cards were drawn")
        sizes = {s["name"]: s for s in self.cfg["cards"]["sizes"]}
        for name, c in self.rec["cards"].items():
            img = ROOT / c["image"]
            self.assertEqual(cards.sha256(ROOT / c["page"]), c["sha256_page"])
            self.assertEqual(cards.sha256(img), c["sha256_image"])
            self.assertLessEqual(img.stat().st_size, sizes[name]["max_bytes"])
            self.assertEqual((c["width"], c["height"]), (sizes[name]["width"], sizes[name]["height"]))
            head = img.read_bytes()[:32]
            if head.startswith(b"\x89PNG"):
                self.assertEqual(struct.unpack(">II", head[16:24]), (c["width"], c["height"]))


class Subtitles(unittest.TestCase):
    def test_captions_become_ordered_srt(self):
        import subtitles
        page = ('<div id="b" class="clip cap" data-start="2.5" data-duration="1.25" data-track-index="30"><span>b &amp; c</span>'
                '<div id="a" class="clip cap" data-start="0.35" data-duration="1.6" data-track-index="30"><span>a</span>')
        self.assertEqual(subtitles.srt(page), "1\n00:00:00,350 --> 00:00:01,950\na\n\n2\n00:00:02,500 --> 00:00:03,750\nb & c\n\n")


if __name__ == "__main__":
    unittest.main()
