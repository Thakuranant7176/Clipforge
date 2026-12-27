# AGENTS.md - read this first (every AI developer, every session)

See [ClipForge 0.10.0 verification and remaining checks](CHECKLIST/37_FULL_VIDEO.md) for the current Mac build, media recovery, editing controls and continuous Highlights.

> Previous private build • 2026-12-19 • ClipForge 0.9.0 for Apple Silicon. See [ratings, model management, categories and social metrics](CHECKLIST/36_STUDIO.md), [content-aware framing](CHECKLIST/35_CONTENT_FRAMING.md), [Content Groups](CHECKLIST/33_CONTENT_GROUPS.md), [setup and model selection](CHECKLIST/31_SETUP_AND_MODELS.md), [local AI report](CHECKLIST/29_LOCAL_AI_05.md) and [checklist](LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

> Previous private build (2026-12-16) · ClipForge 0.3.0, Apple Silicon. See CHECKLIST/27_PORTABLE_MAC.md for model selection, packaging, clip recovery and release limits. Earlier snapshots below are historical.


ClipForge is a local-first AI live-stream clipping studio (Tauri 2 + React + Rust, local Qwen3.5-9B, FFmpeg, DaVinci Resolve Free 21.1 export). The documentation in `CHECKLIST/` is the project's memory. Treat it as a living contract.

## Mandatory reading order
1. `AGENTS.md` (this file)
2. `CHECKLIST/README.md`
3. `CHECKLIST/00_PROJECT_OVERVIEW.md`
4. `CHECKLIST/01_MASTER_CHECKLIST.md`
5. `CHECKLIST/02_CHANGELOG.md`
6. `CHECKLIST/03_ARCHITECTURE_AND_DATA_FLOW.md`
7. `CHECKLIST/04_TECHNICAL_DECISIONS.md`
8. `CHECKLIST/05_KNOWN_ISSUES_AND_BUGS.md`
9. `CHECKLIST/06_NEXT_STEPS.md`

Then **inspect the real code** and confirm the docs match it. Never trust a "done" claim in the docs without checking the implementation and the matching entry in `CHECKLIST/08_TEST_RESULTS.md`.

## Non-negotiable rules (from the owner's product spec)
- **Validation:** Do not run automated test suites or inference benchmarks unless the owner asks. Packaging builds are allowed when the owner requests a runnable app, as in the 2026-11-29 click-to-open setup. Do not fabricate test results; record exactly what was built and manually observed.
- Never publish anything automatically. Rendering requires explicit user selection.
- Local-first: no cloud AI, no private video/speech/frame/chat data leaves the machine. No mandatory paid service.
- Never store tokens/credentials in project, session or streamer folders. Secrets live in the OS keychain.
- Never bypass DRM, access controls or subscription restrictions. Respect platform terms, quotas and rate limits.
- Detection weights/thresholds are never hard-coded; a candidate stores a snapshot of the settings that scored it.
- Do not hard-code user paths. Storage, model and temp directories are configurable.
- Never mark a checklist item `[x]` unless it was verified. Never fabricate test results.
- Do not silently change product requirements. Propose changes in `04_TECHNICAL_DECISIONS.md` (status "Needs owner approval").

## Where things are right now (updated 2026-11-29 - Session 8)
- **Code implemented but unverified:**
  1. Native macOS file selection via Tauri `@tauri-apps/plugin-dialog` returning true filesystem paths.
  2. Native video inspection via FFprobe in Rust (`models.rs`, `metadata.rs`).
  3. Streamer folder creation on disk (`Candidates`, `Exports`, `DaVinci`, `Metadata`) with collision-safe naming (`storage.rs`).
  4. Real-time video frame extraction to base64 Data URLs and display in Region Studio (`frame.rs`).
  5. Interactive Region Studio: pointer event drag + corner resize handle (not just sliders); live % coordinate badge; region saved to SQLite-backed streamer profile.
  6. Genuine reaction detection engine (`detector.rs`):
     - Streaming BufReader 8KB PCM audio windows (8kHz 16-bit mono).
     - ZCR speech-band filtering (ZCR < 0.015 rejects sub-bass music rumble from voice signal).
     - Genuine facecam motion scoring via sidecar `/analyze_facecam_motion` (OpenCV `cv2.absdiff` within normalized facecam ROI).
     - Genuine gameplay scene-cut scoring via FFmpeg `select='gt(scene,0.25)'` on gameplay crop segment.
     - D-007 corroboration rule: High/Critical priority requires ≥2 signals ≥60; single-signal spikes capped at Normal.
     - Evidence availability field (share of configured detector weight that was available; not temporal media coverage).
  7. Qwen 3.5 MLX reaction title evaluation via `/evaluate_reaction` endpoint.
  8. 1080x1920 vertical video compositor using aspect-correct cover crops, macOS VideoToolbox hardware acceleration, and Gaming Bold animated ASS karaoke subtitle burn-in (`render.rs`, `subtitles.rs`).
  9. Real ASR via mlx-whisper 0.4.3 at `/transcribe` endpoint — word-level timestamps for Gaming Bold captions.
  10. DaVinci Resolve Free 21.1 export package generation: `timeline.fcpxml`, separated webcam MOV, gameplay MOV, 48kHz audio WAV, SRT/ASS subtitles, and import README (`fcpxml.rs`, `render.rs`).
  11. SQLite persistence (`db.rs`) at `~/Movies/ClipForge/clipforge.db` via `/usr/bin/sqlite3` CLI. Schema: `streamers`, `sources`, `candidates`, `transcriptions`, `app_settings`. Full workspace hydration on boot.
  12. IN/OUT clip trim controls in Clip Library (±1s per click, persisted to SQLite `update_candidate_bounds`).
  13. Missing file detection: proactive existence check on mount/tab switch; `isMissingFile` flag + `status:"media-missing"` warning card shown to user.
  14. Confidence badges (High/Medium/Low) derived from `evidenceCoverage` and evidence chips showing contributing signals.
  15. Clip Library review queue with approve/reject, render trigger, and 1-click "Reveal in Finder" (`lib.rs`, `App.tsx`).
  16. Session 5 integrity fixes: missing facecam/gameplay/ASR data no longer becomes fake scoring/captions; FFprobe supplies renderer dimensions; render substeps fail loudly; sidecar discovery no longer assumes one user checkout path; settings/delete persistence was wired.
  17. Session 6 source/output workflow: direct local-video intake without a pasted link; a best-moments versus stricter streamer-reactions sensitivity mode; source-specific folders under `~/Movies/ClipForge/Clip/`; vertical 9:16 and horizontal 16:9 render options with matching editable media/FCPXML layouts.
  18. Session 7 link workflow: YouTube video and `@handle/live` links plus Twitch VOD, clip, and channel links can be recorded as source references; the user imports a downloaded local video before analysis. This Session 7 behavior was superseded by the owner on 2026-11-30. Live capture is now implemented in live_capture.py and LiveCapture.tsx, with real platform verification pending due to stream end/access challenge.
- **Current machine setup (2026-11-29):** After the Mac reset, a managed runtime, Python environment, sidecar dependencies, FFmpeg, and FFprobe were installed under `~/Library/Application Support/ClipForge/`. The production Tauri app was built and installed at `~/Applications/ClipForge.app`. The app launched by bundle ID and the dashboard visibly rendered; FFmpeg and FFprobe showed as available. Qwen and Whisper weights finished downloading. Local generation, word transcription, native file import, manual range selection and a 16.5-second vertical H.264/AAC export were observed on 2026-11-29.
- **Validation status:** No automated test suite or benchmark was run. The production packaging build and first dashboard launch were observed. An original sample was imported, scanned (zero highlights at the default threshold), and manually selected for a captioned vertical export. Real streamer highlight quality and Resolve import remain unverified; record them in `CHECKLIST/08_TEST_RESULTS.md` only after they are actually exercised.

## macOS setup
Use `CHECKLIST/10_DEPLOYMENT_AND_SETUP.md` for click-to-open setup, machine-specific installation details, and optional developer troubleshooting.

## Current upgrade authority — 2026-12-03
The owner explicitly requested unit, integration, regression tests and a recording comparison in the Detection Pipeline Upgrade request. That request supersedes the older no-tests default for this upgrade. Current implementation and exact verification: CHECKLIST/14_DETECTION_UPGRADE_REPORT.md; plan/audit: 13_UPGRADE_PLAN.md. The older Session 8 snapshot above is historical, not the current status. Preserve immutable predictions, append-only feedback and existing media.

## Current export authority — 2026-12-11
The owner explicitly selected automatic final captioned clips. Starting a source in Automatic mode authorizes local rendering of complete qualifying clips; there is no automatic publishing. Explicit Create final clip selection also authorizes local export without requiring a quality rating or training permission. Human feedback must not be fabricated. Review mode remains available.
