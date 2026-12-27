# ClipForge 0.2.0 — local release report

Date: 2026-12-09. This report supersedes historical “not implemented” statements in the original foundation documents. Scope: the owner's Final Development, Model Specialisation and Production Deployment request. No external publication, extended training or large model download was performed.

## Readiness

The local app has an integrated source → transcription → detection → review → editing → export workflow. Experimental training can remain unused. This is a local release, not a certified commercial distribution or a claim of human-level highlight judgement. Native 0.2.0 was installed, its ad-hoc signature verified, and the running production health endpoint reports ready with baseline Qwen selected. Details are in `15_PRODUCTION_PROGRESS.md` and `08_TEST_RESULTS.md`.

## Audit and architecture

The existing native Tauri 2 / React / Rust app, FastAPI sidecar, browser-session integration, capture recovery, three-role detector, date/channel storage and feedback pipeline were preserved. The audit found premature composition of source footage, missing full vertical smart exports, no caption-text/crop workspace, synchronous exports, missing model management, missing training rights declarations and stale setup documentation.

```mermaid
flowchart LR
  UI[Native dashboard] --> API[Loopback FastAPI]
  API --> Capture[Independent capture sessions]
  Capture --> Windows[240 s new footage + 60 s carry]
  Windows --> Evidence[Whisper + measured audio/visual/chat]
  Evidence --> Qwen[One serialized Qwen instance: detector/director/editor]
  Qwen --> Review[Immutable predictions + retained original framing]
  Review --> Edits[Versioned edits and append-only feedback]
  Edits --> Queue[Persistent bounded job queue]
  Queue --> Export[FFmpeg VideoToolbox MP4 + ASS/edit/posting sidecars]
  Edits --> Data[Permission-filtered source-grouped JSONL]
  Data --> Lab[Exclusive local adapter worker]
  Lab --> Registry[Manual evaluation/approval/deploy/rollback]
```

Capture remains independent from the single AI worker. Up to three sources are accepted; one is the conservative starting point for long-running use. Training requires captures to stop. The queue serializes heavy jobs and gives previews priority. Restarted running jobs become interrupted, with explicit retry. Source capture checkpoints retain storage dates across midnight and source-specific folders across simultaneous sessions.

## Functionality by phase

| Phase | Implemented and verified scope | Limits |
|---|---|---|
| V1 | Existing live/VOD/local intake, recovery, overlap, duplicate-source prevention, immutable original framing for new smart recordings; null-gap restart regression fixed | Live platform access still depends on source availability and sign-in/rate limits; no unsupported DVR gap recovery |
| V2 | Approval/rejection/rating/reasons, corrected bounds/captions/edits, separate training and commercial permissions, immutable predictions, deterministic grouped JSONL, negative/preference examples, fixture exclusion from training | Production has no established permission-backed human-labelled evaluation corpus; test approvals are not human quality evidence |
| V3 | Frozen 4-bit base, conservative LoRA configuration, isolated worker, checkpoint save/reload, progress/cancel, adapter-weight resume, registry, held-out baseline/adapter comparisons, manual approval/deployment/rollback | No extended training or promoted experimental model; human acceptance/climax metrics remain unavailable without suitable annotations; resume uses a fresh optimizer |
| V4 | RMS/dB changes, silence, zero-crossing rate, visual changes, facecam-region motion, adaptive comparison sampling, spam-reduced timestamped chat import, compact model evidence, optional two-stage gate | No live chat account connector, reliable laughter/emotion classifier, named game-event recognizer or automatic camera-region detector. The gate is experimental and defaults off |
| V5 | Default 1080×1920; blurred fit, gameplay/reaction/split/source layouts; crop correction; six caption styles, fonts/colour/position, word edits; zoom spans, protected manual cuts, fades; normalization/limiter/voice/noise controls; six edit presets; preview, undo/redo, saved revisions, batch export, cancellation/retry, posting drafts | Crop regions are selected manually. Suspense/silence is not automatically cut. Metadata drafts need review. Legacy DaVinci export is preserved; a fresh Resolve import was not tested |
| V6 | Overview, Processing Queue, Quality Control, Model Lab, System Health, backups and staged restore, confirmed disposable-preview cleanup, privacy-filtered diagnostic export, dependency checks, rotating local JSON logs, managed-runtime discovery, setup/start scripts | GUI controls were compiled and API paths exercised; no desktop GUI automation tool was available. Commercial signing/notarization and complete redistribution clearance are outstanding |

## Principal file changes

New Python modules: `editing.py`, `render_engine.py`, `editor_api.py`, `job_queue.py`, `features.py`, `model_lab.py`, `training_worker.py`, `system_api.py`.

Updated Python integration: `server.py`, `smart_capture.py`, `live_capture.py`, `directors.py`, `quality.py`, `feedback.py`. Added/extended tests: `test_editing.py`, `test_editor_api.py`, `test_production.py`, feedback fixtures.

New frontend: `ClipEditor.tsx`, `ProcessingQueue.tsx`, `ModelLab.tsx`, `SystemHealth.tsx`. Updated `App.tsx`, `App.css`, `QualityReview.tsx`, `QualityControl.tsx`, `LiveCapture.tsx`. Updated native graceful shutdown in `desktop/src-tauri/src/system.rs`, package versions, setup/start/doctor/test commands and documentation. Existing uncommitted project work was preserved.

## Database and storage changes

All schema changes are additive. `quality_candidates.original` remains immutable. `quality_feedback` remains append-only. New tables: `edit_revisions` (immutable updates), `pipeline_jobs`, `schema_migrations`, `model_registry`, `model_selection`. Migration marker 2 records the persistent queue; marker 3 records registry/selection. Older JSON feedback and edit fields use defaults. No existing footage was migrated or deleted.

Defaults: clips in the selected main folder (`~/Clips` on this Mac); database `~/Movies/ClipForge/clipforge.db`; model lab and maintenance in `~/Library/Application Support/ClipForge/`. New smart source retention preserves the original framing; older composed sources cannot recover pixels already cropped away. Export copies atomically into the selected destination, including another filesystem.

Backups use SQLite's backup API, include database/configuration/feedback/registry state, and exclude media/model binaries/cookies. Restore requires typed confirmation, creates a safety backup and applies at next service startup. Cleanup previews only disposable render intermediates and previews older than the chosen age; originals, exports, datasets, adapters and backups are protected.

## Model compatibility and measurements

Actual host: Apple M5, 17,179,869,184 bytes unified RAM. Cached model: `mlx-community/Qwen3.5-9B-4bit`, `Qwen3_5ForConditionalGeneration`, 32 language layers, affine 4-bit/group 64, MLX-VLM 0.8.0. MLX-LM is not installed or required. Framework accounting reported 9,409,812,208 parameters with the 139,264-parameter probe adapter attached: 9,409,672,944 base logical parameters by that helper (quantized matrix elements reconstructed; this is not file size).

A real **one-step synthetic infrastructure probe** completed: batch 1, rank 4, completion-only loss, gradient checkpointing, no compiled training, two late attention layers (27 and 31, q/v projections). Only LoRA parameters were trainable. Base weights stayed frozen. Adapter saving and reloading followed by inference passed in 8.81 seconds, with 6,056,931,409 bytes peak MLX allocation. This proves architecture/serialization compatibility, not quality improvement or long-run training stability. The synthetic adapter was never installed as the production model.

The API deployment/rollback path was also exercised in an isolated test registry: load the probe adapter, generate, restore the baseline. The real registry remains on `ClipForge-Qwen-v0`.

| Measurement | Observed result | Interpretation |
|---|---|---|
| Python regression suite | 69 tests, 0.642 seconds at the recorded run | Pure/API/failure checks; not a quality benchmark |
| New 13.3-second vertical render | 1080×1920, 8.70 seconds | Blurred fit, captions, voice/noise processing; full decode passed |
| End-to-end preview / approved export | 540×960 in 4.93 s / 1080×1920 in 6.70 s | 16.78-second exported clip, DM Sans captions; A/V timing tolerances passed |
| Three simultaneous real-time local capture replays | Three independent folders, three segments each, ~12.05 s per source; 11.77 s elapsed | Local demux replay, not sustained live-network or thermal certification |
| Capture processes peak combined RSS | 75,055,104 bytes | FFmpeg processes only |
| Observed staged-analysis peak | ~7,728 MiB MLX, ~4,827 MiB process high-water mark | Overlapping unified-memory measures; do not add them |

The end-to-end run included debugging retries and cached role outputs, so its elapsed wall time is **not** presented as a clean throughput benchmark. The earlier 129-second/300-second-source baseline remains historical. No acceptance-rate or viral-performance improvement is claimed.

## Verification evidence

The isolated acceptance run ingested the existing authorised 300-second gaming sample, generated word timestamps, measured audio/video evidence, carried unfinished events across windows and produced two retained review candidates. A test correction extended a clip start and changed caption styling/position. Preview, immutable edit revision, simulated approval, queued MP4 export, byte-range playback (HTTP 206), batch export and full decode passed. Original predictions remained unchanged.

The real-media technical approval was explicitly excluded from training. Dataset export without training permission returned 409. A separate, generated blue-video/tone fixture exercised deterministic three-task JSONL export; those examples are labelled `test_fixture` and excluded from Model Lab training. No synthetic test labels were placed in the production database.

A restart preserved scoped settings, feedback, edit versions, export references and baseline model selection. An injected running-job fixture recovered as interrupted. Controlled tests cover recovery retries/deadlines, cancellation, ended streams, gaps, malformed model results, boundary protection, low disk, high-memory refusal, missing dependency reporting, append-only feedback, source-grouped splits, permission checks, backup/restore and protected cleanup.

Fixed during acceptance: standalone Whisper FFmpeg discovery; legacy checkpoint `gaps: null`; confidence metadata leaking into strict editable-caption payloads; selected advanced edits being overwritten by the simple review form; destination-volume atomic export handling; local caption font availability. Media is preserved on failure.

Detailed machine-readable evidence is in the task workspace under `work/production-verification/`. The user-facing report and sample export are copied into `outputs/`.

## Installation and launch

On this configured Mac, open `~/Applications/ClipForge.app`. No separate terminal servers are needed. The startup command is:

```sh
open "$HOME/Applications/ClipForge.app"
```

The repository's `./start.command` does the same. The dashboard is the native app; its backend normally listens at `http://127.0.0.1:8765` (the desktop discovers another port if occupied). `/health` is a backend health endpoint, not a browser dashboard.

To rebuild/install from the checkout, quit ClipForge and run `./setup-macos.command`. It prefers the existing managed runtime, installs Python requirements, builds the app and copies sidecar/fonts. On a fresh machine it requires Xcode Command Line Tools and Homebrew if managed dependencies are absent. It does not download model weights; uncached models are reported explicitly instead of triggering an unapproved large download. This Mac already has both Qwen and Whisper cached. Fresh-machine provisioning was not independently tested.

## Daily workflow

1. Open ClipForge. Choose Live, Recorded video, or Local video in the source controls.
2. Paste an accessible YouTube/Twitch link, or choose a video file. Enable the saved Brave session when the source requires it. Complete macOS Keychain consent directly in macOS if requested.
3. Preview the source and choose facecam/gameplay regions when desired. Start capture/analysis. The original source-start date and channel folder remain fixed through midnight.
4. Open Clip Library / AI highlight review. Inspect the source, choose Open clip editor, adjust range, crop, layout, captions and audio. Render a preview.
5. Save approval for that exact edit, then queue the export. For several clips, select approved editor versions and use batch export. Processing Queue shows progress, retry and cancellation. Show export opens Finder.
6. Posting drafts are suggestions saved beside the MP4. Nothing is uploaded or published.

## Training-data and first-adapter workflow

Review real clips honestly: rate, correct or reject them, including missed events and negatives. In Clip Editor, enable training permission only when the source licence/permission actually allows it; commercial permission is separate. Add a game/category where known. Export versioned JSONL from the feedback panel.

Model Lab shows task counts and blockers. Each task requires at least 20 training examples and two validation/two test examples across at least three independent source groups. These are infrastructure minimums, not a guarantee of a useful model. Source-group hashing can leave small datasets with empty splits; collect more distinct sessions rather than moving related examples across splits.

Stop capture and let processing finish. The verified compatibility result is available; rerun its one-step check after a framework/model change. Choose task, rank, step count, sequence length and learning rate, then explicitly start training. Evidence is reduced to proposed-range context with timed phrases and measured cues; over-budget examples are rejected rather than silently truncating labels. Progress and cancellation are in Processing Queue. Checkpoints can resume adapter weights with a new optimizer. No extended training starts automatically.

After training, run Compare baseline and adapter. Inspect held-out predictions, structured validity, latency and available task metrics. Human clip/edit acceptance and climax quality need real review and are reported as unavailable when unlabelled. Approve only after review, deploy manually, and use Roll back to original Qwen when needed. Original model weights are never overwritten.

## Troubleshooting and limits

- No review candidates: inspect source/transcript and quality settings. Quiet or visually important moments can be missed; the gate remains off by default. A high score is model judgement, not proof of entertainment. Ads/sponsorships and weak-context clips may still need rejection.
- “Sections saved” is capture progress, not an exported-clip count. Review and approve a candidate to create the final MP4.
- YouTube challenge: confirm playback/sign-in in Brave and retry after the displayed cooldown. ClipForge does not bypass platform restrictions. Twitch and currently live sources need fresh service acceptance tests.
- Failed analysis: footage stays in its temporary/review folder; use retry after resolving the reported cause. Logs: `~/Library/Application Support/ClipForge/Logs/sidecar.jsonl` (rotating local logs).
- Missing model/dependency: System Health and `doctor.command` identify the problem. Existing footage remains intact.
- Low storage/memory: stop extra sources; use the protected cleanup preview. The 16 GB machine uses one AI worker; long multi-stream thermal behaviour is not certified.
- Backup restore: quit and reopen after scheduling it. A safety backup exists; media files are never replaced by database restoration.
- Captions: timestamps are ASR estimates. Numeric A/V alignment checks passed; human lip-sync and transcription accuracy still require preview review.
- GUI and Resolve: native bundle build and service launch checks are separate from a full manual GUI/Resolve acceptance pass; the latter remain outstanding.

## Licences and commercial foundation

The exact cached model card identifies Apache-2.0: [Qwen MLX model card](https://huggingface.co/mlx-community/Qwen3.5-9B-4bit). The inspected MLX-VLM trainer supports adapter save/load in the installed runtime; the actual compatibility probe is stronger evidence for this architecture than a general library claim. [MLX-VLM upstream](https://github.com/Blaizzy/mlx-vlm).

The installed FFmpeg 9.1 binary reports `--enable-gpl --enable-version3` and GPL v3-or-later in `ffmpeg -L`. Treat its redistribution requirements as unresolved before shipping a commercial bundle; the local build uses it as an external executable. [FFmpeg licensing details](https://ffmpeg.org/legal.html). Python dependency metadata for 96 installed packages was exported; a complete transitive Rust/npm/binary notice and source-obligation review remains necessary. Bundled font licences are preserved. There is no telemetry, payment system, cloud inference or automatic posting. Developer ID signing/notarization requires the owner's distribution identity.

## Release checklist

- [x] Existing functionality preserved with regression coverage.
- [x] Real source analysis and captioned vertical rendering exercised.
- [x] Review corrections, queues, permission filtering and restart persistence exercised.
- [x] Adapter-only backward/save/reload and isolated deployment/rollback exercised.
- [x] Local-source concurrency and recovery failure simulations exercised.
- [x] Production baseline model retained; no useful-model training claimed.
- [ ] Human highlight-quality acceptance and representative game/streamer evaluation corpus.
- [ ] Sustained real-network simultaneous YouTube/Twitch capture, thermals and live chat account integration.
- [ ] Full desktop GUI click-through and fresh DaVinci Resolve import.
- [ ] Fresh-machine installation acceptance and commercial signing/licence clearance.

These remaining evidence/dependency limits do not block ordinary local clipping, review and export.
