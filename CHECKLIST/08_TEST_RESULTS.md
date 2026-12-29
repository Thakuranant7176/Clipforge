# 08 - Test Results (real runs only)

## 2026-12-27 • 0.13.0

355 isolated Python tests passed, including seven music tests. Browser fixture exercised settings, catalog, clip editing and preview request. Bundled and running sidecar returned 120 catalog entries. Built and verified private ad hoc signature and exchanged apps while idle. Recorded methods, research limits, synthetic audio measurements and M5 timing in [music checks](43_MUSIC.md).

> Current private build • 2026-12-19 • ClipForge 0.7.4 for Apple Silicon. See [Content Groups](33_CONTENT_GROUPS.md), [setup and model selection](31_SETUP_AND_MODELS.md), [local AI report](29_LOCAL_AI_05.md) and [checklist](../LOCAL_AI_CHECKLIST.md). Earlier release notes below are historical.

## 2026-12-17 • 0.5.2 setup and models

156 Python and two Rust tests passed. The first-run browser chooser, saved profile, model preview, build and installed service were verified. [Test scope and limits](31_SETUP_AND_MODELS.md#verification).

## 2026-12-17 • 0.5.1 creator browser

The owner confirmed the profile in a real Brave window. The preference survived restart. 152 Python and two Rust tests passed. The frontend smoke check, release build, ZIP checksum, signature and installed helper launch passed. [Scope and results](30_CREATOR_BROWSER.md#checks) cover the simulated bridge and OAuth limits. No media was sent.

## 2026-12-16 • 0.5.0 on Apple M5, 16 GB

145 Python tests passed in the working tree and again using the extracted package. One Rust test passed. TypeScript, Vite, the Tauri release, the browser smoke test, ZIP verification, ad hoc signature and installed app startup passed. A forced exit and restart recovered the queue. All three modes exported the narrated fixture. A five-minute gameplay source yielded zero exports at 75. An isolated lower-threshold run verified the media path. See [measurements, scope and remaining tests](29_LOCAL_AI_05.md#measured-results).

## 2026-12-16 • 0.4.0 on Apple Silicon, 16 GB

The expanded suite passed 127 Python tests and one Rust test. A production TypeScript/Vite build, Tauri release build and the browser smoke test passed. Both local Qwen sizes and Whisper were exercised. The [test report](28_UPGRADE_04.md) records failures found, timing measurements, local HLS limitations and remaining release checks.

**Environment for the older Linux runs below** Linux x86_64 sandbox (Ubuntu 24.04.5, kernel 6.18), Python 3.12.3, ffmpeg/ffprobe 6.1.1-3ubuntu5
(`--enable-gpl --enable-libass --enable-libx264 --enable-libfreetype --enable-libfontconfig`), numpy 2.5.4, xmllint (libxml 20914).
Date 2026-11-16 UTC / 2026-11-17 IST. **Nothing was run on macOS, with Rust, Tauri, Qwen, Whisper, Twitch/YouTube or DaVinci Resolve.**
Command: `cd spikes/python && PYTHONPATH=. python3 -m unittest discover -s tests -v`

## Run history
| Run | Result | Notes |
|---|---|---|
| 1 | 59 ran, **2 FAIL + 1 ERROR** | ERROR: e2e `setUpClass` - ffmpeg rejected `ass=` path with `: ` ("Unable to parse option value 'test.ass' as image size") = real bug. FAIL: pagination test expectation wrong (code was right). FAIL: caption events overlapped by 1 cs on tied ASR starts = real bug |
| 2 | 66 ran, **1 FAIL** | e2e now ran. FAIL: "gameplay region has no magenta" - 13% magenta found; cause = testsrc2's own magenta bars, test assumption wrong (verified by viewing the frame) |
| 3 (final) | **68 ran, 0 fail, 0 skipped, OK** in 46.7 s | After fixes, bigger caption defaults, new tests (safe margins, independent-crop comparison, golden drift) |

## Final run by module (68)
scoring 14 - naming 8 - captions 17 - compose 11 - fcpxml 10 - e2e render 7 - golden 1

## Evidence index
| ID | What | Result |
|---|---|---|
| T-001 | Scoring: defaults 25/25/20/15/15 and 75/90; normalisation for weights not summing to 100; redistribution; unavailable != negative; zero/negative/NaN/bool/missing weights rejected; threshold validation; bands 74/75/89/90; corroboration cap; snapshot isolation | PASS (14) |
| T-002 | Layout 35/65 = 672+1248, 30/70, 40/60, even heights for 25..50%; duration 10-90 s enforced; argv-only commands; loudnorm optional | PASS |
| T-003 | Render output: 1080x1920, h264, yuv420p, 30 fps, AAC 48 kHz, duration within 0.15 s of requested, A and V stream durations within 0.1 s (clean + captioned) | PASS |
| T-004 | Hostile path (`it's: a test dir/sub's: test.ass`) through `ass=`+`fontsdir=` | FAIL in run 1, PASS after two-level escaping |
| T-005 | Rendered top/bottom vs independent ffmpeg crops of the source frame: mean abs diff top 0.76, bottom 0.44, vs 320.2 for a swapped control | PASS |
| T-006 | A/V sync: full-frame flash and 1 kHz beep at source t=10.0, clip IN=5.0: flash at 5.000 s, beep at 5.000 s, delta 0.0 ms (video resolution 33 ms; synthetic) | PASS |
| T-007 | Caption logic: one highlight per event, order, gapless hand-over, silence keeps page un-highlighted, pagination <=2 lines, brace/backslash neutralised, rebase, SRT/JSON; **property test: 300 random glitchy word sequences -> no overlap, no empty event** | PASS (after fix) |
| T-008 | Caption pixels: highlight pixels present at active word and absent before first word; highlight centroid moved 247 px between word 1 and word 4; caption bbox x 224..862, y 1120..1327 (59% width) inside safe margins and below the webcam region. **Visually inspected 3 frames (one at the superseded size 92)** (yellow active word, white others, readable outline on yellow background) - visual check is manual, not automated | PASS |
| T-009 | Naming: slugs, folder names, reserved names, collisions incl. case-insensitive, spec example `kai-cenat_gta6_funny-reaction_2026-11-17_001.mp4`, next sequence, traversal refused | PASS |
| T-010 | Package: 11 expected files exist; webcam.mov 1080x672, gameplay.mov 1080x1248, audio 12.0 s; FCPXML ids unique, refs resolve, times are exact `N/30s`, lanes 1/-1, 1080x1920@30, `xmllint --noout` well-formed, all `src` URIs point at existing files | PASS (structure only) |
| T-RESOLVE-01 | Import `demo_package.py` output into DaVinci Resolve 21.1 Free | **NOT RUN** |
| T-QWEN-01 | Qwen3.5-9B 4-bit inference on M5 16 GB | **NOT RUN** |
| T-MAC-01 | Reference suite on macOS (videotoolbox path, fonts) | **NOT RUN** |

## Not tested at all (no claim is made)
Rust code (none exists), Tauri launch, SQLite, ASR word timing, VAD, Qwen output quality, chat adapters, capture/reconnect/buffer, memory pressure,
Keychain, crash recovery, Windows/Linux builds, h264_videotoolbox, real webcam/gameplay content, Resolve behaviour.


## 2026-11-18 — repeat reference test run in preparation container
- Command: `PYTHONPATH=. python3 -m unittest discover -s tests -v` from `spikes/python/`.
- Result: 68 tests executed; 67 passed; 1 skipped (`xmllint` is not installed).
- Synthetic FFmpeg checks reported active-word highlight movement, A/V sync delta 0.0 ms on synthetic media, safe caption margins, and split-layout crop comparisons passing.
- Environment is the assistant's Linux preparation container, not macOS. macOS toolchain and DaVinci Resolve Free 21.1 import remain unverified.

## 2026-11-20 — desktop MVP implementation session
- No build, launch, typecheck, test, or test command was run. The owner explicitly requested that validation be deferred.
- Therefore this entry is **not a pass result**. The `desktop/` UI foundation remains unverified; see KI-022 and `desktop/PROJECT_STATE.md`.


## 2026-11-20 — Session 3: Native Media Processing & Rendering Implementation
- **Validation Status:** In strict compliance with the user's mandatory working rules, **NO tests, builds, typechecks, or automated validation suites were executed** (`cargo build`, `cargo check`, `pnpm build`, `pnpm test`, `vitest`, `playwright` were intentionally NOT run).
- Zero test results were fabricated.
- The Rust desktop backend modules, React 19 UI enhancements, and Python AI sidecar endpoints were written to faithfully reflect the verified algorithms from `spikes/python/clipforge_ref/` and the system specifications.
- Manual testing will be performed directly by the user on their macOS M5 hardware.

## 2026-11-28 — Session 5: Static Integrity Pass
- No build, launch, typecheck, test, or test command was run.
- This session changed sidecar discovery, detector/render safety, persistence behavior, subtitle/FCPXML escaping, and documentation. Those changes have **no pass result** until the user performs the manual checks in `06_NEXT_STEPS.md`.

## 2026-11-28 — External macOS validation report supplied by owner
- **Observed pass:** `ai-sidecar` returned `/health` ready with Qwen, mlx-whisper, and OpenCV available.
- **Observed pass:** `pnpm exec tsc --noEmit` exited 0; `pnpm tauri dev` compiled Rust and launched the desktop target; SQLite tables initialized; FFmpeg/FFprobe and DaVinci Resolve were found.
- **Not an app failure:** GUI automation was blocked because the validator lacked macOS Accessibility permission (`System Events ... -25211`).
- **Still not exercised:** native-dialog media import, UI link intake, Region Studio interaction, detection on real authorized media, rendering, caption output, and FCPXML import.
- **Scope warning:** this result predates Session 6 source/format changes. It is baseline evidence only, not a pass for those changes.


## 2026-11-29 — Installed app and first export verified

The clickable app is installed at ~/Applications/ClipForge.app. Qwen and Whisper weights completed downloading. Local Qwen generation succeeded in 3.9 seconds and Whisper returned word timestamps for the original narrated sample in 5.19 seconds.

The production build passed TypeScript, Vite, Rust compilation and app packaging. The installed dashboard imported the sample via the native file picker, scanned it (no highlights at the configured threshold), accepted a manual range, and exported a 16.5-second 1080x1920 H.264 MP4 with AAC audio and a DaVinci package. This original walkthrough sample is retained in the workspace. Real streamer highlight quality and DaVinci Resolve import remain unverified.

Implemented manual clip ranges, full-frame composition, playable range previews, direct MP4 Finder reveal, responsive background processing, source-specific region persistence, and startup model loading in the background. Silent recordings and end-of-file ranges now have export handling.

The installed app was quit, the temporary manual sidecar was stopped, and the app was reopened. Its own sidecar progressed from Loading to Connected. The imported source and exported clip survived the restart. Normal startup requires opening ClipForge.app only.


## 2026-11-30 — Live capture, selected areas and animated captions

Owner explicitly requested direct capture of permitted live links, saved facecam/gameplay areas, and animated captions, superseding the local-file-only intake decision.

Implemented YouTube/Twitch live resolution through yt-dlp/Streamlink and FFmpeg recording in approximately 60-second closed MP4 segments. Finished sections enter the existing detection queue. UI has start/stop, live preview, normalized facecam/gameplay controls and named local streamer presets. With area capture enabled, only the selected regions are recorded in a vertical top/bottom composition. Exports retain word highlighting and pop animation. Sessions stop at 2 hours, 10 GB or low disk space. Quit requests stop all captures before closing the managed sidecar.

Verification: TypeScript/Vite/Rust packaging passed. Installed UI starts and reaches Connected. A local sample passed through the actual segment/crop encoder and produced a closed playable section. The first supplied YouTube stream became post_live during work. Subsequent access to the second URL returned HTTP 429 and a sign-in/bot challenge. Successful real live recording, cross-segment highlight continuity and Twitch capture remain unverified. Restricted streams are reported as unavailable.


## 2026-11-30 — Dashboard refresh and auth packaging
Production TypeScript/Vite/Rust build and app packaging completed successfully; installed bundle ad-hoc signature verified. Updated sidecar deployed. Manually launched installed app, visually inspected Dashboard and Clip Library, navigated back to Dashboard and enabled the Brave session checkbox: profile-folder control appeared. Local AI reached Connected; live service startup notice cleared. Existing sample candidate/export persisted. No automated tests or inference benchmarks run.
Brave-authenticated live capture remains unverified. Earlier CLI session extraction encountered macOS denial accessing Brave data. User must select their signed-in profile and respond to any OS privacy/Keychain prompts; folder selection is not yet proven to resolve that denial. YouTube may still challenge or rate-limit the account.


## 2026-11-30 — Real live capture and framing verified
Production TypeScript/Vite/Rust packaging passed; installed bundle signature verified. Opened the actual installed app and supplied https://www.youtube.com/watch?v=c98FeFzkdJ0 with Brave session OFF (public stream). Preview areas opened framing automatically and displayed the moving stream. Drew facecam and gameplay rectangles with pointer drags; accessibility slider values updated accordingly. Started capture through UI. First closed section was 60.023583 seconds, H.264 720x1280 plus AAC, composed from the selected regions. Stopped after roughly 90 seconds; UI showed stopped / 2 sections saved. Both imported; automatic analysis finished with no moments above the existing 92% threshold. No render was automatically started.
Verified failure/fix: FFmpeg TLS failed before the fix; system certificate validation succeeded. Explicit certifi CA environment fixed nested HLS requests with verification still enabled. Earlier supplied e1LroS3sd-I is no longer live and now produces an explicit offline message. Browser-authentication access remains optional and unverified; this public stream did not need browser cookies. Twitch, long multi-hour operation and automatic preview expiry remain unverified. No automated suite/benchmark run. Added DELETE to local CORS methods for preview cleanup.


## 2026-11-30 — Session archive routing verification
Three concurrent local sample captures exercised record()/view() with separate creator identities and a supplied start date 2026-11-28 at 23:59, while wall-clock date was 2026-11-30. All three closed one segment each under the frozen 2026-11-28 creator paths, isolated by session IDs. The first local fixture attempt failed because HTTPS-only FFmpeg input options were used with a local file; repeating the local fixture with only those network options stripped succeeded. This was a local routing/encoder exercise, not three network streams or a real multi-day soak. Archive metadata is included on every chunk. Production TypeScript/Vite/Rust build completed for the routing implementation. No automated suite or inference benchmark run. Live authenticated capture/long-duration network stability is outside this routing check. Main folder was set to /Users/thakuranant/Clips in SQLite; existing files were not migrated.

Final packaging after root-setting persistence changes passed TypeScript/Vite/Rust. Installed app signature verified. Relaunched installed app and opened Settings: storage root visibly shows /Users/thakuranant/Clips, hydrated from SQLite. Date/creator guidance and optional creator folder field appear in installed UI.
## 2026-11-30 — Visible live-section publishing repair
Reproduced the owner report: Finder opened the creator folder while closed MP4 segments were stored only under hidden `.sessions/<session>/Recordings`, so the folder appeared empty. Published the existing captured sections into `/Users/thakuranant/Clips/2026-11-30/Nick Eh 30--6370ca0143/` and retained compatibility copies at the original paths for hydrated sources. Updated the sidecar so every closed segment is placed in the visible creator folder at close time; the internal session folder remains recorder scratch state. Existing running sidecar sessions load the old code until that capture is stopped/restarted.

## 2026-12-01 — Audio timeline, quality and subtitle repair (macOS)
- Correction to the preceding publishing claim: seven hydrated source paths needed restoration; hard links were restored without overwriting existing files. Final view() keeps original paths, exposes Recordings/session hard links, and uses stable session/part IDs. Repeated polling of the fresh session returned identical IDs.
- Rejected attempt: copyts/start_at_zero/isync produced approximately 3585-second starting timestamps and an incorrect first CSV duration. Its diagnostic captioned output was moved from the creator root into workspace work/failed-sync-attempt, preserving it separately.
- First in-memory master attempt failed with `Option tls_verify not found`. Removed outer data-protocol TLS options. Installed FFmpeg protocol help reports tls_verify default true; SSL_CERT_FILE remains set for nested requests.
- Actual permitted YouTube live stream LmDAg8-IqUU: shared-master 12-second capture produced 1920x1080 video, audio/video starts 0 and 0.005633 seconds.
- Actual record()/view()/caption worker run with selected regions: two sections, two captioned outputs, no caption errors. First raw section: 1080x1920, 60-second video, ~11.94 Mbps, AAC ~192 kbps; starts video 0.021354/audio 0. Second: 40.033333-second video, ~12.10 Mbps; starts video 0/audio 0.010646. CSV boundaries 0–60.021354 and 60.021354–100.054688, without the earlier huge origin.
- Both captioned MP4s inspected with FFprobe: 1080x1920, starts within one video frame. Visually inspected a burned-caption frame: white text, gold active word, readable outline. ASS includes scale/pop animation. Real Whisper transcription performed locally; no inference benchmark or automated suite run.
- Nine older Nick Eh 30 sections captioned successfully. The legacy root copy of part-00006 lacked a moov atom; its complete hidden original decoded and captioned successfully. Existing raw copies were preserved. Older files retain their original resolution and any pre-existing content offset.
- TypeScript/Vite/Rust production packaging passed for UI counters and ASR error propagation in the preceding work. Latest Python files copied to installed support directory and byte equality confirmed. Installed app code signature verified; app reopened and visibly reached local AI Connected with FFmpeg/FFprobe ready.
- Limits: timestamp alignment is not a perceptual lip-sync guarantee for all sources; no human listening/lip-sync review or multi-hour drift check. Twitch quality preference changed to 1080p when available but not exercised against a Twitch stream. Three simultaneous transcription/capture workloads and multi-day capture remain unverified.


## 2026-12-01 — Caption preset packaging
TypeScript/Vite compilation and Python bytecode compilation passed. Static inspection confirms selected options travel from live-start request through validated per-session settings to caption generation. No automated suite or inference benchmark run. Six preset renders, position-edge clipping, installed UI interaction and perceptual animation comparison have not yet been manually verified. Preview is schematic; highlight/karaoke show a representative gold phrase rather than timed speech.

## 2026-12-01 — Capture convenience verification
Manually inspected view() using a completed real two-section capture: reported 100 saved seconds, 837.6 GB free, two captioned files and zero pending/errors. Both returned file paths exist. Calling retry on that completed session preserved both ready outputs. Request model accepted 30, 60 and 90 seconds. TypeScript/Vite build passed. No automated suite/benchmark run. New 30/90-second network captures, actual failed-caption retry rendering and UI Finder clicks remain unverified.
Production Rust/app packaging also passed. Installed bundle replaced and ad-hoc signature verified; updated Python sidecar deployed. Running captures were not restarted.

## 2026-12-02 — Smart-capture leftover fixes and bundle packaging
- `python3 -m py_compile` passed on `ai-sidecar/server.py`, `ai-sidecar/live_capture.py`, and `ai-sidecar/smart_capture.py`.
- `pnpm build` (`tsc && vite build`) and `pnpm tauri build --bundles app` passed (`ClipForge.app`, 4.58 MiB).
- Deployed `~/Applications/ClipForge.app` (ad-hoc signed and verified with `codesign --verify --deep --strict`) and updated `~/Library/Application Support/ClipForge/ai-sidecar/` (`server.py`, `live_capture.py`, `smart_capture.py` byte-verified with `cmp -s`).
- No automated test suite, inference benchmark, or live network capture run was executed in this session. Runtime behavior of `progress.json` checkpoint recovery, `DELETE /smart/{sid}` dismiss, `yt-dlp` error surfacing, final-window tail retention, and silent-clip export fallback remains pending manual UI verification.

## 2026-12-01 evidence recorded on 2026-12-03 — Smart workflow manual checks
The prior interrupted session downloaded the permitted YouTube recording 7uMzbZRA--0, range 0–300 seconds: 1920x1080, both tracks start at 0, video duration 300.066667/audio 300.000 before the later exact-duration normalization fix. Another range 300–315 with hardware encoder options produced both tracks at 0. Actual local Whisper/Qwen selection on a five-minute window produced one 12.6-second captioned highlight, retained a 120-second tail, and cleaned analyzed copies. Its output tracks started within one frame; no perceptual lip-sync guarantee is made. A separate real one-minute analysis selected no highlight and preserved the user original while cleaning scratch copies. Measured-cue extraction returned 12 loudness peaks and 12 pixel-change locations from the five-minute recording. A manually supplied cross-section selection produced a 31.2-second captioned video with matching audio/video starts and durations; forced analysis failure retained its input. These were individual workflow exercises, not a test suite or inference benchmark. Twitch network capture/download and multi-hour drift remain unverified.

## 2026-12-03 — Recovery and boundary correction check
Replayed copies of a real five-minute recording plus a following 15-second range, using explicit fixture transcript/selection to isolate boundaries and recovery (not a model-quality claim). Pending start at 120 seconds retained context from 118 seconds, length 182 seconds. Reloading progress.json recovered cursor 1 and the correct existing context file after part 0 had been removed. Processing the next range yielded one boundary-spanning 21.2-second captioned export; both audio and video start 0 and last 21.2 seconds. Cursor advanced to 2 and carry cleared. Python compilation passed. Installed UI was observed on startup with the five-minute workflow; backend recovered seven preexisting ready highlights without modifying their files. The app subsequently closed; the final backend changes require reopening it. No automated suite or benchmark ran.

## T-UPGRADE-20261203
44 automated tests passed (0.601s final run); real 300.067s recording comparison: old selector 13.392s, new pipeline 129.157s. New output: two review candidates, one flagged context-insufficient. Corrected real export 15.2667s H.264 1080p/AAC, A/V start delta 0.000s, caption frame visually inspected. Production frontend/Tauri build and signed app installation passed. Installed health ready; quality/feedback HTTP endpoints verified. No human acceptance/semantic quality rates established. Full acceptance mapping and initial invocation/first-run findings: 14_DETECTION_UPGRADE_REPORT.md.

## 2026-12-03 — Local files and saved Brave connection
Added Video file on this Mac to the smart workflow, preserving the original and using the same detection/review/export pipeline. Recorded-video mode is the default. Local preview and a six-second range from real media were verified; both A/V start times were zero and original SHA-256 unchanged. Added automatic Brave profile detection, persistent enabled/profile preferences (no cookies stored in the project), and a macOS permission-settings shortcut. The installed app can read Brave profile folders; signed-in platform access still depends on Keychain approval and platform availability. A recorded-preview request-type regression was caught and fixed; 47 tests pass. Production Tauri build/signing/install succeeded.

## 2026-12-08 — Recorded YouTube playback format fix
The owner-provided vAis3lOIwf8 test failed with the old direct/progressive preview URL (HTTP refusal), both with Brave and public access. Public metadata extraction exposed playable HLS formats; HLS format 270 decoded successfully. Recorded previews and bounded downloads now prefer HLS video/audio, retaining direct-format fallback when HLS is absent. A real 60–70-second source range downloaded and normalized to 10.000s, H.264 1920×960 and AAC; both track starts 0.000s and durations 10.000s. Forty-eight tests pass, including HLS audio/video selection and non-HLS fallback. No full-length scan or quality benchmark was run for this check. The sidecar fix was installed and ClipForge reopened. Brave preferences remain saved.
Reference documentation reviewed: https://github.com/yt-dlp/yt-dlp/wiki/EJS and https://github.com/yt-dlp/yt-dlp/wiki/Extractors. Node and EJS were already installed; no additional provider or model was needed for the successful public download.

Installed-app follow-up: /live/preview succeeded for vAis3lOIwf8 with the saved Brave connection enabled. The temporary test preview was closed after verification.

## 2026-12-09 — 0.2.0 local release verification

Owner-authorised regression suite: 69 tests passed (final run 0.718 seconds). TypeScript/Vite build and Tauri release bundle succeeded; native version 0.2.0 installed and signature verified. /health ready, baseline Qwen selected, dependencies available, no training active. See 16_RELEASE_0_2_REPORT.md for real 300-second-source analysis, 1080×1920 export, range playback, dataset permission checks, deterministic synthetic-fixture export, restart recovery, measured local concurrency, and adapter compatibility/deployment/rollback evidence. No human preference metric or universal live-platform acceptance is claimed.

## 2026-12-09 — 0.2.1 optimization

Separated ASR/features caches, batched feedback/analytics reads, targeted candidate lookups and linear-time chat sender accounting. 76 tests passed. Identical analytics, datasets and chat outputs in isolated before/after benchmarks; real-media cache reuse verified. Exact measurements and limits: 17_OPTIMIZATION_REPORT.md.

## 0.2.2 — automatic framing

Automatic facecam/gameplay suggestions added using a small local YuNet detector. No-camera/ambiguous results preserve the source without a camera panel; manual/no-camera overrides available. 81 tests passed; real 5-frame camera detection, gameplay-only negative sample, split rendering and installed preview API verified. App installed and running. Details/limits: 18_AUTO_FRAMING.md.

## 2026-12-10 — 0.2.3 AI selection quality

Installed and running with the original Qwen weights. Added transcript-grounded evidence review, unfinished-event deferral and citation-preserving boundary validation; fixed below-threshold clips bypassing the score filter through review state. Detector input now excludes unrelated recovery/capture/boundary settings. 91 tests and native build passed. Five-case local reviewer comparison plus an isolated full detector-to-editor synthetic joke check passed after correcting over-rejection. These are calibration checks, not a held-out quality benchmark. Details, failures and limits: 19_AI_QUALITY.md.

## 2026-12-11 — 0.2.4 final clip exports

User selected automatic final exports. Seven recorded-video candidates had been held by manual review, not encoder failures. Added source-level export mode, direct queued final creation without fabricated feedback, persistent final playback and accurate final/review counts. All seven retained clips exported to their existing date/channel folder; 1080×1920 H.264/AAC, captions, full decode and HTTP range playback verified. 96 tests and native packaging passed. Installed and running; global automatic export enabled. See 20_FINAL_CLIP_EXPORTS.md for scope and limits.

## 2026-12-11 — 0.2.5 picture quality

Fixed over-enlargement of tiny automatic facecam crops: wider context, 2× enlargement cap accounting for zoom, blurred panel fill and 18 Mbps output default. Compatible normalized recorded downloads skip a redundant encode. Corrected verbose AI review explanations aborting analysis; existing video resumed past the failing window. 101 tests and native build passed. All seven earlier clips re-rendered, full decode/range playback/A/V tolerances checked; prior files and immutable predictions preserved. Installed and running. See 21_PICTURE_QUALITY.md for evidence and source-detail limits.

## 2026-12-12 — 0.2.6 export recovery

Owner confirmed deleted/moved dated folders; old exports were not restored. Added actual output/source existence flags and missing-file UI; made the over-rejecting experimental transcript veto opt-in; excluded rejected candidates from duplicate suppression; clarified event/context boundary prompts. Added bounded recorded-source API ranges and drained downloader stderr through an anonymous file to prevent pipe blockage. Original predictions, human feedback and weights preserved. Automatic exports enabled. Native packaging and 107 tests passed. Fresh captioned export completed through the installed YouTube workflow and was revealed from Clip Library in Finder. Exact evidence, follow-up and limits: 22_EXPORT_RECOVERY.md.

Final follow-up: bounded recorded-video retry completed with two additional automatic exports on December 12. All three fresh files passed decode, dimensions, A/V timestamp tolerances, captions and range playback; original 43 predictions unchanged. See 22_EXPORT_RECOVERY.md and verification JSON.

## 2026-12-12 — 0.2.7 simplified dashboard

Reduced primary navigation to Home, My clips, Activity and Settings. One source form replaces duplicate intake on Home; Customize holds optional controls. Added a playable/searchable final-clip gallery with Ready/To review/Missing files filters, simplified activity cards and focused caption/export preferences. Advanced tools and detailed review remain accessible. Native packaging, signature, startup and installed UI navigation/playback/search/missing-file/file-picker checks passed. Existing quality data and automatic export settings preserved. No new capture/model run. Details: 23_SIMPLE_DASHBOARD.md.


## 2026-12-14 · ClipForge 0.2.8

Built and locally signed the macOS bundle. Checked all four sections, source switching, editor access, playback and Finder. Confirmed three ready clips and seven missing files. Reduced spacing after the first inspection and verified that all three cards and their actions fit at 1280 × 840 on relaunch. No new media jobs or automated suites ran. See [desktop design and verification](24_STUDIO_DESIGN.md).


## 2026-12-15 · ClipForge 0.2.9

Verified the Mac bundle and service version, retried the existing failed YouTube live session and confirmed media growth on disk under the correct creator. No final highlight was verified during the connection check. See [live retry](25_LIVE_RETRY.md).


## 2026-12-16 · Pipeline 2.3.1

Two editorial exports fully decoded. Isolated replay recovered one held selection and prevented its repeat. Fresh automatic live export remains unverified. See [held moments](26_HELD_MOMENTS.md).


## 2026-12-16 — 0.3.0 private macOS package

See [portable Mac build](27_PORTABLE_MAC.md) for changes, observed results and unverified scenarios. A separate local 4B session produced a captioned MP4 from a generated recording. A moved sample reconnected in the library. The installed upgrade reused 9B. No public distribution or automated test suite.

The final ZIP passed extraction with ditto and deep strict ad hoc signature verification on the build Mac. Running the extracted engine against a separate empty HOME returned setup with no model selected. The developer Mac kept the verified 4B files in its app cache and 9B selected. SHA-256 of the local archive is `2247fe4500ea42778aba6320a54dfae1c063df0be1f972f63c8c79ca963764f4`.

## 2026-12-17 · 0.6.0 Social

- Python unittest discovery passed all 174 tests from source (5.147 s) and from the extracted ZIP (5.421 s), including a real generated FFmpeg render and simulated transfers. Both offline Rust tests passed. TypeScript, Vite and the release Tauri build succeeded.
- Checked the production UI in isolated headless Brave at 1240 × 860 and 900 × 710. Tested four manual destinations, two of the same type, the selected browser profile, choosing multiple destinations for a link, saving the overnight source, resetting on file selection and removing a selected account. Tauri calls and initial setup were simulated. A separate real API database held the shortcuts and queued item. The two immediate-start requests were intercepted with intentional 409 responses to verify the payload and prevent a real capture.
- Confirmed create, read, update and delete for a random test-only Keychain item. No browser credentials were accessed. Provider calls and confirmations were simulated. A local Qwen3.5 9B run with a synthetic transcript produced one detection in 18.81 s and editing suggestions in 6.51 s, then generated three platform-specific text sections. This single run is not a throughput benchmark.
- SHA-256 d1891da1648ce27d52ca5c10969b50986674585452f7e87ca655444c129f802b verified for ClipForge-0.6.0-Mac-arm64.zip. All top-level Python service files matched the source after extraction. Verified both extracted and installed app signatures. Upgraded after checking zero active tasks. The installed app reported version 0.6.0, health ready, Qwen3.5 9B resident and empty Social account and delivery lists. The existing completed session and 16 completed jobs were still listed.
- No real account connection or upload took place. The Google desktop client is unconfigured. Commercial release checks remain open. See [Social](32_SOCIAL.md).

## 2026-12-17 · 0.7.0 · Content Groups

- All 184 Python tests passed from source in 6.398 seconds and from the extracted Apple Silicon package in 6.583 seconds. Both offline Rust tests passed. TypeScript, Vite and the Tauri release build completed.
- Coverage included additive 0.6 migration, profile identity changes, multiple groups and destinations, missing profiles, legacy account retention, cross-group rejection, duplicate prevention, failed transfers, archived groups, restored checkpoints and overnight settings. Local and linked source start tests isolated the capture worker. The grouped synthetic FFmpeg export produced an MP4 and matching caption, posting, editing and social metadata.
- Isolated browser checks at 1240×860 and 900×690 exercised the dashboard with a separate SQLite database. Tested two Brave profile choices, two Instagram destinations, selection reset on group change, group lifecycle, source forms and overnight scheduling. Browser launches and native interaction were simulated. Immediate source requests were inspected without starting a real capture.
- Verified the package checksum and strict macOS code signature. With capture, scheduling and delivery idle, backed up 0.6.0 and the database. Installed 0.7.0 and confirmed the running API reported ready. SQLite integrity passed, all previous table counts matched, the existing channel ID and active flag were preserved and all 16 completed jobs were present. Both Brave profiles and Safari were detected. No group or upload was created in the user's library.
- Provider tests used simulations. The Brave profile creation script compiled, but creating a real profile, signing in, uploading to real channels and checking live manual copies remain unverified. No media was sent to a social platform. The build is ad hoc signed for private use.

## 2026-12-19 · 0.7.1 · ClipForge Browser

- A metadata-only request for the reported YouTube video reproduced a human verification challenge. An isolated WebKit probe reached Google's manual verification page. No challenge was completed and no platform video was recorded.
- Native synthetic playback exposed silence in the initial ScreenCaptureKit app audio. The replacement uses Web Audio and an isolated WebKit content world. A 640 × 360 flash and tone test produced H.264 and AAC. The final run measured 4.243 s of video and 4.263 s of audio. Eight corresponding transitions were within 34 ms. These measurements cover the short test sample only.
- The native harness checked playback, mute detection, player geometry and host restrictions with synthetic media. Isolated dashboard testing used a simulated native response. It checked the failed-link and browser controls, group retention and disabled uploads. The packaged Python pipeline accepted the resulting source request and prepared the actual recorded MP4 with both tracks in a test group. Model inference was excluded from that check.
- 185 Python tests and four Rust tests passed. TypeScript, Vite, Tauri and Swift production builds succeeded. The ZIP checksum and extracted app signature passed. The packaged browser matched the installed binary. The installed 0.7.1 service reported ready and SQLite integrity passed with previous table counts intact.
- Remaining checks include user-completed verification, actual YouTube and Twitch recording with permission, long-session audio drift, group site data restoration on restart and first-run macOS permission prompts.

## 2026-12-19 · 0.7.2 · Overnight access checks

- 191 Python tests passed, including six new overnight tests. Four Rust tests passed. The new tests cover challenge wording, rechecking, a blocked link followed by a local job, partial clip counts, cooldown scheduling, duplicate submissions, group retention, disabled uploads and concurrent queue controls.
- An isolated Brave dashboard check used a temporary SQLite library, simulated provider responses and a real synthetic MP4. The UI held a link, released it on successful recheck, held it again, accepted a local replacement, started the queue and paused it. A recording picker response was simulated and no user job was queued.
- These checks did not run an eight-hour production batch or complete a Google verification. A metadata check cannot guarantee future media access.
- Installed 0.7.2 after checking for active work and backing up the database and previous application. The service returned ready with both new endpoints, SQLite integrity passed and all table counts matched. The 191 Python tests also passed with the bundled engine. Test subprocesses generated unsigned Python bytecode in the package. After removing the additional bytecode from the app and archive, the ZIP checksum and strict signature checks on the installed and freshly extracted apps passed. Set PYTHONDONTWRITEBYTECODE=1 for future bundled tests, including subprocesses.

## 0.7.3 · Browser recovery

194 Python tests passed. Tests used simulated accounts and launches to verify channel identity after explicit profile repair, manual account isolation, refusal of profiles owned by other groups and retry after a transient spawn failure. The desktop production build passed. The local preference and installed Brave profile were detected. No external authentication or transfer was tested.

## 0.7.4 · Background clipping

194 Python and two Rust tests passed. A synthetic local MP4 processed without a player retained a non-silent 48 kHz stereo AAC track. A metadata check on the reported YouTube link returned a human verification challenge. No video was retrieved from that link.

## 0.8.0 · Content-aware framing

213 sidecar tests passed in 7.329 seconds. Private Apple Silicon Tauri build, bundling, ad hoc signature verification, installed service health and SQLite quick check passed. Verified three configured work groups and unchanged counts of account and candidate records. No third-party account actions were performed.

Corrected two observed listener switches and a wide opening after a pause. Rechecked the original sections, a controlled two-person exchange, a three-person panel, a performer and judge sequence, individual framing and gaming layouts. See [the test notes](35_CONTENT_FRAMING.md#verification) for timings, the sample source and test scope. Real panel cross-talk, sports, concerts and stage footage still need editorial review. Distribution licensing and notarization remain open.

## 2026-12-19 • 0.9.0

224 sidecar tests passed in 8.079 seconds and both Rust tests passed. The native browser test now runs with a temporary home directory and checks both first-run defaults and work-only Safari choices. Tested the desktop with Playwright and an isolated service. Confirmed the real model file lifecycle using PANNs, a restricted link diagnosis, packaged app readiness, database migration, user work-profile routes and audio/video decode of the available exports. YouTube publication and metrics were tested with simulated provider responses. No live posts or customer training runs were made. See the [verification notes and remaining checks](36_STUDIO.md).

## Desktop redesign · 2026-12-20

Built the TypeScript/Vite frontend and Apple Silicon app. Checked the production frontend in local Chromium at 1280 × 840 and 900 × 680. All five main views fit the minimum width. Switched through the six palettes in both modes, reloaded with system dark and reduced motion, checked all three processing modes, four role controls and seven model entries. Opened the single and multiple clip group picker and cancelled. No upload was submitted.

The preview used local read-only data, extracted thumbnail frames, a simulated Tauri bridge and test video metadata. It did not exercise native playback or inference. The private app passed deep signature verification and the installed service reported ready after restart. All 31 gallery IDs, ratings, export availability flags and model selections matched the previous installation. 24 exports were available. A pre-existing failed job reported transcript timing outside the expected sequence or duration. Its seven finished files were nonempty and present in the gallery. The design update leaves that processing error unresolved.

## 2026-12-21 · ClipForge 0.10.0

- Latest full run with the packaged Python 3.12 runtime and an isolated library passed 275 tests in 15.937 seconds. Both Rust tests passed under `cargo test --locked`. TypeScript, Vite, Tauri release build, local packaging and strict signature verification succeeded. The frontend bundle size warning remains. No new AI weights are required. Pillow is now explicit in the Mac requirements. The package includes Noto Emoji and its OFL notice.
- Reproduced a bad legacy carry from the reported recording. Reconstructed 29 committed sections in scratch. The initial retry reached fresh inference and exposed NumPy word times rejected by an exact type check. Reproduced with the real Whisper model, converted finite native numbers at the adapter, and verified the next sections. The last section revealed a separate 0.25-second discrepancy between whole-second platform metadata and the media. The downloaded final part decoded completely. Preserved the unmodified transfer, verified a copy against it and reused that copy to resume the last section.
- Chromium checks exercised output preferences, mock source submissions, gallery controls, settings, camera edits and captions. On the Mac app, checked switching between Highlights and Short clips, auto timing and optional captions, Settings → Models, a rendered caption sample and the Activity display. The installed preview endpoint rendered the 51-second clip's first dialogue as a muted 4.000-second, 540 × 960 preview at 60 fps. Both missing glyphs were visible. The isolated full export decoded at 1080 × 1920 and 60 fps with a 14.7 ms end difference. Authoritative word correctness still depends on ASR.
- A controlled 126-second horizontal export was decoded frame by frame with and without subtitles. Automated selection on a multi-topic recording and live reconnects used controlled inputs. See [the implementation checklist](37_FULL_VIDEO.md) for remaining human and platform verification. User testing involved no social delivery, account changes or deletion of existing recordings or exports.
- The installed app completed the recovered recording at 3,959.75 seconds across 33 indexed sections. It successfully compared all 16 new event frames and selected one of four new candidates. The resulting passage crosses the boundary at 3,600 seconds. The first export of this passage showed a game with instructions interpreted as a lesson. Added two regressions for contradictory scene labels, protected manual choices, occlusions and other faces. The retained source had a stable camera border in 36 samples. The editor regenerated the passage without discarding the first version. The second export took 53.33 seconds for 158.3 seconds of media. Full decode, equal start times, 4.6 ms end difference, visual samples at 3, 78 and 150 seconds, the gallery URL, byte-range playback and all eight active files passed. Native Activity showed zero active jobs and eight clips ready. The seven missing files in the wider library predate this recovery.

## 0.11.0

[Source queue, short clips, 35B review and verification](38_QUEUE_AND_SELECTION.md)

## 2026-12-26 • Recorded links and routing

317 Python tests passed with the app runtime in 19.713 seconds. Tested actual local HTTP media transfer, seeking offline, FFmpeg rendering and local cleanup with generated fixtures. Private delivery and provider errors were simulated. Verified the installed app signature and launch, restored two queued sources and observed the first transfer. [Detailed results and open checks](40_RECORDING_CACHE.md).

## 2026-12-26 • Editorial and research build 0.12.0

- The complete sidecar regression run passed 336 tests in 22.535 seconds with the staged Python 3.12 runtime. The tests use temporary data and controlled model replies. They exercised feed expiry, manual-copy restoration, account boundaries, permission checks, replay and live queueing, search quota failure, report expiry, held-out evaluation, malformed passage recovery and master retention.
- The TypeScript and Vite build and the Apple Silicon release build passed. A headless Chromium check against the built frontend used simulated routes and Tauri responses. It covered group changes, permission gating, disabling public feeds, the activity summary, refreshing and restoring old copy, and choosing a different title for a simulated handoff.
- The packaged sidecar matched the checkout Python files. A fresh temporary home and database passed in-process route checks for research, reports, content groups, watchlist setup state and learning. Public feed checks returned seven Google Trends terms for India and twenty mastodon.social tags at check time.
- The staged app passed strict deep code signature verification. It is ad hoc signed. Dependency inventory reported 576 entries, including 249 without extracted license files. Distribution review is still needed.
- No production video was restarted or used as a fixture. No real provider key, channel connection, upload, publication, thumbnail generation or new model benchmark was used. The existing 35B queue prevented an installed-app launch check. See [remaining verification](41_EDITORIAL.md).

## 2026-12-26 • Recorded review repair

- Three production tracebacks identified a Pydantic string length error in Review.reason. No transcript or response content is copied here.
- All 43 focused tests passed. The packaged Python runtime passed 340 tests in 22.728 seconds with an isolated home and SQLite database. New tests cover long explanations on primary and shorter-opening reviews, raw cache preservation, unsupported scores and references, verdicts, and resuming until empty.
- The affected JSON schemas compared byte-for-byte equal before and after the prose fix. A read-only replay validated 70 and 41 actual index files and reused 66 and 10 successful model responses without starting another model.
- The updated bundle passed signature verification. A pre-install SQLite backup passed quick_check. The prior 299 candidate IDs and paths, 10 ratings, four social accounts, three groups, social plans, model selection and app settings were unchanged on restart. Groups gained the new voice field with automatic defaults.
- The podcast resumed from candidate 25 of 69 with its verified local recording. The second video remains queued with its original checkpoint. A direct metadata check hit YouTube verification. No media download or upload was performed for that check.
- At 15:34:52, the installed 35B reviewer saved a new decision for candidate 25 and advanced to candidate 26 of 69. It rejected that candidate. This verifies forward progress past the prior error. The 338-character explanation on this live decision was within bounds. The over-limit case was verified separately with controlled responses.

## 2026-12-26 • Category ranking 0.12.1

- 348 Python tests and 2 Rust tests passed. Added eight focused checks including source leakage, reversed validation preferences, draft isolation, context boundaries, reduced review calls and rollback. A first run of the full suite caught a test assuming a duplicate proposal contained a full review. The corrected check locates the actual reviewed proposal and also checks retained neighbor evidence.
- The local reference model reproduced from 24 editorial pairs on 12 sources. It preferred the intended cut in 8 of 8 authored held-out comparisons from four other sources. This does not establish real retention or editorial improvement. A separate opt-in fit produced three inactive personal drafts. No user preference model passed the existing validation requirements.
- A cached replay matched all 184 prior review calls for 69 proposals. See [the measurement notes](42_SELECTION_LEARNING.md). No parallel MLX inference was started. The existing podcast finished with two verified files. The next recording advanced through 35B review during development.
- The release TypeScript, Vite and Tauri build completed. Isolated Chromium checked the inactive draft display, the strength slider and saving zero with mocked endpoints. The signed bundle matched the checked-out sidecar. Its settings routes accepted 0 and 5, rejected 11 and refused personal evaluation while disabled. A simulated structured Qwen vote reached the real packaged ranking model.
- macOS signature checks passed. On isolated app copies the updater refused a busy job and atomically exchanged idle builds with the old version retained. The live installation was deferred. No model weights, creators, accounts, social deliveries or existing media were replaced.

## 2026-12-27 • 0.12.1 installed

The owner requested immediate installation. Stopped the deferred updater, paused recorded review at 33 of 41, backed up the database and both checkpoints, then quit the old app. The two bundles were exchanged atomically. Installed version, signature and packaged ranking file passed verification. The initial launch inherited an isolated test database. Relaunched with a clean environment and verified the original library before resuming the queue. The 301 clip records, 23 rating events on ten clips, nine preference versions, labels, content groups, accounts, browser preferences and model selections matched the backup. Both prior podcast exports were present. All 154 saved response files, 41 indexed windows and the cached recording remained available. Observed the same recorded job running again at candidate 33 of 41, 35B resident and live routing set to 9B. No new Shorts quality comparison was run as part of installation.

## 2026-12-27 • 0.14.0

All 360 isolated Python tests passed. Verified the native desktop tabs, playback byte ranges, a controlled short export, all four public metadata feeds and recommendations on 35 saved records. See [the verification record and outstanding listening checks](44_MUSIC_TRENDS.md). Keyword search used a fixture because no research key was available.

## 2026-12-29 • 0.15.5

Ran 25 targeted tests covering session cleanup, replay end timing, cache validation and overnight access against main and the packaged sidecar. Both passed after adjusting the test fixture to support an existing account approval table. The desktop TypeScript and Vite build, private Tauri packaging and signature verification passed. The installed service reported 0.15.5. A database comparison immediately after restart found identical ratings, account, delivery, export, approval, group, candidate, settings and preference records. See [the checklist](53_SESSION_CLEANUP.md) for the actual file recovery, disposable Trash test and remaining checks.

## 2026-12-29 • 0.15.6

86 focused tests passed on main and in the packaged engine. Component checks passed in both desktop builds. Verified queue ownership and ordering, byte accounting with a local HTTP receiver, stalls and interrupted transfers. Verified the private Mac signature and an idle swap with disposable apps. [Upload progress verification](54_UPLOAD_PROGRESS.md) lists pending native checks.

The combined pre-release run passed all 117 tests on main, including recording recovery, download interruption, session cleanup and upload progress. Verified the installed 0.15.6 signature and service, compared the paused database with the backup, then resumed both source queue entries in order. The recording continued past the saved position. A read-only cleanup preview flagged ungraded clips and protected both selected exports.
