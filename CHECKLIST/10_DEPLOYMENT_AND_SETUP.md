# 10 - Deployment and Setup (updated 2026-11-29 - Session 8)

> Current private build • 2026-12-19 • ClipForge 0.7.4 for Apple Silicon. See [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.


## Click-to-Open macOS Setup

The installed app is `~/Applications/ClipForge.app`. Open it from Finder or Launchpad; the Tauri app starts the local sidecar. Do not run Terminal commands for ordinary use.

The setup keeps tools and support files outside the project checkout:
- `~/Library/Application Support/ClipForge/runtime/` — managed Node, Python, Rust tooling, FFmpeg, and FFprobe.
- `~/Library/Application Support/ClipForge/ai-sidecar/` — Python virtual environment and sidecar code.
- `~/Library/Application Support/ClipForge/models/huggingface/` — local Qwen and Whisper model cache.
- `~/Applications/ClipForge.app` — click-to-open desktop app.

On first setup, model weights download from Hugging Face. Keep the Mac online until the downloads finish. The dashboard can open during setup, but Qwen evaluation and Whisper transcription require their local models to be available. Model readiness appears in the Dashboard and Settings diagnostics.

The app uses local video files selected by the user. YouTube/Twitch links identify the source; they do not trigger stream recording, video downloading, or access-control bypass. Rendered clips require an explicit selection and are saved locally; nothing is published automatically.

## Developer / Troubleshooting Setup

These commands are only for development or troubleshooting. They are not part of normal click-to-open use.

## Expected macOS Development Environment
- **Operating System:** macOS Apple Silicon (MacBook Pro M5, 16 GB unified memory, 1 TB SSD)
- **FFmpeg & FFprobe:** discoverable on `PATH`, or in `/opt/homebrew/bin/`; render paths require `libass`, VideoToolbox or libx264.
- **Python:** sidecar virtual environment preferred; `/opt/homebrew/bin/python3` is a fallback.
- **AI Model:** optional local `mlx-community/Qwen3.5-9B-4bit` for sidecar generation/evaluation.
- **Video Editor:** DaVinci Resolve Free 21.1 or compatible for manual FCPXML import testing.

## Manual Development Run

### 1. Launch the Local AI Sidecar
In a terminal window:
```bash
cd /path/to/ClipForge/ai-sidecar
source .venv/bin/activate
uvicorn server:app --host 127.0.0.1 --port 8765
```
Endpoints provided:
- `GET http://127.0.0.1:8765/health` - Health check (status: "ready" or "loading")
- `POST http://127.0.0.1:8765/generate` - Text prompt inference
- `POST http://127.0.0.1:8765/evaluate_reaction` - Structured reaction evaluation and title generation

### 2. Launch the Desktop Application
In a second terminal window:
```bash
cd /path/to/ClipForge/desktop
pnpm tauri dev
```

If launching from a nonstandard checkout, set `CLIPFORGE_SIDECAR_DIR=/path/to/ClipForge/ai-sidecar` before launching the desktop app. The app also attempts adjacent-directory discovery; both paths are unverified until manual testing.

### 3. Creator Workflow Steps
1. **Intake:** Paste a YouTube video/live-channel URL or Twitch VOD/clip/channel URL (canonical duplicate checking enforced, max 3 sources). A live-channel URL identifies the source and does not record it.
2. **Settings:** Create a streamer profile (e.g. "Kai Cenat"). ClipForge automatically creates the streamer's directory tree under `~/Movies/ClipForge/Streamers/{StreamerName}/` with `Candidates/`, `Exports/`, `DaVinci/`, and `Metadata/`.
3. **Import Media:** Either click **OPEN LOCAL VIDEO** to begin directly from a user-selected file, or add a YouTube/Twitch URL, download a video you are allowed to use, then click **IMPORT MEDIA** to associate the local file. ClipForge inspects duration, resolution, fps, and codecs with FFprobe and retrieves an initial preview frame.
4. **Region Studio:** Select the active source. ClipForge displays the extracted video frame on the canvas. Adjust the normalized Facecam and Gameplay boxes. Preview the resulting 9:16 vertical composition. Click "SAVE TO STREAMER PROFILE".
5. **Reaction Analysis:** In Stream Monitor, click "ANALYZE REACTIONS". The native Rust engine processes the audio track at 50-100x realtime, identifies volume surges and peaks, fuses visual/action scores, queries Qwen 3.5 for punchy titles, and creates candidate moments that exceed the configured threshold (default: 78%).
6. **Review & Render:** In Clip Library, choose **Vertical 9:16** or **Horizontal 16:9**, preview detected moments, and render. Vertical uses facecam top/gameplay bottom; horizontal uses facecam left/gameplay right. Outputs are grouped under `<storage root>/Clip/<source>/` with their DaVinci package.
7. **DaVinci Resolve Import:** Click "📁 REVEAL DAVINCI PACKAGE IN FINDER". In DaVinci Resolve Free 21.1, choose *File > Import > Timeline...* and select `timeline.fcpxml`.

## Current Machine Install Record

- macOS Apple Silicon, reset-machine recovery performed 2026-11-29.
- Managed runtime and local sidecar dependencies installed under Application Support.
- FFmpeg/FFprobe installed and discovered by the dashboard.
- Production app built and copied to `~/Applications/ClipForge.app`; launch and dashboard rendering were visually confirmed.
- Qwen 3.5 and Whisper model downloads were started; do not mark local AI ready until the downloads finish and the sidecar health status reports ready.
- End-to-end local media import, analysis, rendering, and DaVinci Resolve import still need creator-side manual verification with an authorized video.


## 2026-11-29 — Installed app and first export verified

The clickable app is installed at ~/Applications/ClipForge.app. Qwen and Whisper weights completed downloading. Local Qwen generation succeeded in 3.9 seconds and Whisper returned word timestamps for the original narrated sample in 5.19 seconds.

The production build passed TypeScript, Vite, Rust compilation and app packaging. The installed dashboard imported the sample via the native file picker, scanned it (no highlights at the configured threshold), accepted a manual range, and exported a 16.5-second 1080x1920 H.264 MP4 with AAC audio and a DaVinci package. This original walkthrough sample is retained in the workspace. Real streamer highlight quality and DaVinci Resolve import remain unverified.

Implemented manual clip ranges, full-frame composition, playable range previews, direct MP4 Finder reveal, responsive background processing, source-specific region persistence, and startup model loading in the background. Silent recordings and end-of-file ranges now have export handling.

The installed app was quit, the temporary manual sidecar was stopped, and the app was reopened. Its own sidecar progressed from Loading to Connected. The imported source and exported clip survived the restart. Normal startup requires opening ClipForge.app only.

## Local files and Brave
In the smart capture panel select Recorded YouTube / Twitch video for an uploaded video URL, or Video file on this Mac → Choose video file for a downloaded recording. Choose Preview areas if you need facecam/gameplay framing, then Find complete highlights. Review/export in Clip Library. Local files do not use Brave or internet acquisition.
Connect Brave automatically saves the selected profile and enabled preference. A different profile can be chosen if needed. “Brave Safe Storage” is a macOS login-Keychain request, normally unlocked with the Mac account password. Profile discovery alone does not prove signed-in YouTube playback; the source link still needs to resolve.
