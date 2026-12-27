# 05 - Known Issues, Limitations, Risks

> Current private build • 2026-12-19 • ClipForge 0.7.4 for Apple Silicon. See [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

Status: Open / Mitigated / Accepted. "Verified" means observed in a test; everything else is a risk.

| ID | Type | Item | Status |
|---|---|---|---|
| KI-001 | Gap | Core desktop product code | **Mitigated**: Rust desktop backend services, React 19 UI, and Python sidecar now implemented |
| KI-002 | Unverified | Qwen3.5-9B 4-bit on M5 16 GB: memory, latency, vision, thinking control | Open (MLX model cached on Mac, server.py ready) |
| KI-003 | Unverified | Resolve 21.1 Free import of generated FCPXML | Open (manual Resolve import pending user test) |
| KI-004 | Platform/legal | No official live-video API; MVP uses compliant authorized local media import | Accepted (MVP boundary) |
| KI-005 | Design limit | 35/65 layout shows ~49% of a 16:9 gameplay crop's width | Mitigated by aspect-correct cover cropping |
| KI-006 | Quality | Webcam crop 354x220 -> 1080x672 is ~3.05x upscale from a 720p source | Open (D-011) |
| KI-007 | Limitation | Line wrapping uses character counts, not glyph metrics | Open |
| KI-008 | Visual | "BRO," / "WHAT" gap looks tight with outline 10 | Open (tune on device) |
| KI-009 | API | Twitch/YouTube official metadata credentials | Open (future official API integration) |
| KI-010 | Platform | Resolve 21.1 free: Python scripting/MCP are Studio-only; ClipForge uses FCPXML 1.8 import | Accepted |
| KI-011 | Test limit | A/V sync test is synthetic; video resolution is one frame (33 ms) | Accepted |
| KI-012 | Licence | Distribution needs LGPL build (D-009) | Open |
| KI-013 | Environment | FFmpeg and FFprobe discovery exists, but availability/codec support is unverified | Open (manual verification required) |
| KI-014 | Licence | Poppins font licensing audit | Open |
| KI-015 | Quality | Full offline Whisper speech-to-text integration | Open (planned next step; structured words currently used) |
| KI-016 | Security | Keychain storage for platform tokens | Open (planned for future API connectors) |
| KI-017 | Unverified | Resolve imports SRT and FCPXML; ASS used for direct burn-in | Accepted |
| KI-018 | Unverified | `h264_videotoolbox` command path implemented in `render.rs` | Open (runtime validation deferred) |
| KI-019 | Spec tension | Authorized local VOD import workflow strictly enforced | Mitigated |
| KI-020 | Naming | Two sanitised names differing only by case collide on APFS | Mitigated (handled in `storage.rs`) |
| KI-021 | MVP limitation | Desktop link/media state had no native path | **Mitigated**: Native dialog plugin returns persistent filesystem paths, inspected by FFprobe |
| KI-022 | Verification | Desktop code unverified: builds and tests deferred per user instructions | Open (manual testing to be performed by user) |
| KI-023 | Semantics | `evidenceCoverage` is detector-weight availability, not temporal source coverage | Open (rename or add a true temporal metric before making coverage claims) |
| KI-024 | Integration | YouTube/Twitch connectors are safe placeholders only; no credentials, official API calls, or chat ingestion are implemented | Accepted (MVP boundary) |
| KI-025 | Packaging | Sidecar discovery supports source checkouts via `CLIPFORGE_SIDECAR_DIR`; packaged-app layout has not been verified | Open |
| KI-026 | Verification | Session 6 local-video intake, best-moment sensitivity, source `Clip/` folders, 16:9 render, and horizontal FCPXML paths are code-only changes pending manual test | Open |
| KI-027 | Product boundary | A pasted YouTube/Twitch URL cannot supply media by itself; official APIs do not authorize arbitrary VOD downloading | Accepted (requires authorized local file or future official owned-content integration) |
| KI-028 | Verification | YouTube/Twitch VOD, clip, and live-channel URL parsing added in Session 7 | Open (parser and source-to-local-file workflow need manual macOS validation) |

## Fixed / Mitigated in Session 3
- Native media import now utilizes `@tauri-apps/plugin-dialog` to retrieve actual filesystem paths.
- Streamer folder structure (`Candidates`, `Exports`, `DaVinci`, `Metadata`) is created on disk.
- Video metadata is inspected using native `ffprobe`.
- Frame preview is rendered in Region Studio using native `ffmpeg` base64 extraction.
- Reaction detection pipeline is implemented using streaming 8kHz PCM audio analysis.
- 1080x1920 vertical composition and DaVinci Resolve Free 21.1 FCPXML package generator are implemented.


### 2026-11-30 auth follow-up
Brave browser-data access was denied by macOS during CLI verification. App now offers an opt-in native profile chooser and actionable errors. Authenticated live capture must be checked after user grants intended access. Do not report this as a resolved YouTube platform block. Rate-limit responses now trigger a ten-minute local pause.


2026-11-30 update: Real public YouTube live preview, pointer framing, selected-region recording, segment import and automatic analysis now verified on c98FeFzkdJ0. FFmpeg certificate bundle configuration was a separate blocker from browser permissions and is fixed. See 08_TEST_RESULTS.md. Current 92% threshold produced no automatic moments in the 90-second check; use a lower threshold or manual range as desired.

2026-12-01 update: Single-master audio/video capture and 1080x1920 captioned section output verified on LmDAg8-IqUU (two sections). Separate-input isync approach was rejected. Captions are serialized locally and may queue when multiple streams run. Streamer start offsets in source content cannot be inferred solely from packet timestamps; listening/lip-sync and long-duration drift remain unverified. Older low-resolution recordings are not restored to native HD by this update. Previous duplicate raw files are preserved; use *_captioned.mp4 for the finished subtitle version.

2026-12-02 update: `LiveCapture.tsx` now targets the `/smart` 5-minute transcript-led pipeline (`ai-sidecar/smart_capture.py`) for both `live` and `video` URLs, while `/live/preview` remains on `live_capture.py`. Checkpoint recovery (`progress.json`), final-window partial-tail handling, silent-clip export fallback, and `yt-dlp` error surfacing were completed on 2026-12-02 and require end-to-end manual runtime verification on live/recorded links. Finished `/smart` highlights are saved in `~/Clips/<YYYY-MM-DD>/<Creator--id>/` and listed in the Dashboard session cards, not automatically imported into Clip Library's SQLite `candidates` table.

2026-12-03: Smart highlight selection remains probabilistic; timestamp checks do not replace perceptual lip-sync review. Twitch VODs are implemented through yt-dlp but have not been exercised with an authorized Twitch recording in this session. Unsupported/restricted links remain actionable errors. Silence retains footage for manual review. Legacy jobs interrupted precisely between cleanup and cursor saving may still require manual review; new commits now save the next cursor and versioned context before cleanup.

## 2026-12-03 upgrade limitations
Real network-outage testing, prolonged multi-source soak, GUI click-through, Twitch and human highlight/lip-sync evaluation remain unverified. New analysis took 129s vs 13s selector-only on one five-minute sample. Review windows consume retained storage. Missing highlights require available review footage; discarded footage cannot be recovered. No live chat, semantic vision, DVR backfill, automatic zoom/transitions or full subtitle/crop correction editor. See report 14 for exact scope.

## 2026-12-10 — grounded reviewer limits

Transcript-grounded review can miss silent/visual highlights and inherits ASR errors. Calibration covers two real weak candidates and three synthetic cases, plus one full synthetic orchestration check; general precision/recall is unmeasured. Grounded review is configurable in Quality Control. No Qwen weight change; no human-reviewed training corpus yet. See 19_AI_QUALITY.md.

## 2026-12-12 — output availability and selection

Moved/deleted files are now detected in the library; history is preserved and missing footage requires a fresh source import. Strict transcript-only review is experimental and off by default after rejecting every reviewed candidate in a real full recording. Existing score/event-boundary checks remain. Downloader stderr pipe blockage is prevented; a prior stalled network test's root cause was not conclusively identified. General highlight precision/recall, Twitch access and sustained multi-source reliability remain unmeasured. See 22_EXPORT_RECOVERY.md.
