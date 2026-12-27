# ClipForge 0.2.7 — simpler everyday dashboard

Requested: reduce the crowded dashboard and make clipping easier to see and control.

## Interaction changes

- Four primary destinations: Home, My clips, Activity, Settings. Manual workspace, saved camera areas, clip preferences, Model Lab and system health remain under Advanced tools.
- Home has one source form with Video link, Live stream and Upload video modes, plus a single Find clips / Start live clipping action. Existing downloaded-file chooser, preview, framing, Brave, channel naming, chat import and automatic/review modes are preserved.
- Customize reveals per-source options. Caption style/position opens a focused preferences screen; detailed detection/recovery and creator overrides are collapsed.
- Home shows active/problem sources with status, finished count, stop, retry and folder controls. Completed source history is in Activity, with detailed export queue collapsed.
- Finished clips use a playable gallery with creator, duration, Show in Finder and Edit. My clips separates Ready, To review and Missing files, with title/creator search. Actual file-existence flags determine Ready; deleted history is not passed off as playable output.
- Detailed review/feedback and legacy manually selected clips remain available in collapsed sections. No ratings, approval or training permissions are fabricated by viewing or exporting a clip.
- Original theme and bundled fonts remain, with quieter spacing, fewer competing panels, keyboard focus styling and reduced-motion support.

## Data and processing

The source form still uses the existing smart-source API. A source with no explicit export override uses its saved backend setting; the form refreshes its summary from the saved setting. The original capture, model, audio/video render and folder-allocation behavior is unchanged. The sidecar's only change for this release is its version string. No file migration, model training or automatic publishing occurs.

## Verification

Native TypeScript/Vite/Tauri packaging passed; final Rust build took 40.13 seconds. Installed app signature verified, sidecar reports 0.2.7 and ready. Source files were backed up under work/simple-dashboard in the Codex workspace before editing. Packaging uses the managed Node/Rust runtime. No new automated tests are added for this UI reorganization.

### Installed-app checks — 2026-12-12

Visually reviewed Home and My clips at the native 1280×840 window size. Four primary navigation items are visible, advanced navigation is collapsed, and Home exposes one source form. Live mode changes the action to Start live clipping. Customize expands/collapses. Caption preferences load the saved highlight style, 50% horizontal / 76% vertical position and automatic export mode. Brave remains connected. Local-video mode opens the native file chooser and cancels normally.

The gallery displays three real final clips. Play changes to Pause and playback was paused afterward. Searching “Bag” isolates The Bag Reveal. Missing files contains the seven deleted exports and offers no unavailable play/reveal actions. Activity shows the completed source with two outputs, zero active sources and collapsed queue details. Returned the app to Home with Video link selected and Customize collapsed. Quality settings, predictions/records and feedback tables match the pre-install database; no data or permissions were changed by review.

No new capture, inference, render, perceptual sync or model benchmark was needed for this presentation change. The latest backend workflow verification remains in 22_EXPORT_RECOVERY.md. The manual review above does not cover every advanced editor/model control. No automated test suite was rerun for this UI-only release; compilation and installed-app interaction were checked.
