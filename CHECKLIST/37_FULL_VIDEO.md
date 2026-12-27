# ClipForge 0.10 · Framing, captions and full-video analysis

Checked items require observed evidence. Tests use isolated databases, generated media and copies of retained evidence. The user-requested source recovery runs separately in the installed app.

- [x] Inspect the existing workflow, session ledger, analysis decisions and reported exports.
- [x] Reproduce and repair timeline failures using retained data. Verify timestamp ordering, joins, offsets and partial segments.
- [x] Validate event responses and verify bounded retries and reduced coverage.
- [x] Check facecam and gameplay composition, changes, multiple speakers and no-camera footage. Recheck the reported export against its retained source.
- [x] Check manual zoom, position and regeneration with validation before replacement.
- [x] Check glyph fallback, style animation, interactive position controls, safe areas and short render previews.
- [x] Retain the two-minute live path with continuity and gap handling.
- [x] Add persistent recorded transcription, summaries and evidence. Defer output until global review and ranking finish.
- [x] Verify recorded recovery, including preservation of the seven previously completed outputs and retry deduplication.
- [x] Support separate continuous landscape highlights, optional captions, preferred duration and no-match reporting.
- [x] Check live Highlights waiting and continuity before export.
- [x] Check desktop controls, model and account settings, regressions and documentation.
- [x] Package, install while idle and verify the Mac application.

## Investigation

The reported job stopped after 29 committed windows of a recording listed as 3,960 seconds. At inspection the scratch folder contained 29 selection records, a 30-second carry, the failing part and a prefetched part. A read-only check confirmed that all seven existing files were linked to the gallery. The earlier model speed notice was independent of the failure.

## Verification

- The ASR words in the retained segment were ordered. The preceding 30-second carry lacked video. Stream-copy concatenation produced 48.021 seconds of audio without video instead of 150 seconds of media. Stream coverage is now checked separately from container duration. Two independent retained segments joined to 240 seconds. All 29 legacy selections on a copy yielded 5,296 ordered words with seven protected intervals. The old raw model replies were unavailable. Malformed event JSON, wrong schemas and missing frames were reproduced with fixtures.
- A 502 × 282 crop of a roughly 440 × 346 embedded camera missed 64 rows. The compositor also limited enlargement inside both panels. The corrected 51-second 1080 × 1920, 60 fps test copy decoded fully, with a 15 ms end difference between tracks. The original stayed in place. Generated layouts cover no camera, changes and isolated gameplay. Speaker tests are controlled fixtures.
- The two missing glyphs were present in the actual UTF-8 transcript. The fallback rendered both without changing the transcript. Eight styles, a seeked render and interactive controls were exercised. A forced validation failure left the previous export accessible.
- Simulated live ledgers and replay metadata covered waiting, final payoff, gaps, bounded retention, retry, restart and incomplete platform replays. No public broadcast or publishing test.
- Controlled ASR and model replies exercised two passes over a nonzero source offset, a two-second last section, retry during the first pass, retry after a queue interruption, deduplication, manual review, a no-match result and preservation of seven intervals. A 721-section synthetic outline retained references to the end. These checks establish ordering, persistence and bounds. They do not measure editorial judgment.
- A generated 132-second recording yielded 126-second horizontal exports at the native 320 × 180 and 12 fps, with captions on and off. All 1,512 frames of each export decoded in order and the single interval crossed 120 seconds. The edited bounds appeared in the gallery.
- The production UI build passed. Isolated Chromium checks covered both modes, preferred durations, live waiting, activity, failure details and Settings → Models at six widths from 900 to 1280. The installed native app opened with video playback.
- The private, ad hoc signed 0.10.0 bundle passed strict signature verification. Installed with no active capture, analysis, export, queue or setup job. The service loaded MLX, Whisper and OpenCV. A before and after comparison preserved the 31 gallery entries, 10 rating records, three groups, four linked accounts, model selections, settings and seven existing job files. The previous app bundle was retained separately.

## Storage and recovery

A source second is measured from the beginning of the original recording, including any selected range offset. A live ledger assigns start, end and connection generation to each captured part. Each timeline file stores source-based words, estimated turns, scene changes, timed audio and picture observations, an extractive summary, proposals, model revisions and evidence coverage. The excerpt mapping is retained separately. A review asset starts its own clock at zero with an explicit source origin. The original detector and scene times remain available even when they fall outside the final trim handles.

Each job writes a local `timeline` directory beside `progress.json`. Successful model calls are cached by input, schema and model. `reviewed.json` includes the overview, review decisions, references to setup, core and payoff, an evidence fingerprint, ranking and chosen intervals. Review examines utterances, event observations, measured audio peaks and visual changes around each candidate. For long transcripts it narrows the topic first, then revisits excerpts around all three anchors. Final rendering starts only after the plan is committed. Live Highlights use a rolling buffer covering up to 15 minutes plus overlap and segment rounding. Stored review excerpts have extra trim handles. The selected group and local export path stay linked to the candidate.

Older committed selections remain protected. Recovery uses fresh portions of overlapping legacy transcripts as context. It does not choose new clips from those already-processed legacy sections. Missing or changed sources must be restored before unprocessed ranges can be evaluated. A temporary input file alone is never counted as a finished clip.

## Remaining verification

- [ ] Compare automated narrative choices with human judgments on a real extended panel discussion and a complete live broadcast. No such recording was supplied. Speaker changes are estimates from available labels, pauses and punctuation.
- [ ] Check all caption gestures and video seeking in native WebKit on additional Macs. Immediate previews approximate the layout. CJK coverage depends on readable system fonts. The bundled monochrome Noto Emoji fallback has an OFL license.
- [ ] Verify late platform replay availability and real network outages on authorized streams. Live connectivity and replay tests here use controlled ledgers and metadata.
- [ ] Developer ID signing, notarization and the full dependency license review remain release work.

## Additional findings during recovery

- [x] Correct fresh inference timestamps. A new strict type check worked on JSON-cached timestamps but rejected fresh Whisper results on section 31. All 212 starts and ends in the failing reproduction were NumPy float64 values. The MLX adapter now converts finite real numbers at its boundary, leaving order, duration and offset validation in place. Real Whisper Large v3 Turbo processing of the same retained section passed. Its exact wording and word counts can vary between runs.
- [x] Verify long-context review. A simulated multi-topic 12-minute conversation exposed a lost turning point at the edge of a summary block. The second review now includes the nominated blocks and nearby lines within a bounded prompt. Two different discussions retained distinct setup, core and payoff references. Controlled 119.9-second and 905-second selections were rejected without padding or truncation.
- [x] Resolve a rounded replay duration. The platform advertised 3,960 seconds. The final part measured 119.750 seconds of video and 119.745312 seconds of sound. Only the final range ending at a whole-second platform duration can adopt a shorter measured end in the same rounding interval, and both tracks must agree. Earlier segments and missing or mismatched tracks keep the stricter checks. A restart test persisted the measured source endpoint.

## Installed source recovery

- [x] The installed app resumed the failed recording. All 33 sections were indexed through 3,959.75 seconds. All 16 requested event comparisons in the last four sections succeeded. The prior 29 sections contributed context. Their existing decisions stayed intact.
- [x] Review considered four new candidates and accepted one passage from 58:40.440 to 1:01:18.735. The other three lacked coherent supporting dialogue according to the review model. Eight distinct non-overlapping clips were available in the gallery and on disk. Activity displayed eight ready clips after restarting the application.
- [x] Inspection of the eighth export exposed a second layout issue. A game with spoken instructions was labeled education despite separate gameplay and camera boxes. Other on-screen faces confused the tracker. Automatic detection now considers adjacent gameplay, distinct regions and camera seams. A manual content choice or a detected shared screen prevents the label correction. A stable inset can survive brief occlusion, but losing the border over multiple samples disables the fixed crop. On the retained excerpt, 36 of 36 frames confirmed the same lower-left border and 33 contained one face inside it.

- [x] Regenerated the new eighth clip using the installed editor and retained the initial version. Reviewed the result at 3, 78 and 150 seconds. The new file decoded in full with 1080 × 1920 video at 60 fps and a 4.6 ms difference between track end times. My clips opened the updated revision under Gaming. Changing the category of the new item left its rating unset.
- [x] Verified the active eight export paths in SQLite and on disk, with no overlapping source intervals. All seven earlier session files retained their paths, sizes and modification times. All 31 previous gallery entries, 10 ratings, account and model settings matched the initial snapshot. The library now contains 25 ready clips and seven previously missing files from other jobs. The social delivery table was empty and the database integrity check passed.

## Code and dependencies

- Media clocks and recovery use `media_timeline.py`, `inference.py`, `server.py`, `evidence_cache.py`, `smart_capture.py`, `scheduler.py`, `pipeline.py` and `context_ai.py`. The new two-pass modules are `source_index.py`, `passage_review.py` and `recorded_analysis.py`. They reuse the existing directors, model library, editor and queue.
- Framing, previews and exports use `auto_framing.py`, `panel_geometry.py`, `caption_track.py`, `caption_preview.py`, `editing.py`, `editor_api.py`, `live_capture.py` and `render_engine.py`. Quality, gallery and queue changes include `quality.py`, `quality_store.py`, `quality_api.py` and `overnight.py`.
- The desktop uses `LiveCapture`, `StudioClips`, `ClipEditor`, `FrameCanvas`, `CaptionControls`, `QualityControl`, `QualityReview` and workspace styles. The app uses its installed MLX models and FFmpeg runtime. Pillow, already present, is declared explicitly. Noto Emoji and its license ship in the app.
- Active regression suites include `test_timeline_recovery`, `test_panel_geometry`, `test_caption_track`, `test_full_video`, `test_highlight_live` and `test_continuous_export`. See [test results](08_TEST_RESULTS.md).
