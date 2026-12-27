# ClipForge 0.2.6 — finished exports and missing-file visibility

Installed 2026-12-11; downloader follow-up installed and checked 2026-12-12. Automatic final captioned exports are enabled. Original Qwen weights are unchanged.

## What caused the empty folder

The owner confirmed moving or deleting dated folders. Seven historical output records pointed to missing exports, and their retained source files were also gone. Those files were not restored. The library now checks actual file existence: missing exports are labelled “Export file missing or moved”; unavailable playback/reveal/edit actions are hidden or disabled. Historical predictions and export records remain intact.

A separate completed recording run produced 43 rejected predictions and zero final clips. Nineteen were rejected before experimental transcript review; all 24 that reached that reviewer were vetoed. The experimental strict transcript-only veto is now opt-in, and the owner's saved setting is off. The score threshold remains 75; duration, context, complete-event and duplicate checks remain enabled. This change does not guarantee that every window contains a highlight.

## Changes

- Rejected or deferred candidates no longer suppress a later valid overlapping candidate as a duplicate.
- Boundary instructions distinguish a complete short event and immediate reaction from an entire conversation/game. Context score measures understandable setup, separately from entertainment. Prompt/pipeline cache versions were advanced.
- Final-output and retained-source existence flags are returned by library/editor APIs. A completed analysis with no final output explicitly says no files were exported.
- Recorded sources accept validated optional start/end ranges through the API, allowing focused reprocessing. These fields are not yet exposed in the dashboard. Live sources reject ranges.
- Downloader stderr now goes to an anonymous temporary file, avoiding a full-pipe deadlock while waiting for a verbose FFmpeg child. Only the last 64 KiB is read for error handling, and no persistent log containing signed URLs is created. Cancellation, low storage and timeout retain source footage; timeout has a distinct message. The old stalled test's exact cause was not conclusively established.

## Verification

Native TypeScript/Vite/Tauri 0.2.6 packaging passed (Rust build 40.83 seconds), after correcting a nullable output-path TypeScript error. Installed Python modules match repository code. Initial 105-test run passed in 0.736 seconds; downloader follow-up passed 107 tests in 1.833 seconds, including a real child writing 2 MB to stderr and child termination on stop/timeout.

A fresh bounded YouTube run (2851.206877–2968.114898 seconds of H-4PyJlhI9g) downloaded, transcribed, selected and automatically rendered **The Bag Reveal**. It is a 31,227,447-byte, 15.705-second, 1080×1920 captioned MP4. Full FFmpeg decode passed; final-media HTTP range playback returned 206. The installed Clip Library visibly shows the final player. Clicking Show export selected the actual MP4 in Finder, with dimensions/duration visible. Seven deleted exports visibly show missing-file notices.

Output: `/Users/thakuranant/Clips/2026-12-11/Kai Cenat Live--f381c90dc6/2edf465aef3768cdd723d448-9b8e20c190147935_captioned.mp4`.

A first fish-story range produced zero clips and exposed the duplicate/context problems. An isolated same-transcript boundary comparison changed context score from 40 to 85 and selected a complete event; this is calibration, not a held-out benchmark. A subsequent network check stopped during downloading, retained its partial footage and was dismissed. The downloader follow-up retry and its final outcome are recorded below.

## Limits

No full 84-minute rerun, model training/promotion, new model download or fabricated quality feedback. Subjective highlight quality and perceptual lip sync require human assessment. Existing source detail cannot be recovered by increasing output resolution. Prior deleted files remain deleted; new tests generate fresh media in their own start-date folder.

## Completed follow-up — 2026-12-12

The same 667.494688–720.242709-second range successfully downloaded after the downloader fix, passed speech/detection/boundary/edit stages and automatically produced two final captioned clips. Session `33df7246452a4287be03dc0190d1ffa2` finished with two outputs, zero pending and zero caption errors. No manual approval or lowered score threshold was used. This new source keeps its December 12 folder; the previous source keeps December 11.

- **The Rejection and Twist**: 14.80s, 33,108,231 bytes, 36 caption events. `/Users/thakuranant/Clips/2026-12-12/Kai Cenat Live--f381c90dc6/67ffafe704b82daeebad77df-4e9fcfaec55c841e_captioned.mp4`
- **The Slow Reel and Laughter**: 25.91s, 58,143,457 bytes, 63 caption events. `/Users/thakuranant/Clips/2026-12-12/Kai Cenat Live--f381c90dc6/c15703a02aec2912382afccd-976f3453b056accf_captioned.mp4`
- **The Bag Reveal**: 15.71s, 31,227,447 bytes, 31 caption events. `/Users/thakuranant/Clips/2026-12-11/Kai Cenat Live--f381c90dc6/2edf465aef3768cdd723d448-9b8e20c190147935_captioned.mp4`

All three currently present final files passed full FFmpeg decode, 1080×1920 checks, A/V start difference ≤0.05 seconds, duration difference ≤0.15 seconds, nonempty ASS captions and HTTP 206 range playback. These timestamp checks do not prove perceptual lip sync. All 43 original failed-run prediction payloads remain unchanged. Machine-readable evidence is `outputs/ClipForge-0.2.6-export-verification.json` in the Codex workspace.

The earlier export was visibly selected through Clip Library → Show export in Finder. Opening today's folder was interrupted when the user changed/closed Finder; its two files are confirmed on disk and via playback API, not claimed as visually inspected in Finder.
