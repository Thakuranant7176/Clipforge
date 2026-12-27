# Detection and feedback upgrade — 2026-12-03

## Status and operating instructions
Implemented, built, installed and launched the two-phase upgrade. The installed sidecar reports ready with Qwen and Whisper available. Forty-four automated tests pass. The real five-minute recording comparison and a corrected, captioned export completed. This is not a claim that all live-platform or human-quality acceptance criteria have been established.

Open ClipForge normally. In Dashboard → Quality Control choose a preset and Save. Caption styles/position now live here, replacing the conflicting per-source controls. Use the exact creator-name override as the settings scope for an override; otherwise use global. Analysis settings apply at window boundaries; capture window/overlap and layout apply to new sources. Save, Reset to Defaults, Restore Preset, and restart persistence are implemented.

In Clip Library → AI highlight review, reveal the retained source in Finder, enter corrected absolute source seconds, select a rating/reasons/caption correction, and Save approval or Save rejection. Subtract the displayed source origin to locate those seconds in the retained file. Export approved clip renders the saved correction. To mark a missed highlight, enter its range within that retained source window and a note, then Add range as missed highlight. Duplicate clip is a structured rejection reason. Earlier predictions and feedback revisions remain unchanged. A corrected export receives a distinct filename. Feedback analytics and dataset export are in this same section. Choose a dataset folder or use the displayed default.

Balanced and mandatory manual review are the defaults. Nothing publishes to a platform. Old manually imported/Rust-detected candidates retain their existing library workflow; new smart candidates use the new review workflow. Old finished MP4s are untouched and are not retrospectively given fabricated model records.

## 1. Root causes
The original smart selector used a single semantic call with a complete boolean, a 10–90-second filter and minimal fixed padding. It did not explicitly identify climax/payoff/reaction endpoints, separate missing-footage gaps from continuous media, or preserve smart predictions and review assets. Transcript and cues were repeatedly processed across carry windows. Immediate export and source deletion made later corrections difficult. The existing atomic carry/checkpoint fix was retained.

The audit also corrected an assumption in the request: this path has real Whisper words, RMS peaks and sampled visual pixel changes. It does NOT currently collect chat, facial emotions or semantic gameplay events. Chat weight is excluded; absent data is never synthesized. Gameplay/entertainment scores are model estimates from available evidence, not video-understanding guarantees.

## 2. Architecture and data flow
YouTube/Twitch live or recorded intake → independent capture/download → reusable timed-word and cue cache → overlapping logical window → Highlight Detector → Clip Director → optional second boundary pass → hard timestamp/gap/completeness checks → normalized score and duplicate consolidation → Editing Director → SQLite prediction plus retained source → human review → FFmpeg trim and caption export.

All three roles use the existing mlx-community/Qwen3.5-9B-4bit through MLX-VLM, sharing one loaded Qwen instance and executor. Whisper and Qwen work now share that executor to avoid concurrent model execution. Analysis across sources is serialized. Recording/recovery runs independently. Logical windows default to 300 seconds with 60 seconds of overlap: capture advances by 240 seconds, so the first warm-up window is 240 seconds; subsequent ordinary windows include the retained 60 seconds. Unfinished events can retain longer context up to the bounded carry limit. Absolute origins and gap ranges are stored.

## 3. Files
New: ai-sidecar/quality.py, quality_store.py, quality_api.py, directors.py, recovery.py, feedback.py; tests/test_quality.py, test_directors.py, test_feedback.py, test_recovery.py, test_api.py; desktop/src/QualityControl.tsx, QualityReview.tsx; CHECKLIST/13_UPGRADE_PLAN.md and this report.
Modified: ai-sidecar/smart_capture.py, live_capture.py, server.py; desktop/src/App.tsx, App.css, LiveCapture.tsx; AGENTS.md and the relevant CHECKLIST memory files. No model weights or paid/cloud dependencies changed.

## 4. Detection, boundaries and settings
Structured Pydantic schemas reject malformed, non-finite and out-of-range model outputs. Available score weights are normalized on a 0–100 scale. Dead-air and excessive-duration penalties, shortlist limits, context thresholds, hourly limits and duplicate handling are configurable. The director identifies climax, payoff and optional reaction endpoints. Hard checks never knowingly export before an identified payoff or across a recorded gap. Preferred duration does not truncate an essential event; exceptions require review. Complete final events with insufficient context are flagged for human review. No separate reaction is invented when the model identifies none.

Duplicates use temporal overlap, transcript similarity and event identity. Complete/context-qualified predictions take priority, then quality score. Awaiting-context predictions cannot suppress later complete versions. Cached retries can still attach source assets and render; they do not lose their prediction to self-deduplication. Already-exported files are not silently deleted when a later candidate is preferred.

Recommended defaults: Balanced; score 75; context 70; 12 clips/hour; window 300/overlap 60; pre-context 15/post-context 30; preferred 10–90 seconds; extension, climax protection, reaction preservation, incomplete rejection, second pass and manual review enabled; one analysis job; six pending windows. Maximum Quality uses score/context 85 and six clips/hour. High Volume uses score 60, higher sensitivity, 24/hour and skips the second pass. On this machine start with one source for quality processing: three simultaneous captures are permitted but aggregate AI work may exceed real time.

Editing implements six actual caption presets and position, saved facecam/gameplay composition versus full frame, automatic caption-style decisions and manual review gating. Zooms, transition intensity, silence cuts and semantic automatic cropping are deliberately not exposed because they are not implemented. Detailed analysis changes transcript granularity; all displayed quality controls have a processing effect or a validated safety limit.

## 5. Connection recovery
Each live source has one recovery supervisor and its own stop event. Default: wait 30 seconds after loss, up to five retry attempts, 30 seconds after each failed attempt, a total 300-second recovery budget, and bounded resolver/network timeouts. A stable 30 seconds of received media resets the retry budget. Resolving a URL alone does not count as restored capture. Retry waits do not block analysis. Ended streams and classified permanent access errors do not retry. Manual stop cancels pending retries; active resolver cancellation can take its bounded timeout.

Reconnections use unique recording-generation folders under the same pinned session/date/creator location. Completed segment paths are queued once. Missing elapsed time is recorded as an explicit gap and analysis flushes carry before the new generation. Gaps are conservative local timing estimates, not exact platform wall-clock timestamps. Missed footage is NOT automatically recovered through DVR. The dashboard shows status, attempt/countdown/elapsed time, last connection and a Reconnect action after failure. Notification preference controls the additional failure announcement. Structured recovery logs contain session IDs and states, not signed playback URLs.

A configurable bounded queue stops capture safely when analysis falls behind, preserving queued footage. Reconnect after processing drains it. Low-disk checks remain active. This favors preserving data over silently dropping queued windows. A live source can have the configured completed-window backlog plus the in-flight recording while it closes.

## 6. Storage and training schemas
Additive tables in the existing local SQLite workspace:
- quality_settings: scope and validated configuration JSON.
- quality_candidates: ID, session ID, immutable original JSON, current state, retained asset, export path, created time. A trigger prohibits changing original JSON.
- quality_feedback: append-only revision ID, candidate ID, human correction JSON and created time; update/delete triggers preserve revisions.
- quality_exports: content-derived version and manifest.

Original records contain source/streamer identifiers, absolute bounds, retained window origin, words/cues, missing chat as null, detector/boundary/editor outputs, scores, model/prompt/pipeline/schema versions, settings and preset. Detailed boundary passes are retained separately. Human corrections carry status, 1–5 optional rating, corrected bounds, editing correction, structured reasons and optional note.

Versioned JSONL tasks: highlight_detection (including human-rejected negatives), boundary_correction, editing when corrected, and preference only for comparable inputs from the same source group. Every row carries schema_version, sample_id, session_group, split, input and task-specific output/chosen/rejected fields. Latest feedback determines a reproducible export; raw revisions remain separate. Validation rejects missing fields/media, invalid timing/gaps, empty/misaligned transcripts and low-rated approvals. Duplicate interval/label examples are filtered. Optional names, filesystem paths, URLs and notes are excluded from ML inputs; transcripts themselves can still contain personal information and should be reviewed before external sharing.

Source identity is canonicalized so repeated imports of a recording share a deterministic SHA-256 80/10/10 split. Channel-only sources are conservatively grouped together. Small datasets can have empty splits. Export manifests are content-versioned. No fine-tuning or automatic upload occurs.

## 7. Tests and comparison
44 automated tests passed with PYTHONPATH=ai-sidecar and the managed Python environment. They cover schema/boundary logic, a cross-window event with the climax beyond the first window, delayed reactions, dedupe, cached retry preservation, settings API/presets and fresh-process persistence, immutable originals/revisions, valid/reproducible exports, source grouping, missing media/gaps, preferences, retries and queue preservation. The first test invocation lacked PYTHONPATH and failed imports; the corrected invocation passed. The real recording check exposed an over-strict missing-reaction rule; that was fixed before installation.

Acceptance mapping (numbers from the owner's request):
1–7: deterministic director/boundary tests, including cross-window continuation and invalid timestamps.
8–11: feedback/database/dataset tests; corrected export also exercised with real media.
12: bounded-queue simulation, measured MLX/process peaks and a real export; prolonged multi-stream capture stability is NOT established.
13–16: HTTP settings tests, preset validation, fresh-process restore and production UI build. New dashboard controls have not been manually clicked through in a GUI automation pass.
17–21: supervisor simulations with controllable clocks, multiple failures then restoration, five-attempt limit, 30-second delays, deadline and hanging-attempt cancellation.
22–28: prolonged simulated outage termination, independent state, preserved segment queue, manual stop, single active attempt, explicit gaps and ended/permanent no-retry cases. Real YouTube/Twitch internet-outage testing remains outstanding.

Same 300.067-second permitted recording and cached 594-word transcript:
- Old single selector: 13.392 seconds; two raw selections (one is shorter than the old renderer's 10-second minimum).
- New role pipeline: 129.157 seconds; two review candidates, 13.26 and 11.88 seconds. The latter is explicitly flagged for insufficient context.
- Process peak RSS: 4323.3 MiB during the comparison. MLX allocator peak: 7174.9 MiB baseline and 7259.2 MiB upgraded. These are different overlapping memory measures on unified memory; do not add them or treat them as whole-system usage.
- Model-loading time is recorded separately in the comparison JSON; this timing excludes fresh ASR, acquisition and rendering. It is one sample, not a throughput guarantee.
- Corrected captioned export: 15.2667 seconds, expected 15.2600; H.264 1920×1080 and AAC; both streams begin at 0.000 seconds. Caption visibility was inspected in an extracted frame. This checks timestamps, not human lip-sync perception or every input's synchronization.

No human ground truth exists yet: acceptance rate, semantic incomplete rate, timestamp accuracy against human labels and real duplicate recall/precision are unknown. No claim of improved highlight quality, guaranteed virality or reduced memory is made. Automated test approvals were isolated from the user's workspace and do not populate human analytics.

## 8. Deployment and remaining limits
Production TypeScript/Vite and Tauri builds succeeded. Nine sidecar modules were installed, app signing verified, and the installed app launched. /health reports ready, /quality/settings returns Balanced/manual-review/recovery defaults, and /feedback/analytics/summary reports zero human reviews with unknown rates. No extra model was downloaded. The new UI has compile/API verification, not a completed visual-interaction acceptance pass.

Remaining: current live-platform outage/reconnect verification; long multi-stream capture and thermal/memory soak; subjective clip quality and lip-sync review; Twitch source validation; silent visual-event understanding and chat integration. Source-window review files are deliberately retained for corrections and can grow on disk; they require user storage management. A missed highlight can currently be marked only inside an available retained review window, not reconstructed from discarded footage. Caption correction supports presets; it is not a full subtitle-text editor. Rendering uses the layout composed at intake, so later crop corrections require reprocessing the original source. Connection classifier decisions can be affected by changing platform error messages. No DVR backfill is claimed.

## 9. V3 prerequisites
Collect human approvals, rejections, boundary corrections and missed highlights across multiple independent streams/creators. Review negative labels, transcript quality and personal information. Freeze source-grouped evaluation data before experimentation. Build task-specific adapters from the versioned JSONL to the chosen MLX/Hugging Face trainer. Establish human acceptance, completeness, timestamp-error and duplicate baselines by preset. Only then choose LoRA/QLoRA/SFT or preference training, with an explicit training plan, model licence check and separate hardware/memory budget. No training has been started.
