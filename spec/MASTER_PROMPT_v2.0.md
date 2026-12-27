# ClipForge — Master Product Specification v2.0

## Product

ClipForge is a local-first macOS desktop application for monitoring up to three permitted Twitch or YouTube Live streams, identifying potentially entertaining moments, presenting timestamped candidates for human review, and rendering selected clips as vertical Shorts/Reels. It must not publish automatically.

## Target hardware and platforms

Initial target: Apple Silicon macOS, validated first on an M5 MacBook Pro with 16 GB unified memory. DaVinci target: Resolve Free 21.1. Design module boundaries so Windows/Linux support can be added later. Initial supported input platforms: Twitch and YouTube Live, subject to their current authentication, API, capture, quota and terms restrictions.

## Required architecture

- Desktop: Tauri 2, React, TypeScript, Vite.
- Core: Rust, Tokio, SQLite with migrations.
- Media: FFmpeg/FFprobe.
- Local reasoning and selected-frame vision: Qwen3.5-9B, using a verified Apple Silicon-compatible quantized runtime. One shared model instance and bounded inference queue; do not run one model per stream.
- Speech: local Whisper-compatible transcription with word timing or a local alignment stage.
- All AI inference, transcription, signal fusion, caption creation and rendering must remain local. Free official APIs may be used for platform authentication, metadata and chat. Paid APIs must not be mandatory. Never upload stream content to cloud AI services.

## Workflow

Paste up to three stream URLs -> connect platform adapters -> capture audio/video -> monitor available chat -> maintain rolling buffers -> detect events -> evaluate promising events with local AI -> create timestamped candidates -> user reviews and trims -> user explicitly selects -> render and package -> save into that streamer's folder. Candidate detection is automatic; rendering requires explicit user approval.

## Detection defaults and controls

Default signal weights:
- Chat reactions: 25%.
- Speech context: 25%.
- Audio excitement: 20%.
- Visual reaction/change: 15%.
- Unexpectedness and payoff: 15%.

Default candidate threshold: 75/100. Default high-priority threshold: 90/100.

All five weights must be editable in a Detection Settings panel. The panel must expose numeric values, normalize active weights, allow saved profiles and restore defaults. Also expose candidate and high-priority thresholds. High-priority must remain greater than candidate threshold. Missing signals are not negative evidence; redistribute the unavailable signal's effective weight over available signals. Store a snapshot of the settings used with each candidate.

Corroboration is a configurable rule, not a hidden constant. Expose an enable/disable toggle, minimum number of independent signals and minimum individual signal score. The proposed default is at least two positive independent signals, each at least 50/100, for high-priority classification. Zero-weight signals must not count toward corroboration. Do not claim the score is a calibrated probability of virality.

## Capture and storage defaults

- Up to three streams.
- Monitoring target: 720p30, approximately 2.5–3 Mbps where source and encoder permit.
- Rolling buffer: 120 seconds per stream, approximately two-second segments.
- Aggregate rolling-buffer cap: 1 GB by default.
- No full-session recording by default.
- Candidate context: approximately 10 seconds pre-roll and 20 seconds post-roll; suggested clip duration 20–45 seconds; user-adjustable range 10–90 seconds.
- Pending candidates pin their source segments until rejected/deleted or rendered.
- Monitor disk, memory and queue pressure; degrade gracefully rather than silently dropping candidate media.

Chat is optional and permission-dependent. Video/audio/transcript detection must continue if chat is unavailable. Do not bypass DRM, access controls, subscriptions or platform restrictions. Treat republishing as requiring appropriate permission/licensing.

## Detection signals

Combine chat velocity/emote bursts relative to each stream's baseline; audio level/vocal excitement/laughter; transcript context; sampled visual changes/reactions; and narrative payoff. Do not run a large model continuously on every frame. Use cheap detectors continuously and invoke Qwen on promising event windows and selected frames. Deduplicate related overlapping events and preserve buildup/payoff context.

## Candidate review

Each candidate stores unique ID, streamer/session/source identifiers, timestamps, IN/OUT, duration, score, priority, category, transcript, available evidence, AI explanation, settings snapshot, review state and source-media references. UI must support preview, playback, timeline, IN/OUT adjustment, accept, reject, save for later and render selected. Filters include streamer, score, priority, category, date and review state.

## Video output

Default MP4, H.264, AAC, 1080x1920, 30 fps, 9:16. Webcam top and gameplay bottom. Default split 35/65; provide 30/70, 40/60 and custom layouts. Each streamer has a persistent editable webcam/gameplay crop profile. Provide gameplay `cover crop` and `fit with blurred background` modes. Do not silently create incorrect crops; allow manual selection and preview.

## Captions

Default style: Gaming Bold. Use accurate local transcription with word-level timestamps/alignment. Only the currently spoken word is highlighted in a configurable accent colour while other words retain their base style. Default base white, highlight yellow (#FFD84D), bold readable type, strong outline/shadow, subtle active-word pop/scale, maximum two lines by default and safe margins. Avoid constant excessive bouncing. Offer Gaming Bold, Clean Creator and Neon Gaming presets, editable font/size/base/highlight/outline/position/animation, manual transcript/timing correction, optional context-grounded hook, caption preview, burned-in and clean MP4, ASS, SRT and word-timing metadata. Never invent speech or attribute false words to a streamer.

## Streamer folder management

Default root: `~/Movies/ClipForge/Streamers/`; configurable in Settings. Create one persistent filesystem-safe folder per streamer, with session folders containing Candidates, Exports, DaVinci, Metadata and logs as applicable. Keep assets separated by streamer. Save source references, timestamps, transcript, detection evidence/settings, crop/caption/render settings and creation metadata. Never store credentials in these folders.

## DaVinci Resolve Free 21.1

ClipForge must render independently and must not require Resolve or Studio scripting. Create a DaVinci-ready package with editable FCPXML timeline, separate webcam/gameplay/audio assets, ASS/SRT, captioned and clean MP4, thumbnail, metadata and README. Test actual import in Resolve Free 21.1 before claiming compatibility. Provide manual import fallback. Do not disguise a flattened video as an editable timeline.

## Project engineering and handoff

Maintain root `AGENTS.md`, `README.md` and `CHECKLIST/` living documentation. Every future AI/human developer must read the handoff docs and inspect source before work. After meaningful changes update checklist, changelog, architecture/data flow, technical decisions, known issues, next steps, file map, test results, dependency/API inventory and setup docs. Mark complete only when implementation is verified. Never fabricate tests or integration success.

Build incrementally: foundation/documentation; desktop shell; local AI/model verification; one live source; chat/audio/video capture and rolling buffers; event scoring and candidate queue; review UI; rendering/captions; streamer file organization; Resolve export; multi-stream scale-up; packaging/security. Keep the project buildable and tested at each milestone.

## Security, licensing and commercial direction

Use Keychain for credentials, no hardcoded tokens, no mandatory paid services, no hidden telemetry and no automatic posting. Audit third-party licenses, fonts and FFmpeg build configuration before distribution. Commercial licensing remains undecided; do not invent a licence. Use synthetic/licensed media in tests.
