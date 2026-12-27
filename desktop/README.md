# ClipForge desktop MVP

This is the Tauri 2 + React + TypeScript desktop shell for ClipForge. It is a local-first **MVP foundation**, not a completed media-processing application.

## What is implemented in the UI

- Link-first intake for up to three YouTube or Twitch video, clip, or live-channel URLs. The user imports a downloaded local video before analysis.
- Platform detection, canonical URL/video-ID parsing, malformed-link validation, and duplicate detection.
- Source cards with safe metadata-connector placeholders. No connector makes network calls yet.
- An authorized-media handoff: the user picks a local video file and the UI associates its name, type, size, and selection time with a source link.
- Local planning models for streamer profiles, normalized facecam/gameplay regions, jobs, candidates, an editable threshold (default `78`), `High` priority, and editable signal weights.
- A Region Studio foundation, review/export-planning UI, and localStorage persistence for UI state.
- The existing manual Qwen sidecar health/text-prompt UI is retained.

## Hard boundaries

- A pasted link is **not** permission to download media.
- No scraping, hidden playback-URL extraction, DRM/access-control circumvention, capture, automatic publishing, or credential storage is implemented.
- Selecting a file records an authorized handoff in the UI; the app does not yet retain a native file handle or process the media.
- Metadata connectors, Rust IPC, SQLite, processor jobs, detection, rendering, captions, FCPXML, and folder creation are not implemented.

## Run later

The owner requested no commands be run during this implementation. When ready to check it locally, run from this directory:

```bash
pnpm install --frozen-lockfile
pnpm tauri dev
```

For the non-launch checks after that:

```bash
pnpm build
cargo check --manifest-path src-tauri/Cargo.toml
```

`pnpm tauri dev` needs the normal Tauri macOS prerequisites documented in the repository root. The optional Qwen connection card expects the separately started local sidecar at `http://127.0.0.1:8765`.

## Key files

- `src/clipforge.ts` — domain types, URL parser, safe connector contracts, and state helpers.
- `src/App.tsx` — UI views and local state transitions.
- `src/App.css` — dark ClipForge interface styling.
- `PROJECT_STATE.md` — explicit MVP handoff and next implementation order.
