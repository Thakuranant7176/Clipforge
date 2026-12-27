# Detection upgrade audit and implementation plan — 2026-12-03

## Baseline audit
The active smart path is LiveCapture.tsx → smart_capture.py → local server.generate_reply → MLX-VLM Qwen3.5-9B-4bit. Whisper-small-mlx provides timed words. Inputs are transcript, RMS peaks and sampled pixel-change magnitudes, not video embeddings, facial-emotion classification or live chat. The older Rust detector/review/render path is separate. SQLite workspace lives at ~/Movies/ClipForge/clipforge.db. Smart job recovery uses atomic progress.json files.

Root causes: one unconstrained semantic selection call; boolean complete without climax/aftermath evidence; 10–90s filter; only 0.5s/0.7s padding; no explicit missing-footage map; temporal-only duplicate suppression; transcripts/features recomputed over carry; smart exports bypass the existing review queue and discard source context after export. Overlap/pending context and transactional carry commit already exist and must be preserved.

Baseline evidence: prior real five-minute YouTube analysis selected a 12.6s highlight; no human ratings or labelled ground-truth intervals exist, so acceptance/incomplete/error rates are unknown. Packet timestamp checks are not human lip-sync evaluation. No weights will change and no additional large model will be downloaded.

## Ordered implementation
1. Phase 1: validated versioned settings and SQLite persistence; three logical roles sharing the loaded Qwen worker; configurable normalized scoring, climax/boundary validation, duplicate consolidation and candidate states; cached evidence; persisted review assets; explicit recovery state machine and gap metadata; functioning Quality Control UI. Add deterministic boundary/recovery/settings regression tests and compile the app.
2. Phase 2 only after Phase 1 checks: immutable prediction records, append-only human feedback, corrections/missed moments, review actions, deterministic source-grouped JSONL datasets and analytics. Add schema, preservation, reproducibility and leakage tests.
3. Package and deploy; document exact evidence, modified files, recommended defaults, limitations and fine-tuning prerequisites. No model-quality improvement claims without labelled comparisons.

## Constraints
One AI inference at a time on 16 GB; at most three captures. No fake chat/reaction data. Caption style/position, full-frame versus saved-region layout and review gating are supported editing controls. Zooms/transitions/silence removal will not be exposed without a working implementation. Capture reconnects run independently of analysis, with bounded attempts/deadlines and explicit gaps; no silent DVR recovery assumption.
