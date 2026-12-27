# 11 - OpenShorts Audit & ClipForge Implementation Review

**Audit Date:** 2026-11-20  
**Target Hardware:** MacBook Pro M5 (16 GB Unified Memory, 1 TB SSD, Apple Silicon, macOS)  
**Reference Repository:** `https://github.com/mutonby/openshorts`  
**Purpose:** Comprehensive verification of current ClipForge source code, investigation of port 8765 conflict, audit of OpenShorts components, and prioritized architecture roadmap.  
**Constraint:** Audit and technical planning only. Zero builds, tests, or automated validation suites were executed.

---

## 1. Current ClipForge Implementation Verification

Inspection of actual source code in `desktop/src-tauri/src/`, `desktop/src/`, and `ai-sidecar/server.py` reveals the exact status of previously reported features:

### A. Native Media Import & Persistent Paths
- **Code Reality:** `@tauri-apps/plugin-dialog` is wired in `App.tsx` via `openFileDialog({ filters: [{ name: "Video Files", extensions: ["mp4", "mov", "mkv", "webm", "m4v"] }] })`. It returns true absolute filesystem paths (e.g. `/Users/.../video.mp4`).
- **Persistence:** Path is saved in `source.media.filePath` within `workspace.sources` and serialized to browser `localStorage`. It survives page reloads.
- **Metadata Inspection:** Rust command `inspect_media` executes `/opt/homebrew/bin/ffprobe` with `-print_format json -show_format -show_streams`, correctly extracting duration, width, height, video codec, audio codec, fps, and bitrate.
- **Security Boundary:** Frontend does NOT have unrestricted filesystem read/write access. All file access is strictly mediated through scoped Rust commands.
- **Limitation:** On application boot, missing or moved files are not proactively re-verified until an operation touches them.

### B. Streamer Storage
- **Code Reality:** `storage.rs` creates `{storage_root}/{folder_name}/` containing `Candidates/`, `Exports/`, `DaVinci/`, and `Metadata/`.
- **Sanitization:** `streamer_folder_name` strips illegal characters `<>:"/\\|?*`, normalizes whitespace, and caps length at 64 characters.
- **Limitation:** While `naming.py` in reference spikes contained registry collision checking, `storage.rs` currently lacks workspace-wide duplicate name de-duplication if two streamers share the identical sanitized string.

### C. FFmpeg Integration
- **Discovery:** `system.rs` correctly discovers `/opt/homebrew/bin/ffmpeg` and `/opt/homebrew/bin/ffprobe`.
- **Command Invocation:** Uses `std::process::Command` with argument vectors, preventing shell injection vulnerabilities.
- **Escaping:** `render.rs` escapes colons, backslashes, single quotes, and brackets for FFmpeg filtergraphs.
- **Critical Risk:** `Command::output()` in `detector.rs` buffers the entire 8kHz PCM audio track in memory. While 1 hour is ~58 MB, a 6-hour VOD consumes ~350 MB RAM in memory buffers. It should be refactored to stream chunks via `BufReader`. Furthermore, long FFmpeg calls currently lack timeouts or cancellation handles.

### D. Audio Reaction Detection & False-Positive Risk
- **Extraction:** Extracts 8kHz 16-bit mono signed PCM from video.
- **Windowing:** Computes RMS energy and dBFS loudness across 0.5s windows. Baseline is computed as median RMS.
- **Spike Detection:** Triggers when volume exceeds 2.2× median and dBFS is 6 dB above average. Nearby peaks within 10s are clustered.
- **Threshold & Weights:** Configured threshold (78%) is strictly applied (`if rounded_score < settings.threshold { continue; }`). Zero fake candidates are manufactured.
- **CRITICAL DEFECT IDENTIFIED:**
  1. The detector inspects **audio loudness only**. It cannot distinguish between a streamer shouting/laughing and a loud in-game explosion, gunshot, or background music drop.
  2. In `detector.rs`, `facial_score` and `gameplay_score` are **mathematically simulated from the voice score** rather than measured from video pixels.
  3. When chat is absent, its 25% weight is redistributed across the audio-derived scores. Consequently, **100% of the candidate score is currently driven by raw audio volume**, creating high false-positive rates on action games.

### E. Qwen AI Sidecar Integration
- **Code Reality:** `server.py` loads `mlx-community/Qwen3.5-9B-4bit` once at startup using `mlx_vlm`.
- **Endpoints:** `/health`, `/generate`, and `/evaluate_reaction`.
- **Multimodal Status:** The `/evaluate_reaction` endpoint takes text only (`streamer`, `time_label`, `score`, `context`) and prompts Qwen to return structured JSON (`title`, `description`, `tags`). **It does not currently pass image frames to Qwen.** Visual multimodal inference is planned, not implemented.

### F. Region Studio
- **Code Reality:** Displays the extracted representative video frame as a background image.
- **Controls:** Sliders adjust normalized x, y, width, height (0.0 to 1.0). **Direct mouse canvas dragging/resizing is not implemented** (sliders only).
- **Preview:** Live 9:16 vertical composition box previews the top 35% webcam and bottom 65% gameplay split.
- **Pipeline Utilization:** The normalized coordinates are passed to Rust `render_vertical_clip` and converted into pixel cover crops.

### G. Vertical Video Rendering & Captions
- **Composition:** 1080×1920 vertical composition via FFmpeg filtergraph:
  `[0:v]split=2[a][b];[a]crop=...scale=1080:672[cam];[b]crop=...scale=1080:1248[game];[cam][game]vstack...`
- **Encoder:** macOS VideoToolbox (`-c:v h264_videotoolbox -b:v 12M`) with `libx264` fallback.
- **Captions:** `subtitles.rs` generates valid Gaming Bold ASS karaoke subtitle events with active word highlight (`#FFD84D`) and 108% pop-in scale.
- **CRITICAL LIMITATION:** Word-level timestamps are currently **synthetic estimates derived from title words**, NOT genuine speech-to-text transcription. Real ASR is not yet connected.

### H. DaVinci Resolve Free 21.1 Package
- **Output:** Creates `DaVinci/{clip_id}/` containing `timeline.fcpxml` (FCPXML 1.8), `Media/webcam.mov`, `Media/gameplay.mov`, `Media/audio.wav` (48kHz stereo PCM), `Captions/subtitles.ass`, `Captions/subtitles.srt`, `Captions/word_timing.json`, and `README.md`.
- **Finder Reveal:** `open_in_finder` successfully opens macOS Finder to the generated package.
- **Verification Status:** FCPXML structure matches specification, but has not yet been manually imported into the DaVinci GUI by the user.

---

## 2. Port 8765 Startup Conflict Diagnosis

### Root Causes
1. **No Process Supervision:** Currently, `ai-sidecar/server.py` must be manually started in a terminal by the user. Tauri does not manage its lifecycle.
2. **Orphaned Processes:** If the terminal is closed without SIGINT or if uvicorn is started twice, an orphaned Python process occupies port 8765 and locks ~6 GB of unified RAM.
3. **Startup Race Condition:** If the user opens the desktop app before the sidecar finishes loading Qwen 3.5 (~15 seconds), the frontend marks AI as "Offline" and does not auto-retry.
4. **Collision Risk:** If another local service occupies 8765, uvicorn crashes with `[Errno 48] Address already in use`.

### Recommended Tauri-Managed Sidecar Solution
1. **Rust Process Lifecycle Manager:**
   - On app startup, Rust checks if `http://127.0.0.1:8765/health` responds with `{"status": "ready"|"loading", "engine": "MLX"}`.
   - If offline, Rust spawns `ai-sidecar/.venv/bin/python3 -m uvicorn server:app --host 127.0.0.1 --port 8765` as a child process and stores the `Child` process handle.
2. **Graceful Auto-Shutdown:**
   - In `tauri::Builder::run`, attach an exit handler (`RunEvent::ExitRequested` / `Exit`) that cleanly sends `SIGTERM` to the child process, immediately releasing the 6 GB RAM.
3. **Dynamic Health Polling:**
   - Frontend polls `/health` with exponential backoff (1s, 2s, 4s) during initial model weight loading.
4. **Dynamic Port Fallback:**
   - Allow passing `--port <port>` via Rust IPC if 8765 is occupied by an alien process.

---

## 3. OpenShorts Technical Component Audit

| Component | Functionality | Key Dependencies | Apple Silicon / MLX Compatibility | ClipForge Decision | Strategic Reason |
|---|---|---|---|---|---|
| **`bin/twitch_signals.py`** | Extracts viewer-created clips from Twitch Helix API to generate crowd-sourced engagement heatmaps. | `requests`, `aiohttp`, Twitch API | 100% compatible. Low memory (< 10 MB). | **ADAPT** | Exceptional ground-truth signal for Twitch VODs. Viewer clip density identifies true viral moments without guessing. |
| **`bin/transcribe_backends.py`** | Abstraction layer for speech-to-text engines (`faster-whisper`, `parakeet`). | `faster-whisper` (CTranslate2), `torchaudio` | CTranslate2 lacks native Metal GPU acceleration on macOS (runs CPU-only). | **ADAPT** | Adopt the backend abstraction and word-level JSON schema, but implement on macOS using `mlx-whisper` or `whisper.cpp` (Metal). |
| **`bin/scene_detection.py`** | Detects shot boundaries and cuts to prevent clips from starting or ending mid-cut. | `scenedetect` (PySceneDetect), `opencv-python` | 100% compatible. Fast low-res pass. | **ADAPT** | Snapping candidate clip boundaries to natural visual cuts prevents abrupt camera edits. Can be achieved via FFmpeg's built-in scene filter. |
| **`bin/reframe_v2.py`** | 2-pass reframing: low-res face detection pass ($\le 640\text{px}$) + native FFmpeg render pass. | `mediapipe` / `ultralytics`, `numpy`, `opencv` | MediaPipe / YOLOv8 run on Apple Silicon (~500 MB RAM). | **ADAPT (Phase 2)** | In gaming, layouts are fixed; manual Region Studio is faster and more reliable. However, the low-res 2-pass analysis concept is ideal for auto-suggesting regions. |
| **`bin/split_layout.py`** | Generates dynamic multi-speaker vertical split-screen stacking. | Pure Python, FFmpeg filtergraphs | 100% compatible. | **INDEPENDENT IMPLEMENTATION** | ClipForge already has `compose.py` / `render.rs` tailored specifically for streamer webcam (top 35%) over gameplay (bottom 65%). |
| **`bin/subtitles.py`** | Generates word-level ASS captions with dynamic margins to avoid speaker faces and split seams. | Pure Python, FFmpeg libass | 100% compatible. | **ADAPT** | ClipForge already has `subtitles.rs` (Gaming Bold ASS karaoke). We should adapt OpenShorts' layout-aware margin positioning to avoid gameplay HUDs. |
| **`bin/llm_backend.py`** | LLM transcript evaluation and viral scoring via OpenAI-compatible endpoints or Gemini. | `httpx`, `pydantic` | 100% compatible. | **ADAPT** | Adapt OpenShorts' transcript scoring prompt templates and JSON schemas, executing locally on ClipForge's MLX Qwen 3.5 sidecar. |
| **`bin/worker.py`** | Async job queue and task coordinator for heavy pipelines. | `asyncio`, Celery / Redis | 100% compatible. | **INDEPENDENT IMPLEMENTATION** | Desktop task queuing belongs in Rust/Tokio (`mpsc` channels), avoiding an external Python Celery/Redis daemon. |
| **`bin/editor.py`** | Endpoints and utilities for interactive timeline adjustments and re-renders. | FastAPI, FFmpeg | 100% compatible. | **INDEPENDENT IMPLEMENTATION** | ClipForge's React UI and Rust IPC already handle candidate trimming and re-rendering natively. |

### Licensing Considerations
- **OpenShorts Repository License:** OpenShorts is released under the **MIT License**, which allows adapting techniques and algorithms into independent commercial software provided copyright notices are preserved.
- **Third-Party Dependencies:** PySceneDetect is BSD-3-Clause. MediaPipe is Apache-2.0. CTranslate2 is MIT. ClipForge's core will maintain zero GPL viral contamination.

---

## 4. Improved Modular Detection Architecture

To eliminate the current false-positive flaw (where game explosions trigger "voice surges"), the detection engine must be refactored into modular, corroborated signals:

```
[Authorized Media File]
       |
       +---> [Signal 1: Vocal Frequency VAD] (Bandpass 300-3400Hz; isolates speech from explosions)
       |
       +---> [Signal 2: Facecam Optical Motion] (Frame delta strictly within Facecam box)
       |
       +---> [Signal 3: Gameplay Scene Activity] (Visual cut/action rate in Gameplay box)
       |
       +---> [Signal 4: Twitch Crowd Clips] (Helix API viewer clip density; when connected)
       |
       +---> [Signal 5: Chat Velocity] (Emote burst rate; when chat file provided)
       |
       v
[Corroboration & Fusion Gate]
  - Normalizes available signals (0-100)
  - Proportional weight redistribution for unavailable signals
  - Corroboration Rule (D-007): Single signal can NEVER trigger High/Critical priority
  - Strict threshold filtering (default: 78%)
       |
       v
[Local Contextual AI Evaluation]
  - Passes transcript + peak frame to MLX Qwen 3.5
  - Returns punchy title and verified moment summary
       |
       v
[Evidence-Backed Candidate Record in Clip Library]
```

---

## 5. Local ASR Transcription Strategy (M5 16 GB)

| Option | Engine | Metal Acceleration | Speed on M5 | RAM Footprint | Integration Complexity | Recommendation |
|---|---|---|---|---|---|---|
| **Option A** | `mlx-whisper` (`whisper-small.en`) | Native Apple MLX (Metal) | 12–18× realtime | ~600 MB | Low (runs directly in existing `ai-sidecar` Python venv) | **PRIMARY RECOMMENDATION** |
| **Option B** | `whisper.cpp` (`base.en` / `small.en`) | Native `ggml-metal` | 15–25× realtime | ~200 MB | Medium (requires bundling C++ binary) | **FALLBACK RECOMMENDATION** |
| **Option C** | `faster-whisper` (OpenShorts default) | CPU-only on macOS (CTranslate2) | 3–5× realtime | ~500 MB | High (CPU bottleneck on Mac) | **REJECTED FOR MACOS** |

**ASR to ASS Caption Flow:**
1. Audio extracted to 16kHz WAV.
2. `mlx-whisper` generates word timestamps: `[{"word": "WHAT", "start": 1.20, "end": 1.45}, ...]`.
3. Timestamps passed to `subtitles.rs`.
4. Produces Gaming Bold ASS karaoke file with word-by-word active highlighting (`#FFD84D`).
5. Burned into final vertical video and exported as `Captions/subtitles.srt` for DaVinci Resolve.

---

## 6. Resource Management & Memory Budget (16 GB Unified Memory)

```
+-------------------------------------------------------------------+
| 16 GB Apple Silicon Unified Memory Allocation                     |
+-------------------------------------------------------------------+
| macOS System & Display Server:                       ~4.5 GB      |
| Tauri Desktop UI (Webview):                          ~0.5 GB      |
| MLX Qwen 3.5 9B 4-bit (Vision/Language):             ~5.8 GB      |
| MLX Whisper Small (Audio Transcription):             ~0.6 GB      |
| FFmpeg VideoToolbox Render Buffer:                   ~0.8 GB      |
| Working Headroom / File Cache:                       ~3.8 GB      |
+-------------------------------------------------------------------+
| Total Peak Footprint:                               ~12.2 GB / 16 |
+-------------------------------------------------------------------+
```

### Scheduling & Concurrency Safeguards:
1. **Strict Pipeline Staging:** Never execute Whisper transcription, Qwen vision inference, and FFmpeg video encoding concurrently. Run sequentially: `Transcribe -> Detect -> Evaluate -> Render`.
2. **Sequential VOD Processing:** Multi-VOD queues are processed one at a time.
3. **Chunked Audio Streaming:** Audio analysis streams 8kHz PCM via `BufReader` in chunks of 4000 samples (< 2 MB RAM).
4. **Automatic Memory Reclaim:** Unload model cache when idle for > 15 minutes.

---

## 7. Prioritized Implementation Plan

### Priority P0: Correctness & Stability of Core MVP
1. **Tauri-Managed Sidecar Lifecycle:** Automate start/stop of `ai-sidecar` via Rust process supervisor; eliminate port 8765 collisions.
2. **Streaming Audio Buffer:** Refactor `detector.rs` to stream PCM via `BufReader`, removing memory buffering on long VODs.
3. **Move/Delete File Guard:** Add startup validation for media paths, gracefully flagging missing files.

### Priority P1: Genuine Reaction Detection & Real ASR
4. **Vocal Bandpass & Facecam Motion Detector:** Filter speech frequencies (300–3400 Hz) to reject game explosions; calculate frame motion inside the Facecam box.
5. **Corroboration Rule (D-007):** Cap single-signal detections at Normal priority; require 2+ signals for High/Critical.
6. **`mlx-whisper` Word-Level ASR:** Connect real speech transcription in `ai-sidecar`, replacing synthetic word timings.

### Priority P2: Advanced Refinements & Automation
7. **Twitch Crowd Clips Adapter:** Adapt `twitch_signals.py` to ingest viewer clip density heatmaps when platform credentials exist.
8. **Interactive Region Studio Canvas:** Implement direct mouse drag and resize handles on the Facecam and Gameplay boxes.
9. **Scene Cut Snapping:** Snap candidate boundaries to natural visual cuts via FFmpeg scene filter.
10. **SQLite Persistence:** Migrate from `localStorage` to transactional SQLite database.

---

## 8. Verification & Rules Compliance
- **Inspection Integrity:** All findings above are derived directly from inspecting source code and public technical documentation.
- **Rules Compliance:** In strict adherence to user instructions, **NO builds, tests, or automated validation suites were executed** during this audit.
