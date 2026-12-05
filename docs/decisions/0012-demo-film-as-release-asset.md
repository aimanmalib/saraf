# 0012 — The demo film is a GitHub release asset

Date: 2026-12-04 · Status: accepted

## Context

The submission form requires a video link, and the README head should open with it. The film (113 s, rendered and
measured in `video/JANA.json`) was waiting for a YouTube upload that depends on another person's time. Until then the
BUIDL text carried a pending mark and the README head had no film link.

## Decision

- Release `v1.0.0` of this repository carries `saraf-demo.mp4` as an asset. Its sha256 equals `sha256_mp4` in
  `video/JANA.json`; the mp4 itself is not committed (6.6 MB of binary in git history for no reader benefit).
- `config/saraf.json` `submission.video_url` points at the asset. `submission.video_record` names the render record;
  `scripts/buidl.py` reads the film length from it, so the form never states a typed-in length.
- Both README heads open their link row with «▶︎ … 113 s» to the same URL, with the YouTube thumbnail card under the
  row in the English README. `tests/test_script_hantar.py` fails when the first link stops being the configured film
  or the length drifts from the record.

## Consequences

- While the repository is private the asset URL answers 404 to anyone signed out. It resolves once the repository is
  made public, which the submission needs anyway.
- The YouTube upload arrived (https://youtu.be/YMeE5X6aZBI). It sits in its own key, `submission.youtube_url`, rather
  than replacing `video_url`: a YouTube page plays inline for a judge on any device, and the MP4 asset stays as the
  fallback if the video is ever unavailable. Both README heads open with «▶︎ … 113 s» to YouTube followed by the MP4
  link, the thumbnail card links to YouTube, and BUIDL.md Links lists both. The README test checks the order and that
  the MP4 link is still there.
- Rollback: empty `youtube_url` brings a pending mark back to BUIDL.md and the README test skips; point the two README
  heads back at `video_url`.
