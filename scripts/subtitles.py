#!/usr/bin/env python3
"""Writes an SRT subtitle file from the captions of the built film (video/index.html, written by the shared
pipeline from the voice timing), so the uploaded video carries the same words at the same seconds as the burned-in
captions. Usage: python3 scripts/subtitles.py [OUT.srt] (default: next to video/demo.mp4)."""

import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAP = re.compile(r'class="clip cap" data-start="([\d.]+)" data-duration="([\d.]+)"[^>]*><span>(.*?)</span>', re.S)


def stamp(s):
    ms = round(s * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def srt(page):
    caps = sorted((float(a), float(b), html.unescape(t).strip()) for a, b, t in CAP.findall(page))
    return "".join(f"{i}\n{stamp(a)} --> {stamp(a + d)}\n{t}\n\n" for i, (a, d, t) in enumerate(caps, 1))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = Path(argv[0]) if argv else ROOT / "video" / "demo.srt"
    text = srt((ROOT / "video" / "index.html").read_text(encoding="utf-8"))
    if not text:
        print("subtitles: no captions in video/index.html; run the shared pipeline's build first")
        return 1
    out.write_text(text, encoding="utf-8")
    print(f"subtitles: wrote {out} ({text.count(' --> ')} captions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
