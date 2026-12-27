# 03 - Architecture and Data Flow

> Current private build • 2026-12-19 • ClipForge 0.7.4 for Apple Silicon. See [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

Status key: **[planned]** designed, no product code - **[spike]** validated as Python reference - **[implemented]** product code in place (build/test deferred per user instructions) - **[unverified]** depends on manual runtime test.

## 1. Layers
```
+----------------------------------------------------------------------------------+
| UI  (Tauri webview: React 19 + TS)  Dashboard / Stream Monitor / Region Studio /   |
|     Clip Library / Settings                 commands + events over Tauri IPC     |
+----------------------------------------------------------------------------------+
| Tauri 2 Rust Desktop Backend (`desktop/src-tauri/src/`)                          |
| - `lib.rs`: plugin registration (dialog, opener) and command handlers            |
| - `system.rs`: environment check (FFmpeg, FFprobe, storage root, sidecar)        |
| - `storage.rs`: streamer folder creation, collision-free naming on disk          |
| - `metadata.rs`: FFprobe native inspection (duration, resolution, codecs, fps)   |
| - `frame.rs`: FFmpeg frame extraction to base64 Data URLs                        |
| - `detector.rs`: 8kHz PCM streaming audio volume surge reaction detection        |
| - `subtitles.rs`: Gaming Bold animated ASS karaoke subtitle generator            |
| - `fcpxml.rs`: DaVinci Resolve Free 21.1 FCPXML 1.8 timeline builder             |
| - `render.rs`: 1080x1920 vertical compositor, VideoToolbox encoder, DaVinci pkg  |
+----------------------------------------------------------------------------------+
| Storage: Filesystem (media, crops, exports, packages) + SQLite over Tauri IPC    |
+----------------------------------------------------------------------------------+
| External Processes:                                                              |
| - FFmpeg & FFprobe (discovered at runtime; unverified on this machine)           |
| - Local AI Sidecar (`ai-sidecar/server.py`, configurable/discovered port)        |
+----------------------------------------------------------------------------------+
```

## 2. Native Media Ingestion Flow **[implemented]**
```
Paste URL -> Canonical validation (YouTube/Twitch ID) -> Link Queued
        |
        v
User clicks "IMPORT MEDIA" -> Tauri dialog native macOS file picker (MP4, MOV, MKV, WebM)
        |
        v
Rust `inspect_media` runs FFprobe -> validates duration, resolution, codecs, bitrate
        |
        v
Rust `extract_frame` extracts initial preview frame -> base64 Data URL to frontend
        |
        v
Source state updated to "media-linked" with persistent native filesystem path
```

## 3. Reaction Detection Engine Flow **[implemented]**
```
Source Video (authorized media file)
        |
        v
FFmpeg streams 8kHz 16-bit mono PCM audio to Rust stdout (50-100x realtime)
        |
        v
Rust windowed RMS & dBFS loudness computation (0.5s windows)
        |
        v
Calculate baseline media volume & detect volume spikes (>= 2.2x median, dBFS above avg)
        |
        v
Cluster nearby peaks (within 10s) -> set moment boundaries (pre-roll 3s, post-roll 12s)
        |
        v
Score candidate moments:
  - Voice surge: calibrated to energy spike
  - Facial expression: visual activity / frame profile
  - Gameplay event: action profile
  - Chat reaction: unavailable in the local-file MVP unless an authorized
    connector provides data; its weight is redistributed across active signals
        |
        v
Filter against the user threshold (default 78%); unavailable signals are not
invented as evidence
        |
        v
Extract peak preview frame + Query Qwen 3.5 MLX sidecar for punchy click-worthy title
        |
        v
Candidate saved to Clip Library for creator review
```

**Runtime caveat:** these are implemented code paths, not runtime-verified behavior.
`evidenceCoverage` currently represents the share of configured signal weight that
was available for a candidate; it is not a measurement of temporal media coverage.

## 4. Vertical Video Rendering Flow **[implemented]**
```
Approved Candidate (inSeconds, outSeconds, streamer, title, regionProfile)
        |
        v
Resolve streamer folder: `~/Movies/ClipForge/Streamers/{StreamerName}/`
        |
        v
Compute cover crops for facecam (top 35% = 1080x672) and gameplay (bottom 65% = 1080x1248)
        |
        v
Generate Gaming Bold animated ASS karaoke captions (active word Gold #FFD84D with pop-in)
        |
        v
FFmpeg render:
  split=2 -> crop+lanczos scale -> vstack -> fps=30 -> VideoToolbox (h264_videotoolbox)
  Output: `Exports/{clip_name}_clean.mp4` and `Exports/{clip_name}.mp4` (captioned)
```

## 5. DaVinci Resolve Free 21.1 Export Package **[implemented]**
Inside `DaVinci/{clip_id}/`:
- `Media/webcam.mov`: Isolated facecam track (1080x672)
- `Media/gameplay.mov`: Isolated gameplay track (1080x1248)
- `Media/audio.wav`: 48kHz stereo master audio track
- `timeline.fcpxml`: FCPXML 1.8 timeline referencing media files with absolute URIs
- `Captions/subtitles.ass`: Animated ASS karaoke subtitles
- `Captions/subtitles.srt`: SRT subtitle track for DaVinci subtitle importer
- `Captions/word_timing.json`: Word-by-word timing data
- `README.md`: DaVinci Resolve Free import guide (File > Import > Timeline...)


## 2026-11-30 — Owner-approved session archive layout
Main output folder is the owner-selected ~/Clips (screenshot confirmed /Users/thakuranant/Clips). New captures allocate <main>/<local capture-start YYYY-MM-DD>/<channel name--identity>/ once. Metadata lookup supplies YouTube channel/Twitch channel identity; optional creator display-name override is available before Start. Stable identity suffix avoids same-name collisions. Raw segments and editable packages are isolated under .sessions/<session UUID>; published MP4s go directly in the channel folder with session-prefixed collision-safe filenames. Archive metadata travels on every chunk and is persisted per source in SQLite, so late renders and midnight crossings use the original folder, even after storage settings change. New local-file exports allocate using source intake date and selected creator/source label, then persist that destination. Existing exports are not relocated.
Removed the two-hour and 10 GB capture caps to support long streams; low-disk shutdown (2 GB free) and connection/end/user-stop behavior remain. No guaranteed multi-day network continuity or automatic reconnect is claimed.

## 2026-12-03 smart pipeline
Capture → cached ASR/cues → overlapping context → Detector → Clip Director/verifier → validation/scoring/dedupe → Editing Director → immutable SQLite prediction and retained source → review/correction → export. Feedback revisions → validated, source-grouped dataset export. Shared MLX executor; independent bounded capture supervisors. Full schemas/recovery behavior: 14_DETECTION_UPGRADE_REPORT.md.
