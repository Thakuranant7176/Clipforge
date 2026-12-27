# ClipForge 0.2.3 — AI selection quality

Installed and opened on 2026-12-10. The native app and local backend report 0.2.3; backend health is ready. Grounded review is enabled. Qwen remains the original ClipForge-Qwen-v0 / mlx-community/Qwen3.5-9B-4bit. No model training, adapter promotion or model download occurred.

## What changed

- Candidate discovery receives relevant detection controls instead of unrelated capture, recovery and boundary settings. Prompts distinguish a specific narrated event from loudness, ordinary introductions, travel or sponsor acknowledgments. Missing chat/camera cues do not disqualify transcript-supported events.
- A separate evidence reviewer requires timestamped, verbatim setup and payoff citations. Code checks those citations against the actual ASR words inside the candidate context. Unsupported citations and routine filler are rejected; concrete unfinished events retain context for the next window.
- Directed boundaries cannot discard the cited setup or payoff. Final weighted scores below the configured threshold are rejected even when a short clip would otherwise enter the review queue. Default score thresholds were not lowered.
- Editing instructions prioritize readable captions and preserved dialogue; emphasis needs an evidenced moment. The existing editing controls remain available.
- Candidate review displays the evidence decision explanation. Quality Control → Detection, boundaries, editing and recovery settings → Grounded review enables/disables the additional reviewer. New analysis uses the revised policy; existing clips and immutable predictions are preserved.

## Verification

91 Python tests passed in 0.729 seconds, covering citation mismatches, wrong timestamps, out-of-context evidence, unfinished-event handling, boundary preservation and score-threshold enforcement. TypeScript/Vite and native Tauri packaging passed. Installed signature verified; installed Python source matches the checked source; backend health ready; original model selected.

A local five-case reviewer comparison rejected two previously accepted weak clips from the real 300-second recording (“Monster Truck & Fisherman's Friend” and “Stream Sponsorship & Reaction”). It also kept a synthetic failed-challenge joke, rejected synthetic routine sponsor/travel speech, and deferred a synthetic unfinished challenge. Reviewer calls took 5.66–6.94 seconds in this small run.

The full detector → reviewer → director → boundary verifier → editor flow then retained the synthetic joke from 0.0 to 25.9 seconds, including its final punchline, with score 79.92 at the unchanged 75 threshold. Five local model calls took 38.23 seconds total. This exercised local production Python orchestration against the existing model service with an isolated database; the HTTP evaluation endpoint capped responses at 2048 tokens, while production calls allow 2400. No video was rendered in this transcript-only check.

Initial checks exposed over-rejection: the first reviewer prompt rejected the joke and unfinished event; it was balanced and rechecked. The full detector initially returned an empty list; clarifying the task alone did not resolve it, while limiting its settings input did. These fixtures informed prompt calibration and are not held-out quality measurements. All test fixtures remain outside production feedback/training data.

## Limits and next step

This is an inference-policy improvement, not trained weights or a demonstrated increase in audience engagement. Five examples cannot establish broad precision/recall. ASR can be wrong, and matching a quote verifies transcript grounding rather than objective truth or entertainment. Silent or purely visual highlights may be missed; Grounded review can be disabled for comparison. Numeric motion/audio features do not provide semantic gameplay recognition. No new live-platform, long-duration, A/V-render or full GUI click-through verification is claimed for this release.

Production still has zero human-reviewed, training-authorized examples. The next useful step is to approve/reject real clips and correct their boundaries in ClipForge. A separate permission-backed evaluation corpus is needed before tuning weights or claiming general quality gains.

A pre-install app/code/database backup was retained in work/ai-quality. Raw comparison, full-flow and installed-health records accompany this report. User media was not deleted or reprocessed.
