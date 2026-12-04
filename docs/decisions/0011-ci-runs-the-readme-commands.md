# 0011 — CI runs the README "Run it" commands verbatim

Date: 2026-12-04 · Status: accepted

## Context

The README tells judges to run four commands after cloning. A command shown to a reader that nobody runs exactly as
written drifts: a renamed flag or a Python feature newer than the stated minimum breaks the judge's first minute while
every local test stays green. The repo had no CI, so a public visitor also saw no check on any commit.

## Decision

- `.github/workflows/ci.yml` runs the four commands (`scripts/gerbang-ujian.sh`, `python3 -m model.build --check`,
  `scripts/deploy.sh --kering`, `scripts/readme.py --check`) as separate steps, on Python 3.10 (the floor the README
  states) and 3.12, Foundry pinned to the version used locally. Offline: no RPC, no keys, read-only token.
- `tests/test_ci.py` parses the README block and the workflow and fails if the command lists differ or the stated
  Python floor is missing from the matrix, so the README and CI cannot drift silently.
- Measured before committing, in a clean `git archive` copy: all four commands exit 0 on Python 3.12 and 3.10;
  the model retrain check takes 53 s (3.12) and 111 s (3.10) on the build host.

## Consequences

Every push to `main` costs two short runner jobs. Rolling back is deleting the workflow and the test together.
