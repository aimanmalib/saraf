# 0009 — Submission text, demo film and cards are drawn from the evidence

Date: 2026-12-04 · Status: accepted

## Context

The entry needs a DoraHacks form text, a demo video under three minutes and a thumbnail/social card. All three quote
figures (swaps decided, fee changes closed, loop latency, parity, back test). The README already renders every figure
from `docs/evidence/` (ADR 0008); hand-written copies would drift. The track asks to see the AI as part of the running
system, so the film has to show the network deciding real swaps, not a mock-up.

## Decision

1. **One source of values.** `scripts/lib/subvalues.py` turns the files the README reads (`readme.gather`: live.json,
   model.json, the parity fixture, deployments/) into `{{placeholder}}` values. A missing source (the video link before
   upload) becomes a visible `⟨pending` mark, never a guess.
2. **BUIDL text.** `scripts/buidl.py` fills `docs/hantar/buidl.template.md` into `docs/hantar/BUIDL.md`, with the README's
   contracts table (source links made absolute to the repository) and the judges' two loops. `--check` exits 1 while a
   value is pending or the file is stale. The back test is stated with its trade-off: a fixed 100 bps fee scores higher
   for providers but charges every trade 100 bps and keeps less volume.
3. **Film script.** `video/storyboard.json` holds every word and scene time; `scripts/video_script.py` writes the shared
   pipeline's `video/skrip.json` + `video/filem.json` and `docs/hantar/SKRIP-VIDEO.md` (pattern of the author's Sekejap
   entry, MIT). Spoken text spells numbers and units (`100 bps` → "one hundred basis points"). `--check` fails when a
   line cannot fit before the next or a file is stale; it runs in the unit tests.
4. **The take is the recorded run, replayed at 1x.** No new transactions are spent: `scripts/lib/filmdata.py` takes
   swaps 26–29 of the measured run (`config/saraf.json` `video.take`), the window where two calm readings are followed by
   two toxic ones and the callback raising the fee from 5 to 100 bps (`feeBps()` read at blocks 67201641 and 67201643).
   Every event appears at the second the measuring script saw it; a reactive transaction the public Lasna RPC served
   late appears late, as live.md explains. The network diagram shows each decision's real features and logits; hidden
   activations are not recorded, so the hidden layer only flashes, it does not claim values.
5. **Look.** The logo's world: ink `#0e1622`, slate rules, mist text, teal for the network and calm, coral for toxic
   and the fee raise. Instrument Sans for words, JetBrains Mono only for logits, hashes, blocks and times (both SIL OFL,
   `video/assets/FONTS.md`). Tokens live in `video/assets/theme.css`; the film template repeats them and a test checks.
6. **Cards.** `scripts/cards.py` renders `docs/media/cards/youtube-thumbnail.jpg` (1280×720) and `social-preview.png`
   (1280×640) with Playwright Chromium. The picture is the run itself: one cell per decided swap coloured by tier, the
   swaps whose decision changed the fee ringed. `docs/media/cards/JANA.json` records the source commit and sha256 of
   page, inputs and image; `tests/test_script_hantar.py` turns red when a card is stale.
7. **Voice.** The owner's cloned voice through the shared pipeline (`pakej video suara`), labelled on the end card and in
   `video/kongsi.txt` as an AI clone of the author's own voice. The rendered film, voice cache and work files stay out
   of git (`video/.gitignore`); `video/JANA.json` records the film's sha256.

## Rollback

Delete the storyboard, the three scripts, their library modules and outputs, and the `submission`, `video` and `cards`
blocks of the config; nothing else depends on them. A re-measured run needs `python3 scripts/readme.py`,
`scripts/buidl.py`, `scripts/video_script.py` and `scripts/cards.py`, then `pakej video suara|bina|akhir`.

## Result (4 Dec 2026)

`video/demo.mp4` rendered by the shared pipeline: 113 s, 1920×1080, audio 112.98 s, −16.5 LUFS, true peak −3.3 dBTP
(all three pipeline checks pass; sha256 in `video/JANA.json`). `scripts/subtitles.py` writes `video/demo.srt` from the
built film's captions for the upload. The file, its subtitles and the thumbnail go to the owner's file drop; the
upload and the form are the owner's side.
