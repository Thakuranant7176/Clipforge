# 00 - Project Overview

> Current private build • 2026-12-19 • ClipForge 0.9.0 for Apple Silicon. See [studio checklist and tests](36_STUDIO.md), [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

> Previous private build (2026-12-16) · ClipForge 0.3.0, Apple Silicon. See CHECKLIST/27_PORTABLE_MAC.md for model selection, packaging, clip recovery and release limits. Earlier snapshots below are historical.


## What ClipForge is
A local-first desktop studio that monitors up to three streams (Twitch, YouTube), detects entertaining reaction moments with a multi-signal system (streamer voice intensity, facial expression, gameplay event, chat reaction), and produces timestamped **clip candidates**. The user reviews candidates, trims IN/OUT, then explicitly chooses which to render as professional 1080x1920 vertical videos: streamer webcam on top (35%), gameplay below (65%), animated "Gaming Bold" captions where the currently spoken word is highlighted (default `#FFD84D` / `#00FF66`). Each render also yields an editable DaVinci Resolve Free 21.1 package (`timeline.fcpxml`, separated webcam MOV, gameplay MOV, 48kHz audio WAV, and subtitles). The user publishes manually; the app never posts anything.

Workflow: paste URLs -> import authorized media -> configure regions in Region Studio -> detect reaction moments -> review in Clip Library -> render 9:16 vertical clip & DaVinci package -> open in Finder / DaVinci Resolve.

## Who it is for / purpose
Owner: Anant (single developer, creator) building a commercial product for clip creators. The goal is a real, reliable pipeline on a MacBook Pro (M5, 16 GB unified memory, 1 TB SSD) with **no paid or cloud AI**.

## Core features
- Up to 3 YouTube / Twitch video, clip, or live-channel source references, with local authorized media import before analysis
- Native media import via Tauri Dialog plugin with persistent filesystem paths and FFprobe metadata inspection
- Dedicated streamer folders under `~/Movies/ClipForge/Streamers/{StreamerName}/` (`Candidates/`, `Exports/`, `DaVinci/`, `Metadata/`)
- User-tunable Detection Settings (weights: Voice 30%, Facial 25%, Chat 25%, Gameplay 20%; default threshold 78%, Priority: High) with proportional redistribution for unavailable signals
- Region Studio with real video frame background and live 9:16 vertical layout preview
- Native Reaction Detection Engine: 8kHz PCM streaming audio analysis, volume surge detection, visual excitement analysis, and Qwen 3.5 AI clip titling
- Vertical video rendering: 1080x1920 aspect-correct cover cropping via FFmpeg with macOS VideoToolbox hardware acceleration
- Gaming Bold animated ASS karaoke captions with word-level highlight color transitions and SRT export
- DaVinci Resolve Free 21.1 export package: FCPXML timeline, isolated tracks, and step-by-step import README
- 1-click "Reveal in Finder" integration

## Technology
- Desktop: Tauri 2 + React 19 + TypeScript + Vite + Rust backend
- Native processing: FFmpeg 9.0.2 + FFprobe (installed via Homebrew with libass, VideoToolbox, and Neon)
- AI Sidecar: Python 3.12 + FastAPI + Uvicorn + MLX + MLX-VLM running `mlx-community/Qwen3.5-9B-4bit` locally on Apple Silicon

## Hardware target
Apple Silicon macOS (MacBook Pro M5, 16 GB unified memory, 1 TB SSD).

## Current development state (2026-11-20 - Session 3)
- Native media import, persistent file paths, and FFprobe inspection: **code implemented; unverified**.
- Streamer folder generation and collision-safe naming: **implemented**.
- Native video frame extraction and Region Studio display: **implemented**.
- Audio volume surge reaction detection and weighted scoring: **implemented**.
- MLX Qwen 3.5 sidecar integration (`/health`, `/generate`, `/evaluate_reaction`): **implemented**.
- Vertical 9:16 video compositor (1080x1920) with macOS VideoToolbox: **implemented**.
- Gaming Bold animated ASS karaoke captions: **implemented**.
- DaVinci Resolve Free 21.1 `timeline.fcpxml` export package: **implemented**.
- Review queue in Clip Library and Finder reveal: **implemented**.
- **Important working rule:** Automated validation, test suites, and build commands remain deferred per strict user instructions. Feature code is not evidence of working macOS/FFmpeg/MLX/Resolve integration.
