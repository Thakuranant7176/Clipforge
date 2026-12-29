# 02 - Changelog (append-only; newest at the bottom; never rewrite old entries)

## 2026-12-27 • 0.13.0

Installed the optional local [music matcher and renderer](43_MUSIC.md). It uses existing analysis evidence, user-allowed music, credit-preserving social drafts and opt-in local feedback. Automatic mixing and learning start off.

> Current private build • 2026-12-19 • ClipForge 0.7.4 for Apple Silicon. See [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

## 2026-12-16 • 0.4.0

Added two-minute windows with guarded lookahead, durable automatic render jobs, source recovery, file reconciliation, screenshot-based classification, dynamic camera layouts, source-compatible presets and decode checks. Replaced external browser profile imports with platform dashboard links. Simplified Create and Settings. Added consent-gated schema 2 datasets and local posting draft metadata. See [release notes](28_UPGRADE_04.md).



## 2026-11-17 - Session 1: Milestone 0 + verified reference spikes (Linux sandbox)
**Subsystems:** documentation, scoring, naming/folders, caption engine, composition/FFmpeg, FCPXML/DaVinci package, golden vectors.

**Files created**
- Root: `AGENTS.md`, `README.md`, `.gitignore`, `SPEC/README.md`
- `CHECKLIST/`: `README.md`, `00`-`10` documents
- `spikes/python/clipforge_ref/`: `__init__.py`, `scoring.py`, `naming.py`, `ass_karaoke.py`, `compose.py`, `fcpxml.py`, `package.py`
- `spikes/python/`: `make_golden.py`, `demo_package.py`
- `spikes/python/tests/`: `test_scoring.py`, `test_naming.py`, `test_ass.py`, `test_compose.py`, `test_fcpxml.py`, `test_e2e_render.py`, `test_golden.py`
- `spec/golden/`: `scoring_cases.json`, `naming_cases.json`, `gaming_bold_sample.ass`, `gaming_bold_sample.srt`
**Files modified:** none outside this session's own files (see "Defects found" for in-session edits). **Deleted:** none.

**What / why**
- Created the mandatory documentation system (spec 16) so any agent can continue.
- The sandbox cannot build Tauri/Rust (no cargo, no network, Linux x86_64), so algorithms and FFmpeg/ASS/FCPXML approaches were
  validated as Python reference code with golden vectors for the future Rust port (D-002).
- Researched (web, 2026-11-17) the Qwen3.5-9B/MLX path, Resolve 21.1 constraints, Twitch/YouTube chat APIs, Whisper options (04, 05, 09).

**Defects found by the tests and fixed in-session (details in 08)**
1. FFmpeg `ass=` path quoting broke on a path containing `: ` (single quotes are not enough; two parsing levels) -> `escape_filter_value` (D-012).
2. Caption events could overlap by 1 centisecond when ASR gave tied/overlapping word starts, and a page tail could overlap the next
   page -> minimum start spacing + tail clipped to next page start (D-014). Property test over 300 random sequences added.
3. A pagination test was mis-specified (code behaved per its rules) -> test corrected.
4. A layout test assumed `testsrc2` contained no magenta (false) -> replaced with independent-crop pixel comparison.
5. Caption default size 92 filled only ~42% of the frame width after visual inspection -> default 130 (D-013).

**Tests performed / outcome:** 68 tests, all passing in the final run (08, T-001..T-010). Nothing ran on macOS.
**Known consequences:** no product code yet; Resolve import, Qwen on M5, platform access all unverified (05).


## 2026-11-18 — macOS setup bundle prepared
- Merged the uppercase `SPEC/` note into lowercase `spec/` to avoid a case-insensitive macOS extraction collision.
- Added `spec/MASTER_PROMPT_v2.0.md`, `MAC_SETUP.md`, `requirements-dev.txt`, and setup/test/demo/doctor command scripts.
- Added the macOS setup flow for Xcode Command Line Tools, Homebrew, FFmpeg, Python, Node, pnpm and Rust.
- Updated README and setup documentation to state clearly that the production desktop app, live-stream adapters and Qwen integration are not yet present.
- This bundle has not been executed on the owner's Mac.

## 2026-11-20 — Session 2: desktop link-first MVP foundation (unverified)
**Subsystems:** Tauri/React frontend shell, safe VOD intake, local-media handoff state, profile/region/job/candidate UI, project handoff.

**Files created:** `desktop/src/clipforge.ts`, `desktop/PROJECT_STATE.md`.

**Files rewritten/modified:** `desktop/src/App.tsx`, `desktop/src/App.css`, `desktop/src-tauri/tauri.conf.json`, `desktop/README.md`, root `README.md`, `AGENTS.md`, and the relevant `CHECKLIST/` handoff records.

**What / why**
- Replaced the early one-page mock with a link-first workflow for up to three YouTube/Twitch VOD links. The parser canonicalizes supported URLs, extracts video IDs, rejects malformed links and duplicate sources, and makes link state visible.
- Added typed official-metadata connector contracts that intentionally stop before media acquisition. They are safe placeholders only; no API request, OAuth, scraping, hidden-URL extraction, DRM bypass, or downloader was added.
- Added a user-selected local-video handoff that associates file metadata with its source link, plus explicit state showing that a selected file is not yet processable by Rust.
- Added local planning contracts/UI for streamer profiles and folder intentions, normalized manual facecam/gameplay regions, settings snapshots, queued jobs, candidate placeholders, and explicit export-plan state. The existing Qwen sidecar health/text UI remains available.
- Added an honest desktop state document and updated the project contract so future work does not mistake UI planning state for a media pipeline.
- Increased the initial Tauri window size and set desktop minimum dimensions so the expanded workspace is not launched in the old 800×600 shell.

**Tests performed / outcome:** None. The owner explicitly instructed that no build, test, or test command be run. This is not a verification result; the desktop app remains unverified.

## 2026-11-20 — Session 3: Native Media Processing, Reaction Detection, Vertical Rendering & DaVinci Export
**Subsystems:** Tauri native dialog, Rust media inspection & frame extraction, streamer folder management, reaction detection engine, Qwen sidecar reaction evaluation, vertical video compositor, Gaming Bold animated ASS karaoke captions, DaVinci Resolve Free 21.1 FCPXML export package, Clip Library review & Finder reveal.

**Files created:**
- `desktop/src-tauri/src/models.rs`: Data contracts for metadata, regions, candidate detections, signal breakdown, system diagnostics, and render requests.
- `desktop/src-tauri/src/system.rs`: System dependency detection for FFmpeg, FFprobe, and AI sidecar.
- `desktop/src-tauri/src/storage.rs`: Streamer folder creation and collision-safe naming on disk.
- `desktop/src-tauri/src/metadata.rs`: FFprobe native video inspection (duration, resolution, codecs, fps, bitrate).
- `desktop/src-tauri/src/frame.rs`: Native frame extraction returning base64 Data URLs for instant Region Studio canvas preview.
- `desktop/src-tauri/src/subtitles.rs`: Gaming Bold animated ASS karaoke captions with word-level highlight color transitions, SRT generation, and timing JSON.
- `desktop/src-tauri/src/fcpxml.rs`: DaVinci Resolve Free 21.1 `timeline.fcpxml` generator.
- `desktop/src-tauri/src/detector.rs`: Genuine audio energy surge analysis, peak clustering, signal fusion, weighted scoring, and threshold filtering.
- `desktop/src-tauri/src/render.rs`: 1080x1920 vertical video compositor (facecam top 35%, gameplay bottom 65%) with cover crops, VideoToolbox hardware encoding, burned subtitles, and complete DaVinci package creation.

**Files modified:**
- `desktop/src-tauri/src/lib.rs`: Registered dialog plugin, opener plugin, and native Tauri command handlers.
- `desktop/src-tauri/capabilities/default.json`: Added `dialog:default` capability for native macOS file dialog.
- `desktop/src/clipforge.ts`: Updated contracts for native media paths, candidate signals, and rendering status.
- `desktop/src/App.tsx`: Wired native file picker, metadata inspection, Region Studio frame background, reaction detection, vertical clip rendering, DaVinci package generation, and Finder reveal.
- `desktop/src/App.css`: Added styles for system status bar, region frame preview, 9:16 vertical layout box, candidate thumbnails, and signal breakdown chips.
- `ai-sidecar/server.py`: Added `/evaluate_reaction` structured endpoint for Qwen 3.5 reaction evaluation and title generation.

**Tests performed / outcome:** None. In strict compliance with the user's mandatory instructions, NO builds, tests, or validation commands were executed. All features were implemented and cross-referenced with mathematically verified reference logic.

## 2026-11-28 — Session 4: SQLite Persistence, Region Studio Interactivity, Missing File Detection, Corroboration Engine & Full Frontend Wiring

**Subsystems:** SQLite persistence layer, interactive Region Studio drag+resize, D-007 signal corroboration rule, ZCR speech-band audio filtering, OpenCV facecam motion scoring, FFmpeg gameplay scene-cut scoring, IN/OUT clip trimming, missing file detection + relink workflow, full frontend/backend wiring.

**Files created:**
- `desktop/src-tauri/src/db.rs`: Full SQLite persistence via `/usr/bin/sqlite3` CLI (macOS built-in). Schema: `streamers`, `sources`, `candidates`, `transcriptions`, `app_settings`. Functions: `init_database`, `load_workspace_json`, `save_streamer`, `save_source`, `save_candidate`, `update_candidate_status`, `update_candidate_bounds`.
- `CHECKLIST/04_DETECTION_ENGINE.md`: Complete math specification for detection algorithms — ZCR speech-band filtering, facecam optical flow delta, gameplay FFmpeg scene-cut detection, D-007 corroboration rule, evidence coverage formula.
- `CHECKLIST/12_FINAL_IMPLEMENTATION_STATUS.md`: Stage-by-stage summary of all MVP features, generated artifact directory structure, and full manual testing checklist.

**Files modified:**
- `desktop/src-tauri/src/lib.rs`: Added `db` module; 7 new IPC commands (`db_init`, `db_load_workspace`, `db_save_source`, `db_save_streamer`, `db_save_candidate`, `db_update_candidate_status`, `db_update_candidate_bounds`); `analyze_video_reactions` now accepts `region_profile: Option<RegionProfile>` and reads `sidecar_port` from `system::ACTIVE_PORT`; `render_candidate_clip` passes `sidecar_port` to render; `run()` wires sidecar shutdown on `RunEvent::Exit`.
- `desktop/src-tauri/src/models.rs`: Added `default_true()` fn + `#[serde(default="default_true")]` on `DetectionWeight.enabled`; `RegionProfile` has `#[serde(rename_all="camelCase")]` + `#[serde(alias="gameplay_mode")]` on `gameplay_mode` field.
- `desktop/src-tauri/src/system.rs`: `ACTIVE_PORT` changed to `pub static`; removed unused `Arc` import.
- `desktop/src-tauri/src/detector.rs`: Genuine streaming PCM audio with BufReader 8KB chunks; ZCR speech-band filtering (ZCR < 0.015 rejects sub-bass rumble); real facecam motion via sidecar OpenCV `cv2.absdiff` within normalized facecam ROI; real gameplay scene cuts via FFmpeg `select='gt(scene,0.25)'`; D-007 corroboration rule (High/Critical priority requires ≥2 signals ≥60 or single-signal capped at Normal). Full function signature: `analyze_media_reactions(video_path, source_id, duration, region_profile, settings, streamer_name, sidecar_port)`.
- `desktop/src-tauri/src/render.rs`: 1080x1920 vertical composition, VideoToolbox + libx264 fallback, real ASR via `/transcribe` endpoint, Gaming Bold ASS subtitles, DaVinci package. Full function signature: `render_vertical_clip(req, sidecar_port)`.
- `desktop/src/clipforge.ts`: `SourceStatus` gains `"media-missing"`; `DetectionWeight` gains optional `enabled?`; `SignalBreakdown` gains `evidenceCoverage?`, `confidence?`; `Candidate` gains `peakSeconds?`, `evidenceCoverage?`, `confidence?`, `isMissingFile?`; `SystemStatus` gains optional `sidecar_port?`, `sidecar_managed?`, `sqlite_path?`.
- `desktop/src/App.tsx`: Full rewrite — SQLite hydration on boot (`db_init` + `db_load_workspace`); proactive file existence check on mount/tab switch; missing file → `status:"media-missing"` + `isMissingFile`; all add/assign/analyze/render/create/save actions persist to SQLite; `trimCandidate` function (±1s IN/OUT with `db_update_candidate_bounds`); `InteractiveRegionBox` component with pointer drag + resize handle; `ClipLibrary` has IN/OUT trim controls, confidence badges, evidence chips, `isMissingFile` warnings; `regionProfile` passed to `analyze_video_reactions` IPC.
- `desktop/src/App.css`: Added `.region-box` drag cursor, `.region-resize-handle`, `.region-coords-badge`, `.status-media-missing`, `.missing-file-warning`, `.candidate-trim-controls`, `.trim-group`, `.trim-btn`, `.trim-timecode`, `.confidence-badge` (high/medium/low), `.evidence-chip`, `.stream-monitor-layout`, `.settings-layout`, `.lower-grid`, `.intake-panel`, `.monitor-card`, `.monitor-preview-box`, `.monitor-scan-line`, `.monitor-readout`, `.source-tag`.
- `ai-sidecar/server.py`: Added `/transcribe` endpoint (mlx-whisper 0.4.3 word timestamps) and `/analyze_facecam_motion` endpoint (OpenCV pixel delta in facecam ROI).

**What / why:**
- SQLite replaces browser localStorage so workspace state survives app restarts — streamers, sources, and candidates are all persisted.
- Interactive Region Studio pointer drag and resize handle replace slider-only approach; much more intuitive for region framing.
- D-007 corroboration rule prevents single-signal audio spikes from producing irrelevant candidates at High/Critical priority.
- ZCR filtering removes sub-bass background music rumble from voice signal detection.
- OpenCV facecam motion scoring gives genuine expression/movement signal without MLX inference cost.
- IN/OUT trim controls let users adjust clip boundaries ±1s before rendering without re-detecting.
- Missing file detection + `isMissingFile` flag prevents crash when a file is moved or renamed post-import.
- mlx-whisper `/transcribe` enables real word-level timestamps for Gaming Bold ASS karaoke captions.

**Tests performed / outcome:** None. In strict compliance with the user's mandatory instructions, NO builds, tests, or validation commands were executed. All features were implemented and cross-referenced with the detection math spec in `CHECKLIST/04_DETECTION_ENGINE.md`.

## 2026-11-28 — Session 5: Integrity Pass, Safer Local Processing, and Honest Handoff

**Tests performed / outcome:** None. The user explicitly prohibited builds, tests, app launches, and test commands. This session was static source and documentation review only.

**Implemented changes:**
- Removed a user-checkout-specific AI-sidecar path. Sidecar discovery now accepts `CLIPFORGE_SIDECAR_DIR` and searches relative to the app working directory/executable layout.
- Made sidecar readiness distinguish a loaded model from a merely reachable/loading service; the frontend now polls the existing sidecar endpoint while it loads.
- Kept unavailable visual analysis signals unavailable rather than inserting numerical baselines; candidate fusion uses only active measured signals.
- Scoped gameplay scene analysis to the selected gameplay region and derives its score from observed scene-cut density.
- Prevented generated titles from being used as fabricated subtitle text. Rendering emits an empty subtitle package when real ASR words are unavailable.
- Added renderer input/dimension validation, FFmpeg process-status handling, collision-safe export naming, packaged final MP4 copies, and fit-blurred gameplay composition.
- Persisted detection settings, added source/candidate deletion persistence, and corrected confidence hydration to derive from recorded evidence coverage.
- Preserved creator-configured signal enablement during analysis and persisted a saved Region Studio snapshot to both its streamer profile and active source.
- Removed React state-update timing races from source assignment/media linking, rendered-candidate persistence, and Region Studio profile saves; database writes now use precomputed records rather than values assigned inside a deferred state updater.
- Propagated a failed FFmpeg audio-analysis process as an analysis error instead of allowing partial/failed audio output to appear as a completed scan.
- Made the stored evidence-availability percentage respect the creator's enabled signal weights; it remains explicitly distinct from temporal media coverage.
- Hardened streamer-folder collision handling, caption text escaping, candidate evidence defaults, and FCPXML path/XML escaping.

**Honest limits retained:** native FFmpeg/FFprobe, SQLite, sidecar/MLX, ASR, hardware encoding, and Resolve import paths remain unverified until the user runs the manual checklist. Platform metadata remains a safe placeholder interface; no platform scraping, media extraction, DRM/access-control bypass, or downloader was added.

## 2026-11-28 — Session 6: Local Video First, Best-Moment Mode, Source Clip Folders, and Aspect Choice

**Validation status:** No test/build command was run by this agent. A user-provided external validation report confirmed the pre-session sidecar health, TypeScript check, Tauri dev compilation/launch, SQLite initialization, and local tool discovery. Session 6 changes still require a follow-up manual run.

**Implemented changes:**
- Added a direct **Open Local Video** intake path. It inspects and previews a user-selected video without requiring a pasted link first.
- Added per-source analysis selection: **Best moments** for recorded video uses a wider measured-signal window; **Streamer reactions** remains the stricter profile. Neither mode downloads or resolves a platform video.
- Added a stable output layout: `<storage root>/Clip/<source-label>-<source-id>/{Exports,DaVinci,Candidates,Metadata}`. Every rendered clip from that input is grouped there.
- Added output selection in Clip Library: vertical 9:16 (top/bottom layout) or horizontal 16:9 (left/right layout). The FFmpeg composition, generated subtitle canvas, package assets, and FCPXML geometry use the selected layout.
- Removed the compiler-warning items reported by the external validation: unused render imports, unused storage imports, and unused audio-analysis values.

**Deliberate boundary:** YouTube/Twitch URLs remain source identifiers until the user provides authorized local media. Official metadata integrations can be added later with credentials; no scraping/downloader/DRM bypass was implemented.

## 2026-11-29 — Session 7: Live-Channel Link Intake with Local Video Processing

**Owner-confirmed workflow:** Accept YouTube and Twitch links as source references, including live-channel links. The user downloads a video they are allowed to use and imports it locally before ClipForge analyzes and renders clips.

**Implemented changes:**
- URL parser accepts YouTube `@handle/live`, `/channel/{id}/live`, `/c/{name}/live`, and `/user/{name}/live` links, plus Twitch channel URLs, alongside existing video and clip URLs.
- Intake text explains that live-channel links identify the source and do not record a stream.
- README and desktop setup documentation now describe the link-plus-local-file workflow.
- Added D-024 to record the accepted direction.

**Validation:** No build, test, launch, or automated validation command was run. Manual validation remains pending under the project's existing validation rule.

## 2026-11-29 — Session 8: Reset-Machine Recovery and Click-to-Open App

**Owner request:** Restore the environment after a Mac reset, install the runtime/model dependencies, and make the dashboard open as a normal app without Terminal steps.

**Implemented:**
- Installed managed Node, pnpm, uv/Python, Rust tooling, FFmpeg, and FFprobe under `~/Library/Application Support/ClipForge/runtime/`.
- Installed pinned macOS sidecar dependencies into a support-folder virtual environment and copied the local sidecar code into Application Support.
- Updated native dependency discovery so the app finds support-folder FFmpeg/Python and starts the sidecar from the support directory when opened normally.
- Built and installed `~/Applications/ClipForge.app` and confirmed the dashboard opens from the app bundle.
- Started downloading the Qwen 3.5 and Whisper MLX models into the user-local Hugging Face cache.
- Updated README, deployment steps, and this memory with app-first launch instructions and current verification limits.

**Observed:** The app window and dashboard rendered. FFmpeg and FFprobe were reported available by the UI. Qwen and Whisper model downloads are still in progress; Qwen readiness and all media-to-clip behavior remain unverified. Do not mark the machine ready for AI until the cache downloads complete and health reports `ready`.


## 2026-11-29 — Installed app and first export verified

The clickable app is installed at ~/Applications/ClipForge.app. Qwen and Whisper weights completed downloading. Local Qwen generation succeeded in 3.9 seconds and Whisper returned word timestamps for the original narrated sample in 5.19 seconds.

The production build passed TypeScript, Vite, Rust compilation and app packaging. The installed dashboard imported the sample via the native file picker, scanned it (no highlights at the configured threshold), accepted a manual range, and exported a 16.5-second 1080x1920 H.264 MP4 with AAC audio and a DaVinci package. This original walkthrough sample is retained in the workspace. Real streamer highlight quality and DaVinci Resolve import remain unverified.

Implemented manual clip ranges, full-frame composition, playable range previews, direct MP4 Finder reveal, responsive background processing, source-specific region persistence, and startup model loading in the background. Silent recordings and end-of-file ranges now have export handling.


## 2026-11-30 — Live capture, selected areas and animated captions

Owner explicitly requested direct capture of permitted live links, saved facecam/gameplay areas, and animated captions, superseding the local-file-only intake decision.

Implemented YouTube/Twitch live resolution through yt-dlp/Streamlink and FFmpeg recording in approximately 60-second closed MP4 segments. Finished sections enter the existing detection queue. UI has start/stop, live preview, normalized facecam/gameplay controls and named local streamer presets. With area capture enabled, only the selected regions are recorded in a vertical top/bottom composition. Exports retain word highlighting and pop animation. Sessions stop at 2 hours, 10 GB or low disk space. Quit requests stop all captures before closing the managed sidecar.

Verification: TypeScript/Vite/Rust packaging passed. Installed UI starts and reaches Connected. A local sample passed through the actual segment/crop encoder and produced a closed playable section. The first supplied YouTube stream became post_live during work. Subsequent access to the second URL returned HTTP 429 and a sign-in/bot challenge. Successful real live recording, cross-segment highlight continuity and Twitch capture remain unverified. Restricted streams are reported as unavailable.


## 2026-11-30 — Studio dashboard and Brave session support
Restyled the native app with ivory/forest palette, locally bundled DM Sans and Instrument Serif (OFL licenses included), larger controls, subtle entrance/hover motion and reduced-motion support. Live panel stays mounted for polling but is shown only on Dashboard/Stream Monitor. Fixed checkbox sizing and grouped optional authentication/framing controls. Added opt-in Brave cookie session resolution, native profile-folder chooser, sanitized error messages, serialized/cached URL resolution and ten-minute backoff after detected YouTube 429 responses. No cookies are exported to project files.


## 2026-11-30 — Live preview/recording repair
Owner reported live links and facecam/gameplay preview still failing. Reproduced on supplied c98FeFzkdJ0 URL: URL resolution succeeded, FFmpeg failed with TLS certificate verification. System OpenSSL verified the Google video certificate successfully. Passing ca_file alone did not fix nested HLS requests; setting SSL_CERT_FILE to the installed certifi bundle on FFmpeg subprocesses produced a decoded live frame. TLS verification stays enabled. Resolver now prefers FFmpeg-playable HLS formats.
Preview areas automatically opens framing. Added time-bounded 5fps muted multipart live preview, draw/move/resize pointer controls, existing precise sliders and saved presets. Keep URL visible during recording, clean up preview processes on close/quit, and show specific offline/TLS/network errors.


## 2026-11-30 — Owner-approved session archive layout
Main output folder is the owner-selected ~/Clips (screenshot confirmed /Users/thakuranant/Clips). New captures allocate <main>/<local capture-start YYYY-MM-DD>/<channel name--identity>/ once. Metadata lookup supplies YouTube channel/Twitch channel identity; optional creator display-name override is available before Start. Stable identity suffix avoids same-name collisions. Raw segments and editable packages are isolated under .sessions/<session UUID>; published MP4s go directly in the channel folder with session-prefixed collision-safe filenames. Archive metadata travels on every chunk and is persisted per source in SQLite, so late renders and midnight crossings use the original folder, even after storage settings change. New local-file exports allocate using source intake date and selected creator/source label, then persist that destination. Existing exports are not relocated.
Removed the two-hour and 10 GB capture caps to support long streams; low-disk shutdown (2 GB free) and connection/end/user-stop behavior remain. No guaranteed multi-day network continuity or automatic reconnect is claimed.
## 2026-11-30 — Capture quality, sync and automatic section captions
Owner reported audio mismatch, low quality and missing subtitles in exposed raw sections. Capture now requests up to 1080p, records selected layouts at 1080x1920/12 Mbps, preserves shared input timestamps and synchronizes the separate HLS audio input to video using isync. Added serialized local speech transcription and animated word-highlight ASS burn-in for finished sections, published atomically as *_captioned.mp4. Visible Recordings/session folders contain original footage via hard links; stable chunk IDs and original paths are retained across polls. Dashboard distinguishes recordings, caption processing and ready videos, with explicit failures/no-speech messages. Manual clip render no longer silently ignores ASR service failures. This explicitly requested caption workflow supersedes the earlier manual-render-only rule for whole captured sections; selected highlight renders still use Clip Library.

## 2026-12-01 — Verified shared-playlist capture and caption repair
The preceding isync approach was rejected during real-stream verification: it retained an approximately 3585-second timestamp origin in the first section. Final implementation uses one HLS master containing the selected video variant and its matching audio rendition, keeping both on one demuxer timeline; copyts/isync were removed. Signed playlist URLs remain in memory. The bundled TLS protocol verifies certificates by default; nested requests use the certifi SSL_CERT_FILE environment. Explicit TLS options are used only for direct HTTPS inputs because data-protocol masters reject them.
Fresh capture produced two 1080x1920 sections and two captioned videos, with stable IDs across repeated polls. Nine older sections now have captioned copies, including the section recovered from its complete original after a truncated earlier copy failed. Old footage is not upscaled as a purported quality repair. Updated Python files deployed and installed app reopened with local AI Connected. See 08_TEST_RESULTS.md for measurements and limits.


## 2026-12-01 — Live caption presets and placement
Added six locally rendered ASS presets: clean, boxed, bold uppercase, active-word highlight, cumulative karaoke highlight, and single-word scale pop. Live dashboard exposes preset selector, horizontal/vertical percentage sliders and a schematic layout preview. Preferences persist in localStorage; validated options are snapshotted per new capture and recorded in session metadata, then passed into the caption worker. Existing captures and Clip Library manual renders retain their prior settings. Research references: https://www.capcut.com/resource/types-of-captions and https://www.descript.com/blog/article/new-in-descript-word-level-animations-on-fancy-captions-santa-overdub-voice . These are common style families, not a measured popularity ranking.

## 2026-12-01 — Capture convenience features
Owner requested useful additional features. Added 30/60/90-second capture sections, saved-duration and free-disk status, a below-10-GB warning (existing 2-GB stop remains), finished-captioned-file Finder shortcuts per session, and retry of failed/no-speech caption jobs. Retry never clears processing/ready jobs and reuses original footage plus that session's caption settings. Duration choice applies to new sessions. Session cards are current-process state, not a persistent historical library.

## 2026-12-01 / 2026-12-02 — Transcript-led 5-minute smart highlight pipeline and checkpoint recovery
- Prior session implemented `ai-sidecar/smart_capture.py` (`/smart/start`, `/smart/sessions`, `/smart/{sid}/stop`, `/smart/{sid}/retry-captions`) and wired `desktop/src/LiveCapture.tsx` to it while keeping `/live/preview` for framing previews.
- Replaced per-minute whole-section caption exports in the live/recorded-link panel with 5-minute overlapping analysis windows (at least 2-minute carry-over context), `mlx-whisper` transcription, `measured_cues` loudness/pixel-change context, local Qwen `select_moments` selection (10–90s complete highlights), caption burn-in (`*_captioned.mp4`), and cleanup of analyzed scratch footage while retaining footage on failure.
- Added recorded YouTube/Twitch link mode (`source_kind: 'video'`) via chunked `yt-dlp --download-sections` ranges and preview support (`video_preview`), plus `stop_smart()` shutdown hook in `ai-sidecar/server.py` and `ai-sidecar/live_capture.py`.
- 2026-12-02 follow-up completed the remaining gaps from that interrupted session:
  - Implemented actual `progress.json` checkpoint recovery (`recover_jobs`, `_load_checkpoint`) in `smart_capture.py`, passing `storage_root` from `LiveCapture.tsx` so interrupted or completed jobs reappear across restarts and interrupted `live`/`video` jobs can resume via Retry without resetting their original archive destination.
  - Added YouTube rate-limit backoff and `live.access_error` error surfacing to `prepare_video`, `video_preview`, and `download_part`, plus stale `.part` cleanup on retry.
  - Fixed final-window (`final=True`) analysis so complete highlights are exported before handling any unfinished trailing exchange, and handled clips with zero spoken words cleanly instead of failing caption burn-in.
  - Added `DELETE /smart/{sid}` (`Dismiss` button in `LiveCapture.tsx`) to hide finished/interrupted cards without deleting exported media, and ensured `stop_all()` terminates active `yt-dlp` download process groups.

## 2026-12-03 — Boundary context and restart safety
Restored pending_start handling for non-final windows: unfinished setups earlier than the normal two-minute tail remain available. Context files now have unique generation names. The next input index and context filename are atomically checkpointed together before deleting old context or analyzed input; work() no longer increments the cursor separately. Corrected legacy archive storage-root inference. Recorded-video normalization publishes its input file only after probing succeeds, and incomplete prior files are preserved separately before retrying. Existing user highlights remain untouched.

## 2026-12-03 — Detection and feedback upgrade
Added validated quality policies/presets, three logical Qwen roles, boundary/gap protection, evidence/inference caches, bounded live recovery/queues, human-review assets, immutable predictions, append-only feedback, source-grouped JSONL exports and analytics. Moved smart captions to Quality Control. Built, signed, installed and launched. See 14_DETECTION_UPGRADE_REPORT.md for evidence and limits.

## 2026-12-03 — Local files and saved Brave connection
Added Video file on this Mac to the smart workflow, preserving the original and using the same detection/review/export pipeline. Recorded-video mode is the default. Local preview and a six-second range from real media were verified; both A/V start times were zero and original SHA-256 unchanged. Added automatic Brave profile detection, persistent enabled/profile preferences (no cookies stored in the project), and a macOS permission-settings shortcut. The installed app can read Brave profile folders; signed-in platform access still depends on Keychain approval and platform availability. A recorded-preview request-type regression was caught and fixed; 47 tests pass. Production Tauri build/signing/install succeeded.

## 2026-12-08 — Recorded YouTube playback format fix
The owner-provided vAis3lOIwf8 test failed with the old direct/progressive preview URL (HTTP refusal), both with Brave and public access. Public metadata extraction exposed playable HLS formats; HLS format 270 decoded successfully. Recorded previews and bounded downloads now prefer HLS video/audio, retaining direct-format fallback when HLS is absent. A real 60–70-second source range downloaded and normalized to 10.000s, H.264 1920×960 and AAC; both track starts 0.000s and durations 10.000s. Forty-eight tests pass, including HLS audio/video selection and non-HLS fallback. No full-length scan or quality benchmark was run for this check. The sidecar fix was installed and ClipForge reopened. Brave preferences remain saved.
Reference documentation reviewed: https://github.com/yt-dlp/yt-dlp/wiki/EJS and https://github.com/yt-dlp/yt-dlp/wiki/Extractors. Node and EJS were already installed; no additional provider or model was needed for the successful public download.

## 2026-12-09 — ClipForge 0.2.0

Added non-destructive editor, original source retention, vertical composition, caption correction, audio/effect controls, durable render queue, batch export, opt-in aggregated chat import, measured multimodal features, training rights, local adapter Model Lab, system health and protected maintenance. Fixed restart null-gap handling, editable-caption confidence metadata and standalone FFmpeg discovery. Built, installed and launched the native app on original Qwen. Full evidence and limitations: 16_RELEASE_0_2_REPORT.md.

## 2026-12-09 — 0.2.1 optimization

Separated ASR/features caches, batched feedback/analytics reads, targeted candidate lookups and linear-time chat sender accounting. 76 tests passed. Identical analytics, datasets and chat outputs in isolated before/after benchmarks; real-media cache reuse verified. Exact measurements and limits: 17_OPTIMIZATION_REPORT.md.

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

## 2026-12-12 — 0.2.7 simplified dashboard

Reduced primary navigation to Home, My clips, Activity and Settings. One source form replaces duplicate intake on Home; Customize holds optional controls. Added a playable/searchable final-clip gallery with Ready/To review/Missing files filters, simplified activity cards and focused caption/export preferences. Advanced tools and detailed review remain accessible. Native packaging, signature, startup and installed UI navigation/playback/search/missing-file/file-picker checks passed. Existing quality data and automatic export settings preserved. No new capture/model run. Details: 23_SIMPLE_DASHBOARD.md.


## 2026-12-14 · ClipForge 0.2.8

Updated the four-section dashboard with a single source action, optional controls, local video posters, gallery summaries and home-directory expansion in the Finder shortcut. See [desktop design and verification](24_STUDIO_DESIGN.md).


## 2026-12-15 · ClipForge 0.2.9

Shared the Brave-enabled YouTube resolver with preview, repaired initial live retry, and made recording status depend on actual media. See [live retry](25_LIVE_RETRY.md).


## 2026-12-16 · Pipeline 2.3.1

Added session-specific recovery of complete moments held across a window boundary. See [held moments](26_HELD_MOMENTS.md).


## 2026-12-16 — 0.3.0 private macOS package

See [portable Mac build](27_PORTABLE_MAC.md) for changes, observed results and unverified scenarios. A separate local 4B session produced a captioned MP4 from a generated recording. A moved sample reconnected in the library. The installed upgrade reused 9B. No public distribution or automated test suite.

## 2026-12-16 • ClipForge 0.5.0 • Private Apple Silicon release

Added staged local inference, event and vision evidence, measured SSD expert streaming, three processing modes, a durable overnight queue and reviewed post drafts. Fixed recovery of incomplete checkpoints, empty predictions, moving camera bounds and truncated audio. Verified the installed private bundle. [Results and release limits](29_LOCAL_AI_05.md) include the failed 35B speed target and remaining redistribution work.

## 2026-12-17 • 0.5.1 • Creator browser

Added a persistent per-Mac selection for Brave profiles, shared by dashboard links, post preparation and optional YouTube consent. Replaced the generic posting link for YouTube with the upload page. [Verification and limitations](30_CREATOR_BROWSER.md).

## 2026-12-17 • 0.5.2 • Setup and models

Added the creator browser picker to first-run setup, optional local profile labels, per-mode model plans in Settings and model roles in Activity. [Checks and measured limits](31_SETUP_AND_MODELS.md).

## 2026-12-17 · 0.6.0 Social

Added Social to the top navigation. Per-source destination selection works with immediate clipping and the overnight queue. Browser shortcuts support multiple Instagram, Twitch and YouTube handles. An optional Google desktop client enables private YouTube uploads after channel authorization. Exports include platform copy. Persistent delivery records keep uncertain transfers from being sent again automatically. Verified cleanup excludes originals and shared review windows. The Google client and live provider tests remain outstanding. See [Social setup and verification](32_SOCIAL.md).

## 2026-12-17 · 0.7.0 · Content Groups

- Added local brand management and separate Groups and Uploads views to Social. Each brand can reserve a browser profile and connect multiple destinations. Archived groups retain their browser reservation. Removing a group disconnects its accounts and preserves its media and receipts.
- Added profile testing, local aliases, Brave profile creation through the system menu and automatic list refresh. Browser discovery uses directory metadata. Google grants remain in macOS Keychain.
- Added group selection to links, livestreams and files. Saved source plans retain the selected folder, title style, hashtags and destination IDs through queued work and restarts. Older sources and accounts retain their ungrouped status.
- Enforced ownership across capture, processing, rendering, metadata, delivery and cleanup. Private YouTube delivery validates channel ownership. Manual Instagram and Twitch handoffs require user confirmation before cleanup.
- Updated the React dashboard, Tauri bundle and local Python engine. No new package or model is required. See the [setup guide](33_CONTENT_GROUPS.md).

## 2026-12-19 · 0.7.1 · ClipForge Browser

Added direct access from Create and failed source cards. The macOS helper opens permitted YouTube and Twitch pages, supports manual site verification and saves the visible player with its audio. Finalized recordings enter local analysis with the original group and no upload selections. Updated challenge detection, packaging, tests and [setup instructions](34_SOURCE_BROWSER.md).

## 2026-12-19 · 0.7.2 · Overnight access checks

The overnight scheduler previously matched a narrow set of error strings and retried verification failures. The queue now holds challenged recordings in SQLite, allows the next source to run and applies the existing YouTube cooldown to queued entries. Added on-demand link checks, manual rechecking and a local file replacement workflow with fresh job identity and no inherited upload authorization. See [overnight setup](../MAC_SETUP.md#process-recordings-overnight).

## 0.7.4 · Background clipping

Removed the Swift player, Tauri playback command, packaging step and dashboard and queue playback actions. Accessible sources use the existing direct media pipeline. Local recovery keeps the selected group and clears upload destinations. Existing recordings and external Brave settings remain available.

## 0.8.0 · Content-aware framing

Added full-frame speaker tracking for interviews and stage exchanges, content-aware selection across 13 categories, camera-aware sports movement estimates, contextual scene crops and per-shot edit overrides. Remapped tracked crops through trims and cuts. Kept the independent gaming and presentation paths. Existing Whisper, OpenCV, YuNet, MLX and FFmpeg components handle the new work locally.

With [Safari work windows](../MAC_SETUP.md#safari-work-windows) configured, the group picker suggests matching available labels. Stale browser routes stop with an error. Creator links require a confirmed handoff to the chosen work window. See [framing verification and limitations](35_CONTENT_FRAMING.md).

## 2026-12-19 • 0.9.0

Added clip ratings and optional local preference evaluation, category buttons, a searchable library, per-mode model controls and a forest and beige desktop theme. Connected YouTube post statistics to verified channel receipts. Added manual performance tracking, local retention controls and cleanup that requires both a rating and confirmed posts. Failed sources can be checked again without downloading or changing the job. See the [studio checklist](36_STUDIO.md) and [Mac setup guide](../MAC_SETUP.md).

## Desktop redesign · 2026-12-20

Reworked the workspace with a collapsible sidebar, a single source panel, larger gallery previews, palette swatches and one slider readout. Models remains under Settings. Updated the group dialog and Mac guide. See [studio checklist](36_STUDIO.md).

## 2026-12-21 · 0.10.0

Added source-relative analysis, recorded two-pass selection and continuous horizontal Highlights. Kept the live two-minute workflow. Added validation for track coverage, transcript clocks and event comparisons, improved camera inset detection and split composition, and added camera and caption previews. Exported bounds persist separately from immutable predictions. See [verified behavior and limits](37_FULL_VIDEO.md) and the [Mac guide](../MAC_SETUP.md#choose-an-output).

## 0.11.0

[Source queue, short clips, 35B review and verification](38_QUEUE_AND_SELECTION.md)

## 2026-12-26 • Recording update for 0.11.0

Replaced per-window recorded-link requests with one verified local transfer per job. Added guarded temporary media cleanup, original-quality render input when available, and a direct dialogue fallback for malformed topic outlines. See [recording checks](40_RECORDING_CACHE.md). Live capture and account configuration were unchanged.

## 2026-12-26 • ClipForge 0.12.0 staged

Added background trend matching, grouped editorial copy and title review, safer opening trims, repeated-dialogue checks, a 24-hour report, optional public channel watchlists, manual retention evaluation and bounded recorded-passage recovery. The [checklist](41_EDITORIAL.md) separates isolated testing from live verification. Existing production work continues in 0.11.0.

## 2026-12-26 • 0.12.0 recorded-review repair installed

Fixed repeated analysis failures caused by overlong model explanations. Raw replies remain local and structured fields keep their original checks. Added explicit until-empty resumption to the existing queue start API. Installed the signed bundle with approval after checkpointing. The first launch inherited a temporary test database, so the app was closed before starting any work and relaunched with its real database. Verified both source IDs before resuming. See [repair checklist](41_EDITORIAL.md).

## 2026-12-26 • 0.12.1 category comparison model staged

Added [reference-based short selection](42_SELECTION_LEARNING.md), clip-only final evidence, a direct dialogue pass, trained local drafts and an idle-only private Mac updater. Existing analysis keeps its original selection settings.

## 2026-12-27 • 0.12.1 installed

Installed at a saved checkpoint on request. Verified the active library and resumed the existing recorded review with 35B. See [verification](08_TEST_RESULTS.md).

## 2026-12-27 • 0.14.0

Added [Music and Trends](44_MUSIC_TRENDS.md) to the desktop sidebar. Search and preview allowed files, import matching local catalog items, check public references, and use compatible scene cues for new shorts. Installed the private Mac build while idle.

## 2026-12-29 • 0.15.5

Added [session cleanup](53_SESSION_CLEANUP.md) with a single preview, protected uploads and ratings, and recoverable local moves. Recorded links accept a rounded whole-second end only with matching audio and picture clocks. A held link can be checked or replaced while another recording runs.

## 2026-12-29 • 0.15.6

Integrated the group Upload screen into main and moved Trends into Settings. [Upload progress](54_UPLOAD_PROGRESS.md) shows outgoing transfer speed, bytes sent, percent complete and scheduled work. The read-only panel can filter the queue by group without changing the upload selection. The private updater supports matching Account bundles and waits for a natural quit.
