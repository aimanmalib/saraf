## What and why

## How I tested it

- [ ] `bash scripts/gerbang-ujian.sh` (shell syntax, Solidity format, build, Solidity tests, Python tests)
- [ ] If this changes the model, the features or the fixed-point maths: `python3 -m model.build` re-run and the parity fixture still passes bit for bit
- [ ] If this changes who may set the fee or switch the model: a test that fails without this change
- [ ] If this changes a measured figure: regenerated with `scripts/measure.py --report` / `scripts/readme.py`, not edited by hand
