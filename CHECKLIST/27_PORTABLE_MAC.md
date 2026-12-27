# 27 — ClipForge 0.3.0 private Apple Silicon build

## User workflow

See [Mac setup](../MAC_SETUP.md). Open the app, pick one of the two supported local Qwen models, then add a link or file. Existing complete 9B installations are reused. Custom adapters remain a 9B feature. Live and recorded link detection is automatic, with an override in Options. An interrupted session stays in Activity and has a retry action. Only new errors or active work need a card on Create.

## Implementation

- The desktop app starts its bundled engine first. The former managed runtime is preserved for older installations. Models, logs, preferences, clips and the SQLite database remain outside the app. The bundle contains no user model downloads or media.
- The setup API limits choices to pinned MLX snapshots. Downloaded files are checked against sizes and SHA-256 or Git object hashes. Switching waits for idle capture and runs on the serialized model worker. The previous selection is restored on a failed switch. Selections persist in the user model cache. The one-time upgrade path recognizes the older cache by snapshot and file sizes.
- The final MP4 is validated for dimensions, duration and A/V timing before publication. A pending export row bridges atomic publication and library indexing. At startup an existing published file with the pending name can be reindexed. Companion file errors are logged separately. My clips orders available exports by modification time. Manual folder search reconnects missing records only for a unique original filename with the expected candidate ID and revision, without moving the source or changing its prediction.
- Old live or recorded windows are separate from completed MP4s. A rejected or deferred candidate does not count as exported. Source restrictions, low disk space, interrupted work or missing review footage can still prevent an export.

## Developer build

From a prepared Apple Silicon build Mac with the managed runtime and Tauri toolchain, run the following in the repository root. Choose a fresh output directory on an APFS volume for each new dependency set. The unmodified Tauri bundle alone lacks the engine.

```sh
pnpm --dir desktop tauri build --bundles app
python3 packaging/bundle-mac.py "$HOME/ClipForge-releases/0.3.0" --zip
```

The private bundle uses ad hoc signing. Keep it local. Before wider distribution, replace the managed build machine snapshot with an audited, reproducible dependency set, complete third-party license and source obligations, harden local API access, sign all nested code with Developer ID, notarize, and verify the downloaded installer on separate clean Macs with varied RAM and macOS versions. Exercise supported YouTube and Twitch live and recorded sources, disconnect/restart, low disk, multiple sessions, cancellation, an interrupted model download and model switching under realistic conditions. Other platforms need separate runtime and encoder support.

## Manual observations on 2026-12-16

A separate HOME and bundled Python runtime on the same Mac showed the model picker state. The 4B and speech weights downloaded and verified. Choosing 4B through the local API persisted across a restart. A synthetic spoken recording passed through local transcription, highlight selection and automatic export. FFprobe reported 1080×1920, both start times zero, video 6.167 s and audio 6.205 s. The caption file contained 18 events. A separate four-second render appeared in the gallery, became missing on move and was linked again with a folder search. These samples stayed outside the owner's library.

The upgraded installation loaded its existing 9B model. The library had six accessible files and seven missing paths. No active recording was stopped. No automated suite, quality benchmark, external platform capture or test on another physical Mac was run for this build.
