# 06 - Next Steps (exact, in priority order) — updated 2026-11-28 (Session 5)

> Current private build • 2026-12-19 • ClipForge 0.7.4 for Apple Silicon. See [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

> Previous private build (2026-12-16) · ClipForge 0.3.0, Apple Silicon. See CHECKLIST/27_PORTABLE_MAC.md for model selection, packaging, clip recovery and release limits. Earlier snapshots below are historical.

Current AI next step: collect real approve/reject and boundary-correction feedback, with separate training authorization. Zero reviewed training examples exist. Do not train/promote weights from the isolated calibration fixtures. See 19_AI_QUALITY.md.

The ClipForge MVP has code in place across the listed subsystems, but it is not
complete until the manual checks below pass. No runtime claim should be inferred
from this inventory:
- Rust backend: `lib.rs`, `db.rs`, `detector.rs`, `render.rs`, `metadata.rs`, `storage.rs`, `frame.rs`, `subtitles.rs`, `fcpxml.rs`, `system.rs`, `models.rs`
- React frontend: `App.tsx`, `App.css`, `clipforge.ts`
- Python AI sidecar: `server.py` with `/health`, `/generate`, `/transcribe`, `/evaluate_reaction`, `/analyze_facecam_motion`

The only remaining activity before real streamer VOD processing is focused **manual testing by the user.**

---

## IMMEDIATE: Manual Testing Checklist

The user explicitly instructed that NO automated tests or builds be run by the AI agent during development. The next step is manual verification by the user on the MacBook Pro M5.

### 1. Environment Startup

```bash
# Start the AI sidecar (auto-managed by Tauri, but can be started manually)
cd /path/to/ClipForge/ai-sidecar
source .venv/bin/activate
uvicorn server:app --host 127.0.0.1 --port 8765
```

Verify that `http://127.0.0.1:8765/health` returns `status: "ready"` with `mlx-community/Qwen3.5-9B-4bit`.

```bash
# Launch the Desktop Application
cd /path/to/ClipForge/desktop
pnpm tauri dev
```

### 2. Database Boot

- On first launch, verify that `~/Movies/ClipForge/clipforge.db` is created.
- Restart the application and verify that any previously added streamers/sources reappear (SQLite hydration).
- Confirm the System Status banner shows ✅ FFmpeg, ✅ FFprobe, ✅ AI Sidecar (once sidecar is running).

### 3. Streamer Profile + Storage

- In Settings, create a streamer profile (e.g. "Kai Cenat") and verify:
  - Folders created in `~/Movies/ClipForge/Streamers/KaiCenat/` with `Candidates/`, `Exports/`, `DaVinci/`, `Metadata/` subdirectories.
  - Profile reappears after app restart (SQLite persistence).
  - Duplicate name collisions are handled gracefully.

### 4. Media Import + Metadata

- In Stream Monitor, click **IMPORT MEDIA**. The native macOS file dialog opens.
- Select an MP4/MOV file. Verify:
  - FFprobe metadata appears (resolution, duration, codecs, fps).
  - The source card shows `MEDIA LINKED` status tag.
  - After restart, the source reappears with its file path and metadata.
- Move the file to a different location, restart the app, and verify:
  - The source card shows `MEDIA MISSING` status (red badge + warning box).
  - The file can be relinked by importing again.

### 5. Region Studio

- Navigate to **Region Studio** and select a source with linked media.
- Verify that a video frame is extracted and displayed on the canvas.
- Drag the **Facecam** (amber) region box and verify:
  - It moves with pointer events.
  - The coordinates badge (% readout) updates live.
  - The corner resize handle repositions the region.
- Do the same for the **Gameplay** (lime) region box.
- Verify the live 9:16 vertical composition preview updates to reflect new regions.
- Click **SAVE TO STREAMER PROFILE** and verify the region coordinates persist to the streamer profile.

### 6. Reaction Detection

- With a source imported and regions set, click **ANALYZE REACTIONS**.
- Verify that:
  - The sidecar is queried for facecam motion.
  - FFmpeg is used for gameplay scene cuts.
  - ZCR filtering removes sub-bass from voice signal.
  - D-007 corroboration rule applies (High/Critical candidates require ≥2 signals ≥60).
  - Candidates contain only measured available signals; unavailable visual/chat signals are not given invented values.
  - Confidence badges (High/Medium/Low) are shown based on evidence coverage.
  - Evidence chips indicate which signals contributed (Voice, Facecam, Gameplay).

### 7. IN/OUT Trim Controls

- In Clip Library, verify that each candidate card shows IN/OUT trim controls.
- Click `−` and `+` buttons to adjust IN and OUT points by ±1s.
- Verify the timecode readout updates immediately.
- Restart the app and verify trimmed bounds persist (SQLite `db_update_candidate_bounds`).

### 8. Render 9:16 Clip + Captions

- Approve a candidate in Clip Library. Click **RENDER 9:16 CLIP**.
- Verify:
  - FFmpeg compiles 1080x1920 vertical video (facecam top 35%, gameplay bottom 65%).
  - VideoToolbox hardware encoding is used (or libx264 fallback if VideoToolbox fails).
  - If mlx-whisper returns word timings, animated ASS karaoke captions are burned in; if it does not, no generated title is substituted as dialogue.
  - Try both cover and fit-blurred gameplay modes.
  - Output files appear in `~/Movies/ClipForge/Streamers/{Name}/Exports/`.
  - Clip thumbnail is displayed in the candidate card.

### 9. DaVinci Resolve Handoff

- Click **📁 REVEAL DAVINCI PACKAGE IN FINDER**.
- In the opened folder, verify:
  - `timeline.fcpxml` exists.
  - `Media/webcam.mov`, `Media/gameplay.mov`, `Media/audio.wav` exist.
  - `Captions/subtitles.srt`, `Captions/subtitles.ass` exist.
  - `README.md` exists with import instructions.
- Open DaVinci Resolve Free 21.1. Choose *File > Import > Timeline...* and select `timeline.fcpxml`.
- Verify webcam, gameplay, and audio tracks load correctly into the timeline.

### 10. Session 5 Regression Checks

- Start from a checkout outside `~/Development/ClipForge`, or set `CLIPFORGE_SIDECAR_DIR`, and verify sidecar discovery does not depend on a hard-coded user path.
- Change threshold/priority/weights, restart, and verify settings hydrate from SQLite.
- Remove a source, restart, and verify its candidates are also gone.
- Use a source without readable facecam/gameplay evidence and verify no arbitrary visual score appears.
- Force a sidecar/FFmpeg failure and verify the UI reports the failure rather than claiming a finished render or analysis.

### 11. Session 6 Source and Format Checks

- Use **OPEN LOCAL VIDEO** without first adding a URL. Confirm it appears as a Local video source with metadata and a preview frame.
- For a recorded source, switch between **Best moments** and **Streamer reactions**. Confirm the mode persists after restart and that Best moments yields the expected wider candidate context.
- Render two candidates from the same source. Confirm both exist beneath one folder at `~/Movies/ClipForge/Clip/<source>/Exports/` and their DaVinci packages are beneath the same source folder.
- Render one vertical 9:16 clip and one horizontal 16:9 clip. Confirm output dimensions, captions, media assets, and FCPXML timeline layout for both in DaVinci Resolve.

### 12. Session 7 Link and Local-Media Checks
- Add a YouTube video URL and confirm it is stored as a source reference.
- Add a YouTube `@handle/live` URL and a `/channel/{id}/live` URL. Confirm each is accepted as a live-channel source reference.
- Add a Twitch VOD URL, clip URL, and channel URL. Confirm canonical duplicate detection and channel-link labeling work.
- Confirm the UI explains that a live-channel link does not record a stream.
- Download a video you are allowed to use, import the local file onto its link source, and confirm FFprobe metadata and preview are shown.
- Analyze the imported video, review and trim candidates, render a selected vertical and horizontal clip, and confirm output files appear in the source's `Clip/` folder.

---

## Remaining Future Milestones

These are **not blockers** for MVP manual testing. They are post-MVP enhancements:

### A. Official Platform Metadata Connectors (not started)

Implement YouTube Data API v3 and Twitch Helix API connectors to automatically pull VOD title, streamer name, duration, and thumbnail without media download.

- YouTube Data API v3: requires API key (free quota) stored in macOS Keychain.
- Twitch Helix API: requires Client-ID + OAuth token stored in macOS Keychain.
- These are metadata-only: no stream ripping, no DRM bypass.
- Status: `[ ]` not started.

### B. Release Packaging (not started)

Package ClipForge as a distributable macOS `.dmg` or `.app` bundle:

- Code signing with Apple Developer certificate.
- Notarization for Gatekeeper.
- FFmpeg bundled or checked on first run.
- Python sidecar bundled or setup wizard.
- Status: `[ ]` not started.

### C. Batch Processing UI (not started)

Allow the user to queue multiple sources and run detection + render on all of them without manual intervention per source.

- Status: `[ ]` not started.


## Immediate follow-up (2026-11-30)
In installed ClipForge, use Brave session and select the signed-in Brave profile (usually Default); user handles macOS access prompts. Confirm an authorized currently live URL plays in Brave, preview then start capture. Observe at least one closed section imported and analyzed before marking real live capture verified. Dashboard refresh is installed and visually reviewed.


2026-11-30 update: Real public YouTube live preview, pointer framing, selected-region recording, segment import and automatic analysis now verified on c98FeFzkdJ0. FFmpeg certificate bundle configuration was a separate blocker from browser permissions and is fixed. See 08_TEST_RESULTS.md. Current 92% threshold produced no automatic moments in the 90-second check; use a lower threshold or manual range as desired.

## Priority after 2026-12-03 upgrade
1. Human-review the new candidate queue and collect real labels.
2. Exercise actual permitted YouTube/Twitch outages and three-source sustained capture.
3. Visually click through new settings/review controls and inspect subjective lip sync.
4. Curate grouped evaluation data before any fine-tuning; use report 14 as the handoff.
