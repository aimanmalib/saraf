#!/usr/bin/env bash
# Offline test gate: shell syntax, Solidity format + build + unit tests (fork tests excluded), Python tests.
# No network. Foundry is called by absolute path because cron and non-interactive shells do not load it into PATH.
set -euo pipefail
cd "$(dirname "$0")/.."
FOUNDRY_BIN="${FOUNDRY_BIN:-$HOME/.foundry/bin}"
forge="$FOUNDRY_BIN/forge"
[ -x "$forge" ] || forge="$(command -v forge)"

for f in scripts/*.sh; do bash -n "$f"; done
"$forge" fmt --check
"$forge" build --quiet
if find test -name '*.t.sol' -not -path 'test/fork/*' | grep . >/dev/null; then
  "$forge" test --no-match-path 'test/fork/*' -q 2>&1 | tail -n 5
  test "${PIPESTATUS[0]}" -eq 0
fi
python3 -m unittest discover -s tests -t . -q
echo "gerbang-ujian: OK"
