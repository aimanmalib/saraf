"""The YouTube thumbnail and the GitHub social preview as HTML pages (pure: data in, text out).

The one picture on both cards is the measured run itself: one cell per swap in docs/evidence/live.json, coloured by
the tier the on-chain network picked for it (teal calm, mist normal, coral toxic), with a ring on every swap whose
decision was applied to the pool by callback. Words come from config `cards.text`, figures from subvalues.values.
"""

import html
import os

TIER_COLOURS = ("var(--teal)", "var(--mist)", "var(--coral)")


def cells(live):
    """[(tier, applied)] per decided swap, in swap order."""
    out = []
    for r in live["records"]:
        if r["kind"] == "swap" and "rvm" in r:
            out.append((r["rvm"]["tier"], "callback" in r))
    return out


def strip_svg(rows, width, cell_h):
    gap, inset = 4, 3
    w = (width - 2 * inset - gap * (len(rows) - 1)) / len(rows)
    parts = [f'<svg width="{width}" height="{cell_h + 10}" viewBox="0 0 {width} {cell_h + 10}" aria-hidden="true">']
    for i, (tier, applied) in enumerate(rows):
        x = round(inset + i * (w + gap), 2)
        parts.append(f'<rect x="{x}" y="5" width="{w:.2f}" height="{cell_h}" rx="2" style="fill:{TIER_COLOURS[tier]}"/>')
        if applied:
            parts.append(f'<rect x="{x - 2}" y="1" width="{w + 4:.2f}" height="{cell_h + 8}" rx="3" '
                         'style="fill:none;stroke:var(--bright);stroke-width:2"/>')
    parts.append("</svg>")
    return "".join(parts)


def page(size, texts, vals, live, theme_css, logo_svg, font_dir):
    t = {k: html.escape(v.format(**vals)) for k, v in texts.items()}
    w, h = size["width"], size["height"]
    pad = round(w * 0.075)
    names = [html.escape(n) for n in vals["tier_names"].split("|")]
    key = "".join(f'<i style="background:{c}"></i>{n}' for c, n in zip(TIER_COLOURS, names))
    strip = strip_svg(cells(live), w - 2 * pad, round(h * 0.11))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{t['name']}</title>
<style>
@font-face {{ font-family: "Instrument Sans"; src: url("{font_dir}/instrument-sans.woff2") format("woff2"); font-weight: 400 700; }}
@font-face {{ font-family: "JetBrains Mono"; src: url("{font_dir}/jetbrains-mono.woff2") format("woff2"); font-weight: 100 800; }}
{theme_css}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ width: {w}px; height: {h}px; overflow: hidden; background: var(--ink); color: var(--bright); font-family: var(--sans); }}
.card {{ position: relative; width: {w}px; height: {h}px; padding: {pad}px {pad}px 0; }}
.head {{ display: flex; align-items: center; gap: 28px; }}
.head svg {{ width: {round(h * 0.15)}px; height: {round(h * 0.15)}px; }}
.name {{ font: 600 {round(h * 0.15)}px/1 var(--sans); letter-spacing: -0.04em; }}
.tag {{ font: 500 {round(h * 0.063)}px/1.2 var(--sans); max-width: {w - 2 * pad}px; margin-top: {round(h * 0.06)}px; text-wrap: balance; }}
.strip {{ position: absolute; left: {pad}px; right: {pad}px; bottom: {round(h * 0.19)}px; }}
.fig {{ display: flex; justify-content: space-between; gap: 24px; font: 500 {round(h * 0.029)}px/1.3 var(--sans); color: var(--mist); margin-top: 14px; }}
.key {{ white-space: nowrap; }}
.key i {{ display: inline-block; width: 0.8em; height: 0.8em; border-radius: 2px; margin: 0 6px 0 16px; vertical-align: -0.05em; }}
.foot {{ position: absolute; left: {pad}px; right: {pad}px; bottom: {round(h * 0.07)}px; display: flex; justify-content: space-between;
        font: 500 {round(h * 0.032)}px/1 var(--sans); color: var(--dim); }}
</style></head>
<body><div class="card">
<div class="head">{logo_svg}<div class="name">{t['name']}</div></div>
<div class="tag">{t['tagline']}</div>
<div class="strip">{strip}<div class="fig"><span>{t['figure']}</span><span class="key">{key}</span></div></div>
<div class="foot"><span>{t['event']}</span><span>{t['track']}</span></div>
</div></body></html>
"""


def rel(from_dir, to_dir):
    return os.path.relpath(to_dir, from_dir)
