# ClipForge 0.9 · Studio upgrade

- [x] Persist 1–10 ratings, optional notes, detector scores, timestamps, edits and available model evidence independently of approval.
- [x] Gate opt-in ranking and caption preferences on held-out sources. Make application and rollback explicit.
- [x] Require both a rating and confirmed posts on every destination before export cleanup. Preserve originals and history.
- [x] Add searchable built-in and custom categories, manual corrections, automatic detection and source style overrides.
- [x] Diagnose the reported YouTube rejection, support a fresh link check and retain authorized local import.
- [x] Implement channel-verified YouTube metrics with startup catch-up, 48-hour refresh and manual counts. Test against simulated responses and a controlled clock.
- [x] Support four independent model roles by mode, validated downloads and imports, storage changes, moves and protected deletion.
- [x] Simplify navigation and support six color palettes, system appearance and reduced motion.
- [x] Verify the private build and additive database migration. Update the [Mac guide](../MAC_SETUP.md).

## Verification on the Apple Silicon Mac

- All 224 Python tests and both Rust tests passed. Tests include rating persistence, correcting a label without rewriting a prediction, reverting preferences, group isolation, wrong-channel and offline responses, refresh timing and cleanup safeguards.
- Playwright exercised the React interface against an isolated local service and test library. It checked rating and note persistence, custom categories, filtering, model selection, manual metrics and appearance at widths of 900 and 1210 pixels. Native dialogs were simulated. The packaged application passed startup, endpoint and ad hoc signature checks.
- Downloaded PANNs CNN6 into an empty temporary cache, verified 23,695,340 bytes and removed the test snapshot. Separately imported a local copy, removed the managed copy and verified the original checksum. Move and corruption checks used isolated fixtures.
- Compared the installed database against the pre-upgrade backup. All candidate IDs, immutable predictions, asset and output paths, group IDs, account IDs and export IDs were preserved. SQLite quick check passed. FFmpeg decoded both streams of all six available exports. Seven other export references already lacked files before the upgrade. No unique matching filenames were found under the clips root.
- The reported YouTube link returned an age verification requirement during a metadata-only check. The earlier generic message collapsed age, sign-in and other access restrictions. **Check link** reports the provider's current response without starting a capture. The import fallback carries the category and group and clears upload choices.

## Implementation notes

**Learning and categories** — `preferences.py` stores append-only ratings and versioned local models. `quality_store.py`, `quality_api.py`, `directors.py`, `editing.py`, `smart_capture.py` and `overnight.py` carry labels and evidence through selection, rendering, recovery and review. Older clips use stored title cues or saved facecam and gameplay regions when explicit classifications are absent. Manual corrections take priority.

The ranker uses regularized linear regression. Ratings are grouped by category and content group. The latest rating per clip counts, with a stable split by source. The comparison requires eight training examples, four held-out examples and at least four pairs with different ratings. Ranking must beat the original order on the held-out pairs. The maximum score adjustment is eight points. A caption style must recur in highly rated training clips and beat the default on highly rated held-out clips. It affects automatic edits using the default highlight caption style. Written notes are stored for review. The ranker uses structured ratings and features. Applying a version replaces the current preference set. There is no automatic adapter training or base-weight modification.

**Models** — `model_library.py`, `model_setup.py`, `model_lab.py` and `inference.py` share the existing model manifest and Apple Silicon limits. The app accepts only exact supported revisions. The existing 35B hardware test still gates use. The installed 16 GB machine uses 9B for reasoning when that test fails. A model selected explicitly by any mode stays protected. Shared cache data can survive snapshot removal.

**Social** — `performance.py`, `social.py`, `content_groups.py` and `server.py` reuse the channel grant, group checks, SQLite delivery receipts and local worker. The official [YouTube video resource](https://developers.google.com/youtube/v3/docs/videos#statistics) supplies public video counts where available. The app checks linked ClipForge receipts, with no scan of unrelated channel history. Browser-only destinations use explicit confirmation and manual counts. A failed refresh retains historical counts and blocks cleanup.

**Desktop** — `App.tsx`, `Workspace.css`, `Skyline.tsx`, `Preferences.tsx`, `LocalModels.tsx`, `StudioClips.tsx`, `LiveCapture.tsx`, `Social.tsx` and the shared controls implement the workflow. [Motion](https://github.com/motiondivision/motion) 12.43.0 is the new frontend dependency. Its MIT notice is bundled. It animates only the active navigation indicator. Reduced motion disables that transition. No additional AI weights or paid APIs are required.

## Remaining validation

- [ ] Verify a real posted video with the owner's authorized YouTube channel. There were no linked upload receipts during this upgrade. No account was used to publish or upload a test video.
- [ ] Evaluate preference quality on the owner's opt-in ratings. The evaluation tests used controlled examples. No personal training run was started.
- [ ] Complete redistribution review, Developer ID signing and notarization before public release. This remains a private development build.

## Palette and library follow-up

Six selectable palettes replace the forest default. Royal Blue is the default, with Coastal Cream, Ocean, Silver Ivory, Plum and Champagne. Light, dark and system appearance remain independent. Models lives inside Settings. Ratings accept decimal values and use a slider. Existing feedback notes remain stored.

Post now opens a group dialog. Select clips enables a batch of filtered exports. This action prepares copies and metadata and opens group upload pages for manual uploading. It does not submit private YouTube transfers through the delivery queue. Prepared copies remain on disk. Clips already assigned to another group are rejected. The source-level private YouTube workflow remains available.

The production frontend build and existing 224 Python tests passed. Eleven focused tests passed after adding decimal rating persistence coverage. The new manual group handoff still requires interactive verification with the intended accounts.

## Desktop design update · 2026-12-20

- [x] Replace the horizontal navigation with a sidebar. Keep all four model roles for each mode under Settings → Models.
- [x] Put the link, categories and file picker in one source panel. Show a larger poster preview and one decimal rating readout per clip.
- [x] Preview six palettes in Settings → Appearance. Check both light and dark colors, system appearance after reload and the 900 × 680 layout.
- [x] Open and cancel the group picker for one clip and a two-clip selection. Check the list against local groups.
- [x] Install the private Mac build and compare ratings, export availability and model configuration after restart.

[Impeccable](https://github.com/pbakaus/impeccable) informed the design review. The artwork is inline SVG and the existing typefaces remain bundled locally. No additional runtime dependency or account access is required. See [checks and limits](08_TEST_RESULTS.md#desktop-redesign--2026-12-20).
