# 01 - Master Checklist

[0.15.6 Upload progress and verification](54_UPLOAD_PROGRESS.md)

[0.15.5 Session cleanup, recovery and verification](53_SESSION_CLEANUP.md)

[0.14.0 Music, Trends and verification](44_MUSIC_TRENDS.md)

See [0.13.0 music acceptance record](43_MUSIC.md) for verified work and outstanding listening, research and personal training checks.

[0.12.0 editorial tools, verification and pending installation](41_EDITORIAL.md)

> Current private build • 2026-12-19 • ClipForge 0.9.0 for Apple Silicon. See [studio checklist and tests](36_STUDIO.md), [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

Legend: `[ ]` not started - `[~]` in progress - `[x]` completed and tested - `[!]` blocked/needs investigation - `[o]` implemented (validation deferred per user instruction).
`(spike)` = verified only as a Python reference (Linux sandbox). Updated 2026-11-29 (Session 7).

## Milestone 0 - Foundation and documentation
- [x] AGENTS.md, README.md, CHECKLIST/ (all 11 files + index)
- [x] Dependency/API inventory (09)
- [x] Architecture description (03)
- [o] Database design — SQLite schema (streamers, sources, candidates, transcriptions, app_settings) implemented in db.rs
- [x] Product specification and technical guidelines

## Milestone 1 - Desktop application
- [o] Tauri 2 + React + TS desktop application (dialog plugin, opener, IPC commands)
- [o] Rust desktop backend commands:
  - `check_system_status`: detects FFmpeg, FFprobe, and local AI sidecar
  - `inspect_media`: FFprobe native video inspection (duration, resolution, codecs, fps, bitrate)
  - `create_streamer_folders`: creates streamer directories (`Candidates`, `Exports`, `DaVinci`, `Metadata`)
  - `extract_frame`: extracts base64 frame preview for Region Studio
  - `analyze_video_reactions`: genuine audio volume surge analysis and reaction detection
  - `render_candidate_clip`: 1080x1920 vertical video composition, VideoToolbox encoder, and DaVinci package export
  - `open_in_finder`: reveals exported clips and folders in macOS Finder
- [o] Frontend state: sources, streamer profiles, region editor, real-time 9:16 layout preview, candidate review, detection settings

## Milestone 2 - Local AI
- [o] Qwen 3.5 9B 4-bit via MLX on Apple Silicon (cached on user machine)
- [o] Python AI Sidecar (`ai-sidecar/server.py`) with `/health`, `/generate`, and `/evaluate_reaction`
- [o] Structured reaction moment evaluation and click-worthy title generation
- [o] Local Whisper ASR — mlx-whisper 0.4.3 installed in ai-sidecar/.venv; /transcribe endpoint live with word-level timestamps

## Milestone 3 - Stream connections
- [o] Safe link intake UI: max-three queue, canonical YouTube & Twitch video, clip, and live-channel URL parsing
- [o] Native media file picker via Tauri Dialog plugin (MP4, MOV, MKV, WebM, M4V)
- [o] Native filesystem path retention and FFprobe metadata inspection
- [x] Compliant ingestion boundary: no unauthorized scraping, DRM bypass, or direct stream rip

## Milestone 4 - Detection
- [x] Weights normalization, redistribution for unavailable signals, threshold validation (spike: T-001)
- [o] Genuine reaction detection engine:
  - 8kHz 16-bit PCM streaming audio analysis
  - RMS energy calculation and dBFS volume spike detection
  - Clustering of peak moments with pre-roll and post-roll margins
  - Weighted signal fusion (Voice surge, Facial react, Gameplay action, Chat redistributed)
  - Strict threshold filtering (default: 78%) - zero fake candidates
  - Thumbnail frame extraction at peak reaction timestamp
- [o] Detection Settings UI (sliders, live thresholds, custom weights, priority selection)

## Milestone 5 - Candidate review
- [o] Candidate review cards in Clip Library:
  - Video frame thumbnail
  - IN / OUT timecodes and duration
  - Detection score badge and signal breakdown
  - Reaction explanation and AI title
  - Status transitions: Saved -> Approved / Rejected -> Rendered
- [o] Duration constraints: 10s to 90s enforced

## Milestone 6 - Rendering
- [x] Layout math: 35% webcam, 65% gameplay, even heights (spike: T-002)
- [x] Aspect-correct cover crops: no stretching, no black letterboxes (spike: T-005)
- [o] FFmpeg 1080x1920 vertical rendering engine:
  - Facecam crop + Lanczos scale to 1080x672
  - Gameplay crop + Lanczos scale to 1080x1248
  - Vertical stacking (`vstack`)
  - macOS VideoToolbox hardware acceleration (`h264_videotoolbox`) with `libx264` fallback
  - Clean master clip (`final_clean.mp4`) and captioned clip (`final_captioned.mp4`)

## Milestone 7 - Caption engine
- [x] Gaming Bold animated ASS karaoke subtitle generation (spike: T-007, T-008)
- [o] Word-level highlight color transitions (Gold/Yellow #FFD84D with pop-in scale animation)
- [o] ASS subtitle burn-in via FFmpeg `ass` filter with macOS path escaping
- [o] Separate subtitle exports: `Captions/subtitles.ass`, `Captions/subtitles.srt`, `word_timing.json`

## Milestone 8 - Storage and DaVinci Resolve
- [o] Safe streamer folder naming and disk directory creation:
  - `~/Movies/ClipForge/Streamers/{StreamerName}/`
  - Subdirectories: `Candidates/`, `Exports/`, `DaVinci/`, `Metadata/`
- [o] DaVinci Resolve Free 21.1 project package:
  - `Media/webcam.mov` (Facecam video track)
  - `Media/gameplay.mov` (Gameplay video track)
  - `Media/audio.wav` (Clean 48kHz stereo master audio)
  - `timeline.fcpxml` (FCPXML 1.8 timeline import file)
  - `Captions/subtitles.srt` (Subtitle track for DaVinci)
  - `README.md` (Step-by-step import instructions)
- [o] Reveal in Finder: 1-click open of the rendered clip and DaVinci package folder

## Milestone 9 - Product polish
- [o] Dark ClipForge aesthetic: lime accent, minimal creator feel, typography
- [o] Error handling and system diagnostic reporting
- [ ] Packaging and release distribution

## Milestone 10 - SQLite Persistence & State Durability (Session 4)
- [o] SQLite database at `~/Movies/ClipForge/clipforge.db` via `/usr/bin/sqlite3` CLI (macOS built-in; no external crate needed)
- [o] Schema: `streamers`, `sources`, `candidates`, `transcriptions`, `app_settings` tables with `CREATE TABLE IF NOT EXISTS` migrations
- [o] IPC commands: `db_init`, `db_load_workspace`, `db_save_streamer`, `db_save_source`, `db_save_candidate`, `db_update_candidate_status`, `db_update_candidate_bounds`
- [o] Frontend hydrates from SQLite on app boot (streamers, sources, candidates)
- [o] All add/assign/analyze/render/create/save actions immediately persist to SQLite
- [o] Workspace survives application restarts

## Milestone 11 - Interactivity & UX Improvements (Session 4)
- [o] Interactive Region Studio: pointer event drag + corner resize handle (no slider required)
- [o] `region-resize-handle` (12×12 corner) + `region-coords-badge` (live % readout)
- [o] IN/OUT clip trim controls in Clip Library (±1s per click, persisted to SQLite)
- [o] Missing file detection: proactive existence check on mount/tab switch; `isMissingFile` flag + `status:"media-missing"` warning card
- [o] Confidence badges (High/Medium/Low) derived from `evidenceCoverage` field
- [o] Evidence chips showing which signals contributed (voice, facecam, gameplay)

## Milestone 12 - Detection Engine Upgrade (Session 4)
- [o] ZCR (Zero Crossing Rate) speech-band filtering — ZCR < 0.015 rejects sub-bass music rumble from voice signal
- [o] Genuine facecam motion scoring via sidecar `/analyze_facecam_motion` (OpenCV `cv2.absdiff` within normalized facecam ROI)
- [o] Genuine gameplay scene-cut scoring via FFmpeg `select='gt(scene,0.25)'` on gameplay crop segment
- [o] D-007 corroboration rule: High/Critical priority candidates require ≥2 signals scoring ≥60; single-signal spikes capped at Normal priority
- [o] Evidence availability field: share of configured detector weight available for a candidate (not temporal source coverage)
- [o] `region_profile` passed from frontend → `analyze_video_reactions` IPC → `analyze_media_reactions` → facecam/gameplay scoring

## Milestone 13 - ASR Integration (Session 4)
- [o] mlx-whisper 0.4.3 installed in `ai-sidecar/.venv`
- [o] `/transcribe` endpoint in `server.py` — accepts audio file path, returns word-level timestamps compatible with Gaming Bold ASS karaoke
- [o] `render.rs` calls `/transcribe` via sidecar to get real word timestamps before subtitle generation

## Milestone 14 - Integrity corrections (Session 5)
- [o] Removed fabricated fallback visual detector scores and title-derived subtitle words; unavailable evidence remains unavailable.
- [o] Renderer uses FFprobe source dimensions, enforces 10–90 second duration, copies final masters into the DaVinci package, allocates collision-safe export sequence numbers, and propagates failed FFmpeg substeps.
- [o] Detection settings and source removal now persist through SQLite IPC; collision-safe streamer folders return the actual allocated folder name.
- [o] Sidecar discovery supports `CLIPFORGE_SIDECAR_DIR` and repository-relative locations instead of a hard-coded user checkout path.
- [ ] Validate every Session 3–5 implementation against real media and record results. No implementation entry above is a verified pass.

## Milestone 15 - Local Video and Flexible Output (Session 6)
- [o] Direct local video intake without mandatory URL entry
- [o] Per-source best-moments / streamer-reactions sensitivity selection
- [o] One stable `Clip/<source>/` folder for every link or local input
- [o] Vertical 9:16 and horizontal 16:9 render/package/FCPXML layouts
- [ ] Manually validate Session 6 with a local MP4/MOV with audio, in both aspect ratios.

## Milestone 16 - YouTube/Twitch Live-Link References (Session 7)
- [o] Accept YouTube video/live-channel and Twitch VOD/clip/channel links as source references.
- [o] Pair a link with a user-selected local video before running analysis.
- [o] Explain in the intake UI that a live-channel link does not record a stream.
- [ ] Manually validate live-channel URL parsing and local media association on macOS.

## Detection and feedback upgrade — 2026-12-03
- [x] Quality settings/presets persistence, structured boundaries, immutable feedback and dataset grouping verified by automated tests.
- [x] Production app build/install/startup and captioned corrected export verified.
- [~] Live recovery verified in simulation; real platform outages and prolonged multi-source operation pending.
- [~] New UI builds and API actions work; GUI click-through pending.
- [ ] Human-labelled before/after highlight-quality evaluation.
See 14_DETECTION_UPGRADE_REPORT.md.

[0.12.1 category learning, examples and evaluation](42_SELECTION_LEARNING.md)
