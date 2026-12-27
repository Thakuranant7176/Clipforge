# ClipForge Final Implementation Status & Architecture Reference

## Executive Summary

ClipForge Streamer Reaction is a local-first desktop codebase for reviewing authorized local video associated with YouTube/Twitch video, clip, or live-channel links. It contains implementations for reaction candidate scoring, vertical and horizontal render packaging, and DaVinci handoff.

This is an **implementation inventory, not a production-readiness claim**. The user prohibited builds, tests, and app launches during development, so no stage has runtime verification in this session. The OpenShorts audit is reference material, not evidence that every stage is complete. Official platform metadata/chat connectors remain placeholders, and ClipForge deliberately does not scrape, extract playback URLs, download media, or circumvent DRM/access controls.

---

## 1. Stage-by-Stage Implementation Summary

Every entry in this section describes source-inspected implementation only. None
has been exercised in this session; use `06_NEXT_STEPS.md` as the acceptance
checklist rather than treating these bullets as observed results.

### Stage A: Core Architecture & Reliability
- **Tauri 2 Native App**: Built with Rust backend and React 19 frontend with zero external cloud dependencies.
- **Sidecar Lifecycle Management**: Automatic supervisor in `desktop/src-tauri/src/system.rs` dynamically discovers ports (starting at 8765, falling back to 8766..8780), launches the Python FastAPI sidecar, verifies health with backoff, tracks the child process handle in a static mutex, and terminates it gracefully on app exit (`tauri::RunEvent::Exit`).
- **Binary Discovery**: Code searches for FFmpeg/FFprobe and a sidecar Python runtime; it supports `CLIPFORGE_SIDECAR_DIR` rather than a fixed checkout path.

### Stage B: Genuine Reaction Detection
- **Streaming Audio Engine**: Code streams 16-bit mono 8kHz PCM in 0.5-second windows. Long-VOD memory/throughput behavior is unmeasured.
- **Zero-Crossing Rate Filtering**: Speech-band frequency validation isolates human vocal tract energy (150 Hz – 3,500 Hz) and rejects sub-bass game rumble (< 120 Hz).
- **Physical Facecam Motion**: Fast optical frame differencing (`cv2.absdiff`) targeted strictly within the normalized Facecam crop.
- **Gameplay Scene Action**: FFmpeg scene filter detects visual cuts and explosive events within the Gameplay crop.
- **Unavailable-signal handling**: Current code keeps unavailable visual/chat signals absent instead of supplying numerical baseline scores.

### Stage C: Transparent Scoring & Corroboration (D-007)
- **Multi-Signal Corroboration**: High and Critical priorities strictly require at least 2 independent signals $\ge 60.0$. Single-signal spikes (e.g. loud game sound with quiet streamer) are capped at Normal priority with clear explanations.
- **Dynamic Weight Redistribution**: When platform chat or Twitch clips data is unavailable, the missing weight is proportionately redistributed across active modalities so weights always sum to 100%.
- **Evidence Availability Reporting**: Candidate `evidence_coverage` presently represents available detector-weight share, not temporal source coverage. Confidence display is unverified.

### Stage D: Real Local ASR
- **Apple Silicon MLX Whisper**: The sidecar has a transcription endpoint intended for a local MLX Whisper installation; dependency/model availability is unverified.
- **Word-Level Timestamps**: Returned word timings are used for karaoke animation when available. When unavailable, the renderer does not substitute a generated title as spoken captions.

### Stage E: Local Qwen Context
- **Model Integration**: The sidecar is configured for a local `mlx-community/Qwen3.5-9B-4bit` model; loading and inference are unverified.
- **Reaction Evaluation**: The endpoint receives measured signal context and has a factual local-signal title fallback when AI evaluation is unavailable.

### Stage F: Resource Management & 16 GB Memory Safety
- **Apple Silicon Hardware Acceleration**: Rendering attempts `h264_videotoolbox` then libx264 fallback. Codec support, speed, CPU use, and memory use are unverified.
- **Pipeline behavior**: FFmpeg child processes are invoked by the backend; UI responsiveness and cancellation behavior require manual verification.

### Stage G: Interactive Region Studio
- **Dual-Region Canvas**: Direct manipulation of Facecam box (top) and Gameplay box (bottom) on actual extracted video frame backgrounds.
- **Direct Pointer Drag & Resize**: Mouse/trackpad drag moves region coordinates; corner resize handle resizes width and height with real-time percentage badges.
- **Bidirectional Synchronization**: Real-time synchronization between canvas pointer interactions and coordinate sliders.
- **Composition Presets**: Cover crop and fit-blurred gameplay modes.
- **Streamer Profile Persistence**: Regions persist directly to assigned streamer profiles.

### Stage H: Vertical Rendering & Animated Captions
- **1080x1920 Composition**: 35% streamer facecam stacked above 65% gameplay.
- **Gaming Bold Subtitles**: Code generates yellow/white animated ASS plus SRT from real ASR words when present; visual legibility and burn-in are unverified.
- **Clean Video Option**: Code writes a captioned `Exports/{clip_name}.mp4` and a clean `Exports/{clip_name}_clean.mp4` when rendering succeeds.

### Stage I: Clip Review Workflow
- **Candidate Trimming**: Interactive IN and OUT timecode trim buttons (`-1s`, `+1s`) in Clip Library with automatic duration recalculation.
- **Persistence of Bounds**: Trimming updates are instantly persisted to SQLite database.
- **Proactive File Missing Relink**: Files moved or unmounted are flagged with a warning banner, disabling render until relinked.

### Stage J: SQLite Persistence
- **Native macOS Database**: Built-in `/usr/bin/sqlite3` targets `~/Movies/ClipForge/clipforge.db`.
- **Relational Tables**:
  - `streamers`: Reusable profiles, folder paths, facecam and gameplay coordinates.
  - `sources`: Monitored VOD links, media metadata, file paths, codecs, duration.
  - `candidates`: Detected reaction moments, IN/OUT bounds, individual signal breakdowns, evidence coverage, output paths.
  - `transcriptions`: Source transcripts with word-level JSON timings.
  - `app_settings`: User threshold, priority, and weight tuning.
- **Workspace Hydration**: Full automatic load on app launch.

### Stage K: Platform Integration Boundaries
- **Strict Boundary**: Accepts YouTube and Twitch video, clip, and live-channel URLs for source reference only. It does not implement live recording, page scraping, hidden-stream extraction, downloading, or access-control/DRM circumvention. The user imports a local video they are allowed to process.
- **Local File Import**: The user selects media they are authorized to process; authorization is a user responsibility, not technically verified by the app.

### Stage L: DaVinci Resolve Free 21.1 Package
- **Automated Directory Packaging**: Each rendered candidate creates an organized package under `~/Movies/ClipForge/Streamers/<Streamer>/DaVinci/<Candidate_ID>/`.
- **FCPXML Timeline**: `timeline.fcpxml` with separate video tracks for webcam and gameplay, and audio track mapped to clean 48kHz WAV.
- **Multi-Format Subtitles**: Burns animated ASS subtitles into MP4, and includes standalone `.srt` and `.json` for timeline import.

---

## 2. Directory Structure of Generated Artifacts

```
~/Movies/ClipForge/
├── clipforge.db                      # SQLite workspace database
└── Streamers/
    └── [Streamer_Name]/
        ├── Candidates/               # Extracted candidate preview frames
        │   └── [candidate_id].jpg
        ├── Exports/                  # Final standalone MP4 outputs
        │   ├── [candidate_id]_vertical_subtitled.mp4
        │   └── [candidate_id]_vertical_clean.mp4
        ├── DaVinci/                  # Complete DaVinci Resolve packages
        │   └── [candidate_id]/
        │       ├── timeline.fcpxml   # DaVinci timeline import
        │       ├── webcam.mov        # Separated streamer crop
        │       ├── gameplay.mov      # Separated gameplay crop
        │       ├── audio_48k.wav     # Clean 48kHz stereo master audio
        │       ├── subtitles.ass     # Gaming Bold animated subtitles
        │       ├── subtitles.srt     # Standard subtitle track
        │       └── words_timing.json # Word-level timestamp metadata
        └── Metadata/                 # Inspection logs and stream profiles
            └── [streamer_name]_profile.json
```

---

## 3. Manual Testing Checklist for User

Since development adheres strictly to zero automated test runs or build commands to conserve token usage, the user should execute this step-by-step verification checklist:

### Step 1: Launch the Application
1. In terminal 1, start the AI Sidecar:
   ```bash
   cd /path/to/ClipForge/ai-sidecar
   .venv/bin/uvicorn server:app --host 127.0.0.1 --port 8765
   ```
2. In terminal 2, start the Tauri Desktop App:
   ```bash
   cd /path/to/ClipForge/desktop
   pnpm tauri dev
   ```

### Step 2: Verify System Readiness
- Confirm the sidecar pill changes to `CONNECTED` only after `/health` reports ready, and confirm FFmpeg/FFprobe availability separately.
- Navigate to **Settings** and create a Streamer Profile (e.g. "Kai Cenat").
- Verify that `~/Movies/ClipForge/Streamers/kai-cenat` is created with subfolders.

### Step 3: Source Intake & Media Linking
- Navigate to **Stream Monitor**.
- Paste a sample YouTube or Twitch video, clip, or live-channel link.
- Click **IMPORT MEDIA** and select an MP4/MOV file from your Mac.
- Confirm resolution, codecs, duration, and preview frame display.

### Step 4: Region Studio Calibration
- Navigate to **Region Studio**.
- Drag the **FACECAM** box over the streamer's webcam and resize it using the bottom-right handle.
- Drag the **GAMEPLAY** box over the game area.
- Click **SAVE TO STREAMER PROFILE**.

### Step 5: Reaction Detection
- Return to **Stream Monitor** and click **ANALYZE REACTIONS**.
- Verify that audio volume spikes, facecam motion, and gameplay action are evaluated without fake data.
- Confirm detected moments appear in **Clip Library**.

### Step 6: Clip Trimming & Rendering
- In **Clip Library**, test the `-1s` / `+1s` IN/OUT trim buttons.
- Click **RENDER 9:16 CLIP**.
- Verify FFmpeg hardware-accelerated rendering executes.
- Click **REVEAL DAVINCI PACKAGE IN FINDER** and inspect `timeline.fcpxml`.

### Step 7: DaVinci Resolve Import
- Open DaVinci Resolve Free 21.1.
- Choose **File > Import > Timeline...** and select `timeline.fcpxml`.
- Confirm webcam track, gameplay track, and audio track populate the timeline correctly.
