# 07 - File Structure Map (updated 2026-11-28 - Session 5)

> Current private build • 2026-12-19 • ClipForge 0.7.4 for Apple Silicon. See [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

```
ClipForge/
  AGENTS.md                     first file every AI agent reads; rules + current state block
  README.md                     human overview + status table + quick start
  .gitignore                    excludes media, models, sqlite, .env, build output
  CHECKLIST/                    living documentation (index in CHECKLIST/README.md), files 00-12
  spec/                         product specification and golden vectors
    MASTER_PROMPT_v2.0.md         product specification of record
    golden/                       scoring/naming/caption golden vectors
  spikes/python/                reference implementations (Linux-sandbox verified)
    clipforge_ref/                scoring, naming, ass_karaoke, compose, fcpxml, package
  ai-sidecar/                   local MLX Python AI service
    server.py                     FastAPI endpoints: health, generation, ASR, reaction evaluation, facecam motion
    live_capture.py               live stream resolution, HLS capture, 5fps preview stream, ASS caption rendering
    smart_capture.py              5-minute overlapping window capture/VOD chunking, transcript-led Qwen moment selection, checkpoint recovery
    .venv/                        Python virtual environment with mlx_vlm, fastapi, uvicorn
  desktop/                      Tauri 2 + React 19 desktop application
    PROJECT_STATE.md             exact MVP state and verification status
    package.json                 dependencies: @tauri-apps/api, @tauri-apps/plugin-dialog, @tauri-apps/plugin-opener, React 19
    src/
      App.tsx                    main application (Dashboard, Stream Monitor, Region Studio, Clip Library, Settings)
      LiveCapture.tsx            live stream & recorded link capture/framing/caption preset UI (/smart + /live/preview)
      clipforge.ts               contracts, types, URL parsers, formatters
      App.css                    dark ClipForge creator theme styling
    src-tauri/                   Tauri Rust desktop backend
      Cargo.toml                 tauri, tauri-plugin-dialog, tauri-plugin-opener, serde, serde_json
      tauri.conf.json            Tauri window and bundle configuration
      capabilities/
        default.json             window permissions: core:default, opener:default, dialog:default
      src/
        lib.rs                   Tauri builder, plugin setup, command handlers
        db.rs                    SQLite workspace persistence and detection-settings storage
        main.rs                  Tauri application entry point
        models.rs                IPC data structures (metadata, regions, candidates, render requests)
        system.rs                system diagnostics (FFmpeg, FFprobe, sidecar, storage root)
        storage.rs               streamer folder creator and collision-safe naming
        metadata.rs              FFprobe native media inspection
        frame.rs                 native frame extraction (base64 Data URLs)
        detector.rs              8kHz PCM streaming audio volume surge detection & scoring
        subtitles.rs             Gaming Bold animated ASS karaoke subtitle generator & SRT
        fcpxml.rs                DaVinci Resolve Free 21.1 timeline.fcpxml generator
        render.rs                1080x1920 vertical video compositor & DaVinci package export
```
