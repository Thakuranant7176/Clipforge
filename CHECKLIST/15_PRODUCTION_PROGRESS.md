# Final development progress — started 2026-12-08

Authority: owner request in attachment 2db65931-31d8-4eaa-b58a-5457168f4222. Tests and short compatibility experiments authorized; extended training, large model downloads and automatic promotion prohibited. Preserve all user media and original predictions. No subagent delegation requested.

## Audit baseline
- Actual machine: Apple M5, 17,179,869,184 bytes unified RAM.
- Model: cached mlx-community/Qwen3.5-9B-4bit, Qwen3_5ForConditionalGeneration, 32 text layers, affine 4-bit/group 64, MLX-VLM 0.8.0. MLX-LM not installed. Exact parameter count and adapter-training compatibility still to inspect.
- 48 Python tests pass (0.605s audit run). Last actual recording comparison: 129s staged analysis/300s source; ~7.1 GiB MLX allocator peak. This is not a new whole-app benchmark.
- Existing: Tauri/React/Rust desktop; Python capture/ASR/directors; stable date/channel folders; independent recovery and bounded capture backlog; local media and YouTube/Twitch VOD modes; HLS playback fix; browser preferences; settings; immutable predictions; feedback and grouped dataset exports.
- Critical gaps: smart capture currently composes regions before retaining review media; smart export preserves input aspect instead of default vertical; no caption text/crop edit workspace; synchronous render route lacks persistent queue/cancellation; no training registry/worker; no human-ground-truth evaluation corpus; no source-specific training-rights declaration.
- Other gaps: no chat ingestion, only RMS/pixel cues, no named emotion/game-event recognition, no multimodal gate, no backups/restore/retention controls, scattered navigation and stale historical docs.
- Repository has extensive existing uncommitted/untracked code. Preserve it; no reset/cleanup.

## Ordered implementation checklist
- [x] Inspect current runtime/model/hardware and run baseline tests.
- [x] Audit current docs and active integration points; authoritative release report is 16_RELEASE_0_2_REPORT.md.
- [x] Priority 1 / V1,V5: prevent duplicate captures; retain original framing for new smart sources; validated edit schema; actual vertical layouts/captions/audio/effects; non-destructive editor; durable render queue with cancellation/retry; real-media checks.
- [x] Priority 2 / V2: caption/edit corrections through append-only feedback; training rights and task data validation; readiness and labelled evaluation metrics.
- [x] Priority 3 / V4: synchronized lightweight audio/visual/region features, opt-in chat import/available service ingestion, two-stage gate and explanations; unavailable capabilities explicit.
- [x] Priority 4 / V3: verify installed trainer/adapter architecture; dataset conversion; training config/resource exclusion; real progress/cancel/checkpoints; registry/evaluation/deploy/rollback; no extended training.
- [x] Priority 5 / V6: system health/queue overview; backup/restore; safe retention preview/confirmed cleanup; diagnostics; startup/setup scripts; licence and distribution-readiness report.
- [~] Final QA: controlled failures, real end-to-end vertical export/correction/feedback/dataset/restart; simulated parallel capture/recovery; measured resources; build/install/launch and honest readiness report.

## Current blockers / verification limits
No permission-backed, human-reviewed training corpus is established. Training quality claims and model promotion cannot be justified without one. Existing test labels are synthetic and isolated. Current live/Twitch and sustained multi-stream thermal/network acceptance need explicit evidence. Signing/notarization for commercial distribution needs an Apple Developer identity; ad-hoc local installation remains usable. No promise of universal game-event/emotion recognition.

## Release result — 2026-12-09

Installed and launched ClipForge 0.2.0 at ~/Applications/ClipForge.app. Native packaging passed; ad-hoc signature verified. Production /health is ready; /models selects ClipForge-Qwen-v0; no model work is active; /system/health reports FFmpeg and all required installed Python dependencies. No restore is pending. A pre-install SQLite safety backup was created. Production training readiness correctly reports zero permission-backed examples.

Final regression run: 69 tests passed in 0.718 s. Real-media analysis produced two review candidates. Preview, corrected approval, batch export, HTTP range playback, full decode, original prediction integrity, separate training permission and restart persistence passed in an isolated database. A synthetic dataset fixture produced deterministic task exports and was excluded from model training. Three concurrent local replay captures kept separate folders. One-step adapter backward/save/reload and isolated deployment/rollback passed. No extended training, automatic production promotion or new model download occurred.

## Remaining acceptance limits

See 16_RELEASE_0_2_REPORT.md for exact evidence and limitations. Human highlight-quality assessment, a rights-backed held-out corpus, sustained network/thermal multi-stream testing, live chat credentials/integration, full native GUI click-through, Resolve import and commercial distribution clearance remain unverified or unavailable. The tested local clipping workflow does not depend on these experimental/distribution items.

## Resume point

The app is running on the original model. Collect actual user feedback before changing scoring or training. Do not import the isolated synthetic fixtures into production. Preserve user media and original predictions. For future work, start from the current release report and these explicit remaining limits, not the historical Session 8 snapshot.

## Optimization release — 0.2.1

User-requested optimization completed and installed. Separated evidence caches, batched analytics/feedback reads, targeted candidate queries and faster chat spam accounting. 76 tests passed; before/after benchmarks preserve identical results. Production app is ready on original Qwen. Exact measurements and scope: 17_OPTIMIZATION_REPORT.md.

## 0.2.2 — automatic framing

Automatic facecam/gameplay suggestions added using a small local YuNet detector. No-camera/ambiguous results preserve the source without a camera panel; manual/no-camera overrides available. 81 tests passed; real 5-frame camera detection, gameplay-only negative sample, split rendering and installed preview API verified. App installed and running. Details/limits: 18_AUTO_FRAMING.md.

## 2026-12-10 — 0.2.3 AI selection quality

Installed and running with the original Qwen weights. Added transcript-grounded evidence review, unfinished-event deferral and citation-preserving boundary validation; fixed below-threshold clips bypassing the score filter through review state. Detector input now excludes unrelated recovery/capture/boundary settings. 91 tests and native build passed. Five-case local reviewer comparison plus an isolated full detector-to-editor synthetic joke check passed after correcting over-rejection. These are calibration checks, not a held-out quality benchmark. Details, failures and limits: 19_AI_QUALITY.md.

## 2026-12-11 — 0.2.4 final clip exports

User selected automatic final exports. Seven recorded-video candidates had been held by manual review, not encoder failures. Added source-level export mode, direct queued final creation without fabricated feedback, persistent final playback and accurate final/review counts. All seven retained clips exported to their existing date/channel folder; 1080×1920 H.264/AAC, captions, full decode and HTTP range playback verified. 96 tests and native packaging passed. Installed and running; global automatic export enabled. See 20_FINAL_CLIP_EXPORTS.md for scope and limits.

## 2026-12-11 — 0.2.5 picture quality

Fixed over-enlargement of tiny automatic facecam crops: wider context, 2× enlargement cap accounting for zoom, blurred panel fill and 18 Mbps output default. Compatible normalized recorded downloads skip a redundant encode. Corrected verbose AI review explanations aborting analysis; existing video resumed past the failing window. 101 tests and native build passed. All seven earlier clips re-rendered, full decode/range playback/A/V tolerances checked; prior files and immutable predictions preserved. Installed and running. See 21_PICTURE_QUALITY.md for evidence and source-detail limits.

## 2026-12-12 — 0.2.6 export recovery

Owner confirmed deleted/moved dated folders; old exports were not restored. Added actual output/source existence flags and missing-file UI; made the over-rejecting experimental transcript veto opt-in; excluded rejected candidates from duplicate suppression; clarified event/context boundary prompts. Added bounded recorded-source API ranges and drained downloader stderr through an anonymous file to prevent pipe blockage. Original predictions, human feedback and weights preserved. Automatic exports enabled. Native packaging and 107 tests passed. Fresh captioned export completed through the installed YouTube workflow and was revealed from Clip Library in Finder. Exact evidence, follow-up and limits: 22_EXPORT_RECOVERY.md.

Final follow-up: bounded recorded-video retry completed with two additional automatic exports on December 12. All three fresh files passed decode, dimensions, A/V timestamp tolerances, captions and range playback; original 43 predictions unchanged. See 22_EXPORT_RECOVERY.md and verification JSON.

## 2026-12-12 — 0.2.7 simplified dashboard

Reduced primary navigation to Home, My clips, Activity and Settings. One source form replaces duplicate intake on Home; Customize holds optional controls. Added a playable/searchable final-clip gallery with Ready/To review/Missing files filters, simplified activity cards and focused caption/export preferences. Advanced tools and detailed review remain accessible. Native packaging, signature, startup and installed UI navigation/playback/search/missing-file/file-picker checks passed. Existing quality data and automatic export settings preserved. No new capture/model run. Details: 23_SIMPLE_DASHBOARD.md.


## 2026-12-14 · ClipForge 0.2.8

Backed up the previous bundle, SQLite database and changed service files before installing the app and matching service. Verified service readiness, automatic export preference and local gallery. No model changes. See [desktop design and verification](24_STUDIO_DESIGN.md).


## 2026-12-15 · ClipForge 0.2.9

Installed the backed-up live capture update. The owner’s existing stream resumed with automatic export enabled. See [live retry](25_LIVE_RETRY.md).


## 2026-12-16 · Pipeline 2.3.1

Installed updated Python modules for the next normal launch without stopping either active stream. See [held moments](26_HELD_MOMENTS.md).
