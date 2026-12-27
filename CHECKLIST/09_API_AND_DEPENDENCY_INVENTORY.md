# 09 - API and Dependency Inventory (updated 2026-11-28 - Session 5)

> Current private build • 2026-12-19 • ClipForge 0.7.4 for Apple Silicon. See [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.


## Expected System Tools (runtime verification pending)
| Tool | Path | Version | Capabilities |
|---|---|---|---|
| FFmpeg | discovered at runtime | unverified | libass/VideoToolbox/libx264 support required for all render paths |
| FFprobe | discovered at runtime | unverified | JSON stream/format inspection |
| Python | sidecar `.venv` or `/opt/homebrew/bin/python3` | unverified | Runs FastAPI sidecar |
| DaVinci Resolve Free | user installation | unverified | FCPXML 1.8 timeline import target |

## Desktop Application Dependencies (`desktop/`)
| Dependency | Version | Type | Purpose |
|---|---|---|---|
| `tauri` | `^2` | Rust | Desktop shell, window management, event IPC |
| `tauri-plugin-dialog` | `2.8.4` | Rust | Native macOS file dialog picker |
| `tauri-plugin-opener` | `^2` | Rust | System opener |
| `serde` / `serde_json` | `1.0` | Rust | JSON serialization for IPC and FFprobe |
| `@tauri-apps/api` | `^2` | Frontend | Tauri IPC invoke client |
| `@tauri-apps/plugin-dialog` | `^2.8.4` | Frontend | Native dialog bindings (`open`) |
| `@tauri-apps/plugin-opener` | `^2` | Frontend | Open file/url bindings |
| `react` / `react-dom` | `^19.1.0` | Frontend | React 19 UI library |
| `vite` | `^8.0.16` | Frontend | Frontend bundler |
| `typescript` | `~6.0.3` | Frontend | TypeScript type checking |

## Local AI Sidecar (`ai-sidecar/`)
| Component | Version | Purpose |
|---|---|---|
| `fastapi` | required in `.venv` | Local REST server on `127.0.0.1:8765` by default |
| `uvicorn` | required in `.venv` | ASGI web server |
| `mlx` / `mlx_vlm` | required in `.venv` | Apple Silicon hardware-accelerated model inference |
| Model: `mlx-community/Qwen3.5-9B-4bit` | user-provided local model | Multimodal reaction evaluation and title generation |

## External APIs (Planned for Future Milestones)
- YouTube Data API v3 (OAuth credentials in macOS Keychain)
- Twitch Helix API (OAuth user access token in macOS Keychain)
- Note: Current MVP strictly relies on compliant native local media import; zero unauthorized scraping or direct downloading.
