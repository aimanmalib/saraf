#!/usr/bin/env python3
"""Writes docs/hantar/BUIDL.md (the DoraHacks form text) from its template, config/saraf.json `submission`,
deployments/ and docs/evidence/ (the same values as the README). No network. `--check` writes nothing and exits 1
while any value is still pending (the video link before upload) or BUIDL.md is out of date."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import ROOT, load_config, load_json  # noqa: E402
from readme import gather  # noqa: E402
from readmeblocks import contracts, judges  # noqa: E402
from subvalues import pending_lines, render, values  # noqa: E402


def links(cfg, root=ROOT):
    """Deck PDF and CI run links. A configured file that is not in the repo is an error, not a dead link."""
    sub, out = cfg["submission"], {}
    for key in ("deck", "ci"):
        rel = sub["links"][key]
        if not (root / rel).is_file():
            raise FileNotFoundError(f"submission.links.{key}: {rel} is not in the repository")
        out[key + "_path"] = rel
    out["deck_url"] = sub["repo_url"] + "/blob/main/" + sub["links"]["deck"]
    out["ci_url"] = sub["repo_url"] + "/actions/workflows/" + Path(sub["links"]["ci"]).name
    out["video_s"] = video_seconds(cfg, root)
    out["pages_url"] = pages_url(sub)
    return out


def pages_url(sub):
    """The live decisions page on GitHub Pages: https://<owner>.github.io/<repo>/web/ for this repository (ADR 0014)."""
    owner, name = sub["repo_url"].rstrip("/").split("/")[-2:]
    want = f"https://{owner.lower()}.github.io/{name}/web/"
    if sub.get("pages_url") != want:
        raise ValueError(f"submission.pages_url must be {want} (GitHub Pages of {sub['repo_url']}, folder web/)")
    return want


def video_seconds(cfg, root=ROOT):
    """Film length in whole seconds, from the render record (video/JANA.json), so the form never states a guess."""
    return str(round(load_json(root / cfg["submission"]["video_record"])["ukur"]["tempoh_video"]))


def build(cfg, root=ROOT):
    data = gather(cfg, root)
    vals = values(data, cfg)
    blob = cfg["submission"]["repo_url"] + "/blob/main/"
    table = "\n".join(contracts(data["deployments"], cfg)).replace("](src/", "](" + blob + "src/")
    vals.update(contracts_table=table, judge_loops="\n".join(judges(data["live"], cfg)[2:4]))
    vals.update(links(cfg, root))
    return render((root / cfg["submission"]["template"]).read_text(encoding="utf-8"), vals)


def main(argv=None, root=ROOT, out=print):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="exit 1 if anything is pending or BUIDL.md is stale")
    args = ap.parse_args(argv)
    cfg = load_config(root / "config" / "saraf.json")
    text, path = build(cfg, root), root / cfg["submission"]["out"]
    left = pending_lines(text, cfg)
    if args.check:
        stale = not path.exists() or path.read_text(encoding="utf-8") != text
        for ln in left:
            out(f"pending: {ln.strip()}")
        if stale:
            out(f"stale: {cfg['submission']['out']} differs from the template; run python3 scripts/buidl.py")
        return 1 if left or stale else 0
    path.write_text(text, encoding="utf-8")
    out(f"buidl: wrote {cfg['submission']['out']} ({len(left)} line(s) still pending)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
