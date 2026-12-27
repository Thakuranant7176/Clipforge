# 04 - Technical Decisions

> Current private build • 2026-12-19 • ClipForge 0.7.4 for Apple Silicon. See [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

Status: **Accepted** (consistent with spec or low-risk) - **Provisional** (needs Mac verification) - **Needs owner approval** (departs from / adds to spec).
Evidence labelled `[web 2026-11-17]` came from web research in session 1 and is second-hand; `[test]` = run in session 1 (08).

| ID | Decision | Status |
|---|---|---|
| D-001 | Tauri 2 + React/TS/Vite UI, Rust/Tokio core, SQLite, FFmpeg (spec 3) | Accepted (owner-specified) |
| D-002 | Python reference implementations + golden vectors as the bridge to Rust | Accepted |
| D-003 | Qwen3.5-9B 4-bit via MLX (`mlx-vlm`) in a sidecar behind one Rust priority queue | Provisional |
| D-004 | whisper.cpp-class ASR, word timestamps + VAD + alignment fallback | Provisional |
| D-005 | Captions = one ASS event per word state (not `\k` karaoke) | Implemented; runtime verification deferred |
| D-006 | Cover-crop or fit-blurred gameplay from an explicit region; separate pre-cropped region media for editing | Implemented; runtime verification deferred |
| D-007 | Corroboration rule: "high" priority needs >= 2 independent signals >= 50 | **Needs owner approval** |
| D-008 | FCPXML 1.8 baseline, plain `.fcpxml`, `asset@src`, version configurable | Provisional (unverified in Resolve) |
| D-009 | Encoders: libx264 in dev, `h264_videotoolbox` for shipped macOS builds; ship LGPL-only FFmpeg | Provisional |
| D-010 | Capture behind an adapter; first-run rights acknowledgement; never touch restricted streams | **Needs owner approval** |
| D-011 | Buffer stores best source variant stream-copied; analysis uses a separate low-res tap | **Needs owner approval** (deviates from spec 6) |
| D-012 | FFmpeg filter values escaped for both parser levels, argv lists only (no shell) | Implemented; runtime verification deferred |
| D-013 | Gaming Bold defaults are code-configured and need visual review on target content | Provisional |
| D-014 | ASR timing sanitising and caption overlap handling need runtime review | Provisional |
| D-015 | Link-first YouTube/Twitch intake is authorization-gated: URL parsing/official metadata may precede a user-selected local media file, but the client must not acquire media from the link | Accepted (owner-specified, implemented in unverified UI) |

## D-002 Reference spikes
Why: sandbox lacked cargo/network/macOS, but spec rules (weights, naming, caption timing, FFmpeg graph, FCPXML maths) can be
validated now. Golden vectors in `spec/golden/` make the Rust port testable against known-good output. Limits: the spikes are
not the product, were not run on macOS, and Rust may legitimately differ in float formatting (compare with tolerance).

## D-003 Inference runtime
Evidence [web]: Qwen3.5-9B released 2026-03-02, Apache-2.0, accepts text/image/video, 262k native context, hybrid gated linear-attention +
full-attention design with a vision encoder (official card as quoted by community cards; some community cards say "sparse MoE",
DataLearner says not MoE - **verify against the model's `config.json`**). `mlx-community/Qwen3.5-9B-4bit` exists (converted with
mlx-vlm 0.3.12; ~5.06 bits/weight on a sibling card) and `mlx-vlm` documents Qwen3.5 thinking controls (`--enable-thinking`,
`--thinking-budget`). One third-party article claims llama.cpp lacks multimodal support for this architecture - unverified and possibly stale.
Estimate (arithmetic, not measured): 9e9 x 5.06 bit / 8 ~= 5.7 GB of weights, plus vision encoder, KV/state, activations, ASR, 3 ffmpeg
captures, app and macOS on 16 GB: plausible but tight.
Why a sidecar: Rust has no first-class MLX binding; isolating the VLM keeps OOM/crash away from capture. Why one queue in Rust:
spec 3/4 (single instance, backpressure). **Thinking mode is on by default for Qwen3.5 -> must be disabled or tightly budgeted** or
latency per candidate will be unusable. Fallbacks if verification fails: Qwen3.5-4B 4-bit, text-only evaluation with frame captions
from a smaller VLM, or llama.cpp (only after verifying vision support).

## D-004 ASR
whisper.cpp: MIT, Metal + Core ML on Apple Silicon, portable to Windows/Linux (matches spec 2), word-level timing via `-ml 1` /
token timestamps [web]. Alternatives: mlx-whisper (word timestamps reported unsupported in one tool's docs [web]), WhisperKit (Swift/Core ML),
Parakeet (fastest in one third-party benchmark but different model, language coverage). Whisper hallucinates on silence -> VAD mandatory.
Word timing accuracy is unmeasured; if poor, add forced alignment (spec 12 forbids passing sentence timing off as word timing).

## D-005 Caption method
ASS `\k` leaves a word highlighted after it is spoken; spec 12 requires it to return to the base colour. One Dialogue event per
word state, active word wrapped in `{\c&H4DD8FF&...}`, 108% -> 100% pop over 80 ms. Verified with libass pixel tests and visual inspection [test T-008].
Cost: N events per page (cheap). Risk: scaling one word reflows neighbours for 80 ms (not observed as objectionable, unmeasured on a phone).

## D-006 Composition
`cover_crop` takes the largest region of the user's crop rect with the target aspect: no distortion, no bars (spec 11 "do not simply
center-crop the landscape source": the *user's* webcam/gameplay rects drive it). Separate `webcam.mov`/`gameplay.mov`/`audio.wav`
make the DaVinci timeline genuinely editable (spec 14) and keep geometry maths trivial (only a Y position per layer).
Layout consequence: KI-005, KI-006. Proposed (not built): blurred-background "fit" mode for gameplay, user-selectable.

## D-007 Corroboration rule (NEW - owner please approve)
Spec 7E: a lone chat or sound spike must not yield a high-priority candidate. Implemented as: a score >= high threshold is only "high"
if at least 2 available signals are >= 50; otherwise it is capped to "normal" and `priority_cap_reason` records why (also when only one signal
is available at all). The score itself is untouched. Floor 50 and count 2 are my numbers. Reject or tune freely.

## D-008 FCPXML
Resolve 21 notes support for importing/exporting FCP 12 FCPXML [web: Blackmagic readme]; community guidance says use <= 1.9 as plain `.fcpxml`
because 1.10+ exports are `.fcpxmld` bundles [web, secondary]. 1.8 + `asset@src` is the conservative baseline. UNVERIFIED: Resolve acceptance,
`adjust-transform` position units (assumed % of frame height), audio-only `asset-clip` on lane -1. Test with `demo_package.py`, then fix.
Resolve 21.1 moved Python scripting to Studio and the new MCP server is Studio-only [web], so no automation is attempted (spec 14 agrees).

## D-009 FFmpeg licensing / encoders
The sandbox FFmpeg is `--enable-gpl` with libx264: fine for dev, but redistributing a GPL FFmpeg obliges GPL-compatible distribution.
For a commercial product, ship an LGPL-only FFmpeg build with libass and use VideoToolbox (`h264_videotoolbox`; command exists in spike, never run on a Mac).
General knowledge - verify with counsel/FFmpeg legal checklist before release. Quality/size of VideoToolbox output vs x264 CRF 18 untested.

## D-010 Capture and rights
No first-party Twitch/YouTube API provides third-party live video. Capture needs unofficial resolvers (Streamlink/yt-dlp class), which can break and
may conflict with platform terms; clipping and reposting another creator's stream is also a copyright matter regardless of tool [web, secondary sources;
read the current Twitch ToS/Developer Agreement yourself]. Spec 5 requires official interfaces only and no bypassing. Proposal: isolate capture behind
`CaptureSource`; require a first-run acknowledgement that the user owns or has permission for streams they monitor; refuse subscriber-only/DRM/restricted
streams; keep "no auto-publish". Consider supporting official paths (own channel VODs/clips, partner programs) as the commercial-safe mode. This is a
product/legal risk decision for the owner, not something engineering can remove.

## D-011 Buffer quality (proposal)
Spec 6 monitors at 720p/30 ~2.5-3 Mbps. Rendering the webcam crop from that source upscales it ~3x (KI-006). Stream-copying the best variant
into the ring costs little CPU; disk ~ source bitrate x 120 s (~90 MB per stream at 6 Mbps) fits the 1 GB cap. Analysis then uses a separate cheap tap.

## D-012 / D-014 Bugs that became rules
`ass=` paths with `:` broke single-quoting; ffmpeg parses filtergraphs in two levels, so escape both and never build shell strings (T-004).
ASR can emit tied/overlapping word starts; caption events must never overlap (T-007, property test with 300 random sequences).

## D-013 Caption defaults
Measured on a 1080x1920 render: size 92 gave a caption 42% of frame width (too small for Shorts); 130 gives ~59% (638 px) with margins respected (T-008).
Font: Poppins Bold in tests (OFL presumed - verify, KI-014). Final font choice is open.

## D-015 Link-first authorization boundary
The desktop MVP accepts YouTube/Twitch video, clip, and live-channel URLs as source identifiers. It validates and
canonicalizes the platform URL, then requires the user to select a local media file they are authorized to process.
It intentionally does not scrape pages, resolve hidden playback streams, download video from a link, record a live
stream, or bypass access controls. The current native Tauri dialog records a user-selected local file association;
Rust then inspects and processes that local path. A public URL alone does not grant media access.


## D-016 Tauri Native Dialog Plugin for Media Ingestion
Replaced HTML file input with Tauri's `@tauri-apps/plugin-dialog` (`tauri_plugin_dialog = "2.8.4"`). This returns true native filesystem paths (`/Users/.../video.mp4`), enabling native FFmpeg/FFprobe operations and persistent media references across sessions.

## D-017 Pure-Rust 8kHz Streaming PCM Reaction Analysis
To analyze audio volume energy without writing multi-gigabyte temporary WAV files to disk, FFmpeg streams 8kHz 16-bit mono signed PCM (`-ac 1 -ar 8000 -f s16le -`) to Rust via stdout. The Rust detector calculates windowed RMS and dBFS loudness across 0.5s windows at 50-100x realtime, clustering volume surges (+2.2x to 5x above baseline) into reaction candidates.

## D-018 macOS VideoToolbox Hardware Encoding with libx264 Fallback
Vertical video composition renders to 1080x1920 using `-c:v h264_videotoolbox -b:v 12M` for fast hardware encoding on Apple Silicon. If VideoToolbox is unavailable, it automatically falls back to `-c:v libx264 -preset medium -crf 19`.

## D-019 Proportional Weight Redistribution for Unavailable Signals
When media is analyzed without external chat logs, the chat signal weight (default 25%) is redistributed proportionally among available signals (Voice 30, Facial 25, Gameplay 20), ensuring that missing chat data does not artificially penalize genuine reaction moments.

## D-020 Base64 Frame Extraction for Region Studio
Rust extracts representative video frames directly into base64 Data URLs (`data:image/jpeg;base64,...`), allowing the frontend Region Studio canvas to display the real source frame immediately without intermediate file management or cache invalidation issues.

## D-021 Evidence Availability Is Not Temporal Coverage
`evidenceCoverage` currently indicates how much configured detector weight was actually available for a candidate. It must not be represented as a fraction of media duration analyzed until a separate temporal-coverage metric is implemented. Status: **Accepted**, runtime validation deferred.

## D-022 Source-Scoped Clip Storage and Two Output Layouts
Every rendered result belongs under `<storage root>/Clip/<source-label>-<source-id>/`, not a shared flat export directory. The current layouts are vertical 9:16 (facecam top, gameplay bottom) and horizontal 16:9 (facecam left, gameplay right). Both use explicit crops, source-local packages, and matching FCPXML geometry. Status: **Accepted** (owner-requested; runtime verification deferred).

## D-023 Recorded-Video Best-Moment Sensitivity
The user can choose a per-source mode: `best-moments` uses a lower measured vocal-peak ratio, lower dB delta, and wider before/after context than `streamer-reactions`. This is a local ranking/sensitivity adjustment, not an assertion that the AI semantically understands every moment. Status: **Accepted** (owner-requested; needs real-content tuning).

## D-024 Live Link Intake with User-Provided Local Media
Accept YouTube video and live-channel URLs, and Twitch VOD, clip, and channel URLs as source references. A live-channel URL does not start capture. The user downloads a video they are allowed to use and imports the local file before analysis. This enables a link-associated workflow while keeping media processing on local files. Status: **Accepted** (owner-confirmed 2026-11-29; parser and workflow copy updated, manual validation pending).


## 2026-11-30 — Live capture, selected areas and animated captions

Owner explicitly requested direct capture of permitted live links, saved facecam/gameplay areas, and animated captions, superseding the local-file-only intake decision.

Implemented YouTube/Twitch live resolution through yt-dlp/Streamlink and FFmpeg recording in approximately 60-second closed MP4 segments. Finished sections enter the existing detection queue. UI has start/stop, live preview, normalized facecam/gameplay controls and named local streamer presets. With area capture enabled, only the selected regions are recorded in a vertical top/bottom composition. Exports retain word highlighting and pop animation. Sessions stop at 2 hours, 10 GB or low disk space. Quit requests stop all captures before closing the managed sidecar.

Verification: TypeScript/Vite/Rust packaging passed. Installed UI starts and reaches Connected. A local sample passed through the actual segment/crop encoder and produced a closed playable section. The first supplied YouTube stream became post_live during work. Subsequent access to the second URL returned HTTP 429 and a sign-in/bot challenge. Successful real live recording, cross-segment highlight continuity and Twitch capture remain unverified. Restricted streams are reported as unavailable.


## 2026-11-30 — Live preview/recording repair
Owner reported live links and facecam/gameplay preview still failing. Reproduced on supplied c98FeFzkdJ0 URL: URL resolution succeeded, FFmpeg failed with TLS certificate verification. System OpenSSL verified the Google video certificate successfully. Passing ca_file alone did not fix nested HLS requests; setting SSL_CERT_FILE to the installed certifi bundle on FFmpeg subprocesses produced a decoded live frame. TLS verification stays enabled. Resolver now prefers FFmpeg-playable HLS formats.
Preview areas automatically opens framing. Added time-bounded 5fps muted multipart live preview, draw/move/resize pointer controls, existing precise sliders and saved presets. Keep URL visible during recording, clean up preview processes on close/quit, and show specific offline/TLS/network errors.


## 2026-11-30 — Owner-approved session archive layout
Main output folder is the owner-selected ~/Clips (screenshot confirmed /Users/thakuranant/Clips). New captures allocate <main>/<local capture-start YYYY-MM-DD>/<channel name--identity>/ once. Metadata lookup supplies YouTube channel/Twitch channel identity; optional creator display-name override is available before Start. Stable identity suffix avoids same-name collisions. Raw segments and editable packages are isolated under .sessions/<session UUID>; published MP4s go directly in the channel folder with session-prefixed collision-safe filenames. Archive metadata travels on every chunk and is persisted per source in SQLite, so late renders and midnight crossings use the original folder, even after storage settings change. New local-file exports allocate using source intake date and selected creator/source label, then persist that destination. Existing exports are not relocated.
Removed the two-hour and 10 GB capture caps to support long streams; low-disk shutdown (2 GB free) and connection/end/user-stop behavior remain. No guaranteed multi-day network continuity or automatic reconnect is claimed.

## 2026-12-01 — Capture convenience scope
Accepted under owner's request to add useful features: selectable section length, storage/status visibility, finished-file shortcuts and caption retry. No automatic deletion or publication added. Current session options remain isolated per stream; finished files remain in the start-date creator folder.

## 2026-12-03 — Approved through upgrade request
Reuse the existing Qwen instance and SQLite workspace; one AI worker; up to three capture sources with six pending windows by default. Manual review defaults on. Real chat/emotion data is unavailable; never fabricate it. Retry generations have explicit gaps and cannot be concatenated into a supposedly continuous event. Repeated source imports share a dataset split. No model training. Details: 14_DETECTION_UPGRADE_REPORT.md.
