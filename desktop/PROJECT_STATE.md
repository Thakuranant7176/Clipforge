# Desktop MVP state — 2026-11-28 (Session 4)

## Status
The repository contains a substantial native desktop implementation across Rust, React 19, and a Python AI sidecar. It is **not verified**. No build, launch, automated test, MLX inference, FFmpeg render, SQLite migration, or DaVinci Resolve import was run by this agent; do not describe it as complete or production-ready.

Session 5 removed fabricated fallback visual scores and title-derived caption words, uses FFprobe dimensions for rendering, returns errors from failed FFmpeg substeps, persists detection settings/source deletion, and removes the hard-coded sidecar checkout path. Manual verification remains the immediate next step in `CHECKLIST/06_NEXT_STEPS.md`.

## Implemented Architecture

| Area | Current Implementation | Deliberate Boundary |
|---|---|---|
| Link Intake | Up to 3 YouTube/Twitch URLs with canonical ID extraction and duplicate prevention | Never downloads or scrapes stream video directly. |
| Media Import | Native macOS picker supports direct local-video sources or associating an authorized local file with a link | A URL alone is not media authorization or a downloader. |
| Metadata | Native FFprobe inspection in Rust (`duration_seconds`, `width`, `height`, `video_codec`, `audio_codec`, `fps`, `bit_rate`) | Reads local file header; no cloud metadata needed. |
| Streamer Storage | Rust folder creator ensures `~/Movies/ClipForge/Streamers/{StreamerName}/` with `Candidates/`, `Exports/`, `DaVinci/`, and `Metadata/` directories exist on disk | Collision-safe, case-insensitive, traversal-safe. |
| SQLite Persistence | `db.rs` at `~/Movies/ClipForge/clipforge.db` via `/usr/bin/sqlite3` CLI. Schema: `streamers`, `sources`, `candidates`, `transcriptions`, `app_settings`. Full workspace hydrated on boot. | macOS built-in sqlite3 — no external crate dependency. |
| Region Studio | Video frame extraction → base64 canvas background; interactive pointer drag + corner resize handle; live % coordinate badge; live 9:16 vertical composition preview; region saved to SQLite-backed streamer profile. | User visually adjusts facecam/gameplay framing before rendering. |
| Missing File Detection | Proactive file existence check on mount/tab switch; `isMissingFile` + `status:"media-missing"` warning card; relink by re-importing. | Prevents crash on moved/deleted source files. |
| Reaction Detection | Native Rust engine supports `best-moments` sensitivity for recorded video and a stricter `streamer-reactions` profile; both use streaming PCM, ROI motion, scene cuts, corroboration, and Qwen title evaluation. | Missing visual/chat signals are not replaced with fabricated numerical baselines. Only moments meeting configured threshold (default 78%) are stored. |
| Clip Review | Candidates in Clip Library: thumbnail preview, score badge, IN/OUT trim controls (±1s, SQLite-persisted), confidence badges (High/Medium/Low), evidence chips (Voice/Facecam/Gameplay), `isMissingFile` warnings. | Manual Approve/Reject review workflow before any render. |
| Local ASR | mlx-whisper 0.4.3 installed in `ai-sidecar/.venv`; `/transcribe` endpoint returns word-level timestamps. | No cloud transcription; runs fully on-device on Apple Silicon. |
| Render & Folders | FFmpeg can compose vertical 1080x1920 (top/bottom) or horizontal 1920x1080 (left/right) media, packages, captions, and FCPXML; every input source gets `<storage root>/Clip/<source>/`. | Explicit render trigger only; no automatic publishing. |
| Caption Engine | Gaming Bold animated ASS karaoke captions with word-level highlight color transitions (Gold/Yellow #FFD84D with pop-in scale effect); SRT and `word_timing.json` generation. | ASS subtitle filter burned in with safe path escaping. |
| DaVinci Resolve | Complete DaVinci Resolve Free 21.1 export package in `DaVinci/{clip_id}/` (`timeline.fcpxml`, `Media/webcam.mov`, `Media/gameplay.mov`, `Media/audio.wav`, `Captions/`, `README.md`) | Compatible with free DaVinci Resolve (File > Import > Timeline...). |
| Finder Reveal | 1-click native macOS Finder reveal (`open_in_finder`) | Opens the rendered clip and DaVinci package in macOS Finder. |

## Do Not Regress
- Keep default threshold at `78` and default priority at `High` unless changed by user.
- Keep signal weights editable (Streamer voice intensity: 30%, Facial expression: 25%, Chat reaction: 25%, Gameplay event: 20%) and snapshot into candidate records.
- Never manufacture placeholder or fake candidate results.
- Never download unauthorized streams behind pasted links.
- D-007 corroboration rule must remain active: High/Critical candidates require ≥2 signals ≥60.
- SQLite persistence must remain wired for all add/assign/analyze/render/create/save actions.
- Interactive drag + resize must remain the primary region editing UX (sliders remain as numeric fallback).

## Key Path References
| Item | Path |
|---|---|
| DB | `~/Movies/ClipForge/clipforge.db` |
| Streamers root | `~/Movies/ClipForge/Streamers/` |
| FFmpeg | `/opt/homebrew/bin/ffmpeg` |
| FFprobe | `/opt/homebrew/bin/ffprobe` |
| Sidecar | `CLIPFORGE_SIDECAR_DIR` when set; otherwise discovered relative to the app/check-out (unverified) |
| Sidecar venv | `ai-sidecar/.venv/bin/python` |
| Sidecar port | Dynamic starting at 8765 (pub static `ACTIVE_PORT` in `system.rs`) |
