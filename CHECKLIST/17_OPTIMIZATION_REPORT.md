# ClipForge 0.2.1 — optimization verification

Implemented 2026-12-09. Detection thresholds, model, inference passes, clip boundaries, export resolution and caption accuracy settings were preserved.

## Changes

- Separate speech and feature caches. Scoring/caption/boundary changes reuse both; feature-extraction settings invalidate only features; ASR model/version changes invalidate only speech. File identity includes resolved path, device/inode, size and nanosecond modification/change timestamps. Writes are atomic. Corrupt JSON is recomputed and failed work is not cached.
- Batch latest-feedback reads and reuse the candidate snapshot within analytics. Added an index on feedback candidate/id. Editor and feedback lookups now fetch one candidate by primary key instead of decoding the entire library. Model Lab prepares its dataset once for the three task-readiness counts.
- Replaced repeated scans of every chat sender in a bucket with constant-time per-sender counts. Duplicate suppression and the five-message cap are unchanged.

## Measured results

| Check | Before | After | Result |
|---|---:|---:|---|
| Analytics, 500 synthetic clips, median of 5 | 173.6 ms | 33.1 ms | 5.25× faster; identical response |
| Dataset preparation, same library, median of 5 | 74.7 ms | 29.5 ms | 2.53× faster; identical rows |
| Chat aggregation, 6,000 synthetic messages, median of 3 | 341.8 ms | 10.6 ms | 32.14× faster; identical counts |
| Real 10-second media evidence, first computation vs changed-quality cache reuse | 4.778 s | 2.43 ms | Identical 34-word transcript and measured features; no second ASR/feature call |

The cache row compares cold computation with a valid cache hit, not cold inference speed before/after. These are component measurements, not a claim that entire new-video processing is 5× faster. Qwen inference remains the main cost for uncached video; this release does not shorten its reasoning or reduce quality settings. Memory reductions were not independently quantified.

## Validation

76 regression tests passed (0.649 s). Added cache invalidation, corrupted-cache recovery, source replacement, latest-feedback and chat-cap checks. Real ASR used the already running baseline Qwen/Whisper service, with no active captures. Synthetic benchmark data remained in an isolated database, never the user's library or training corpus. Native packaging and installed health are recorded in the development progress document.

Changed implementation: ai-sidecar/evidence_cache.py (new), smart_capture.py, quality_store.py, feedback.py, editor_api.py, model_lab.py, features.py; new tests/test_optimization.py; release-version metadata. No existing recordings or feedback were deleted. The additive feedback index is created automatically.

Raw measurements: work/optimization/result.json, real-cache-result.json, chat-result.json in the task workspace.

## Installed verification

Native ClipForge 0.2.1 was built, installed, ad-hoc signature verified and reopened. Production /health is ready, OpenAPI reports 0.2.1, analytics succeeds and original ClipForge-Qwen-v0 remains active. There were no active captures or queued jobs at restart.
