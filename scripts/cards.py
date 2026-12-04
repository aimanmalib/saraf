#!/usr/bin/env python3
"""Writes the card pages (docs/media/cards/<name>.html) from config `cards` + docs/evidence/, renders each at its
exact platform size with Playwright Chromium, and records what was rendered from what (sha256 of page, inputs and
image; source commit) in the cards record. `--pages` writes the HTML only (no browser)."""

import hashlib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cardpage import page, rel  # noqa: E402
from common import ROOT, load_config, write_json  # noqa: E402
from readme import gather  # noqa: E402
from subvalues import values  # noqa: E402

FONTS = "video/assets"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def inputs(cfg):
    cc = cfg["cards"]
    return [cc["theme"], cc["logo"], cfg["measure"]["evidence_json"], cfg["readme"]["model"]]


def pages(cfg, root=ROOT):
    """{name: html} for every configured size."""
    cc, data = cfg["cards"], gather(cfg, root)
    vals, out = values(data, cfg), root / cc["dir"]
    theme = (root / cc["theme"]).read_text(encoding="utf-8")
    logo = (root / cc["logo"]).read_text(encoding="utf-8")
    return {s["name"]: page(s, cc["text"], vals, data["live"], theme, logo, rel(out, root / FONTS)) for s in cc["sizes"]}


def render(cfg, paths):
    from playwright.sync_api import sync_playwright
    images = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size in cfg["cards"]["sizes"]:
            ctx = browser.new_context(viewport={"width": size["width"], "height": size["height"]}, device_scale_factor=1)
            pg = ctx.new_page()
            pg.goto(paths[size["name"]].as_uri())
            pg.evaluate("document.fonts.ready")
            img = paths[size["name"]].with_suffix(".jpg" if size["type"] == "jpeg" else ".png")
            opts = {"quality": size["quality"]} if size["type"] == "jpeg" else {}
            pg.screenshot(path=str(img), type=size["type"], **opts)
            images[size["name"]] = img
            ctx.close()
        browser.close()
    return images


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cfg = load_config()
    cc = cfg["cards"]
    out = ROOT / cc["dir"]
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, text in pages(cfg).items():
        paths[name] = out / f"{name}.html"
        paths[name].write_text(text, encoding="utf-8")
    if "--pages" in argv:
        return 0
    images = render(cfg, paths)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    record = {"_about": "Written by scripts/cards.py. tests/test_cards.py compares every sha256 with the files now.",
              "from_commit": commit, "inputs": {p: sha256(ROOT / p) for p in inputs(cfg)}, "cards": {}}
    for size in cc["sizes"]:
        name, img = size["name"], images[size["name"]]
        record["cards"][name] = {"page": str(paths[name].relative_to(ROOT)), "sha256_page": sha256(paths[name]),
                                 "image": str(img.relative_to(ROOT)), "sha256_image": sha256(img),
                                 "bytes": img.stat().st_size, "width": size["width"], "height": size["height"]}
        print(f"{img.relative_to(ROOT)}: {size['width']}x{size['height']}, {img.stat().st_size} bytes")
    write_json(ROOT / cc["record"], record)
    return 0


if __name__ == "__main__":
    sys.exit(main())
