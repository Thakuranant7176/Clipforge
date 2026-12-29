# ClipForge upgrade

[0.15.6 Upload progress and verification](CHECKLIST/54_UPLOAD_PROGRESS.md)

[0.15.5 Session cleanup, recovery and verification](CHECKLIST/53_SESSION_CLEANUP.md)

[0.12.0 editorial tools, verification and pending installation](CHECKLIST/41_EDITORIAL.md)

See [ClipForge 0.10.0 verification and remaining checks](CHECKLIST/37_FULL_VIDEO.md) for the current Mac build, media recovery, editing controls and continuous Highlights.

See the [0.9 studio checklist](CHECKLIST/36_STUDIO.md) for ratings, learning, model management, categories, appearance, link checks, social metrics and file retention. The [Mac guide](MAC_SETUP.md) covers setup and use.

## 0.4.0 results

See the [0.5 local AI checklist](LOCAL_AI_CHECKLIST.md) and [implementation report](CHECKLIST/29_LOCAL_AI_05.md) for the next release. This file preserves the 0.4 results.

Verified results only. Each section records evidence and remaining work.

### UI and UX
- [x] Simplify the main dashboard.
- [x] Simplify nested menus and settings.
- [x] Consolidate advanced settings.
- [x] Implement intelligent default configurations.
- [x] Improve progress indicators and error messages.

### Pipeline and Performance
- [x] Identify and fix the missing clips issue.
- [x] Fix silent processing failures.
- [x] Implement persistent processing states.
- [x] Replace five-minute segments with two-minute segments.
- [x] Implement parallel segment analysis.
- [x] Preserve context across segment boundaries.
- [x] Prevent duplicate clips.
- [x] Optimize memory and resource consumption.

### AI and Visual Detection
- [x] Implement screenshot-based AI visual detection.
- [x] Automatically detect facecam regions.
- [x] Automatically detect gameplay regions.
- [x] Prevent facecam and gameplay overlap.
- [x] Handle dynamic visual layout changes.
- [x] Implement automatic content classification.
- [x] Support gaming and non-gaming videos.
- [x] Implement content-aware highlight detection.
- [x] Improve clip boundaries and narrative completeness.
- [x] Implement content-specific editing strategies.

### Browser and Connectivity
- [x] Investigate and fix Brave connectivity issues.
- [x] Evaluate lightweight embedded browser solutions.
- [x] Implement a reliable browser or authentication integration.
- [ ] Support persistent authenticated sessions where permitted.
- [ ] Implement secure session storage.
- [x] Prepare architecture for future social media publishing.
- [x] Implement livestream reconnection and recovery.
- [x] Test interrupted connections and application restarts.

### Rendering and Quality
- [x] Investigate existing rendering quality problems.
- [x] Improve video encoding and export quality.
- [x] Improve audio quality and synchronization.
- [x] Implement Fast, Balanced and High Quality presets.
- [x] Improve intelligent cropping and aspect ratio conversion.
- [x] Improve caption accuracy and positioning.
- [x] Implement automated clip quality validation.
- [x] Implement automatic correction and bounded retries.

### Feedback and Final Testing
- [x] Preserve feedback collection.
- [x] Improve structured training dataset generation.
- [x] Test gaming videos with and without facecams.
- [x] Test podcasts and interviews.
- [x] Test educational and general videos.
- [x] Test long videos and livestreams.
- [x] Benchmark sequential versus parallel processing.
- [x] Measure rendering quality and resource consumption.
- [ ] Complete regression and end-to-end testing.
- [x] Update documentation.
- [ ] Verify commercial usability.

## Inspection

The smart pipeline has three separate sources of state (checkpoints, quality candidates and export jobs). It renders inline under a global analysis lock, keeps uncommitted live rows in memory, reuses stale clip lists and suppresses the actual exception for many failure types. Model refinement can register a candidate before attaching its asset. One rejected suggestion can block an entire window. Capture and recorded downloads use browser cookie extraction. The renderer assumes a portrait 30 fps target and an overlapping camera fallback. Investigation and tests continue.


### Pipeline phase
The original suite passed 106 of 107 tests. The memory guard was shadowed by a 9B requirement. Corrected the guard order. All 107 existing tests passed after checkpoint, visibility and durable render queue changes. Dedicated workflow checks follow.


### Scheduling and output
The same 107 tests passed after scheduler and renderer changes. A warmed speech and measured-feature run on two sections of a 1080p30 recording took 14.90 s sequentially and 13.13 s with one concurrent segment (11.8% less elapsed time). Peak process RSS was 1005 MiB and peak MLX allocation 1203 MiB in this process. This excludes Qwen, capture and rendering. Shared MLX operations remain serialized. See ai-sidecar/benchmark_segments.py.


### Integrated checks on the development Mac
107/107 regression checks passed after the changes to analysis. A clean Brave test profile exercised the compiled React UI against an isolated FastAPI instance. The test bridge supplied the native workspace and port. Create, optional controls, Auto detect, settings, activity and clip library passed at 1220 px. A 730 px layout initially overflowed and passed after the header fix. The library reported two ready files, matching the disk and database.

Local Qwen3.5-4B with MLX and Whisper read a gameplay frame and transcript. A spoken interview and a tutorial (Mac voices with a test pattern, 720p29.97) were classified as podcast and education. Automatic H.264/AAC portrait exports ran in 4.46 and 4.89 seconds for 22.305 and 26.905 seconds of output. These are render timings only. A short synthetic fixture does not measure editorial quality across real shows. The 107 tests include carry-over, duplicate suppression, interrupted queues, fixed camera geometry, ten simulated recovery cases and feedback consent. The recovery tests use a controlled clock.

Eight-second 1080p30 source renders passed full decode and timing checks in Fast square (720×720 in 1.16 s), Balanced portrait (1080×1920 in 2.24 s) and High Quality landscape (1920×1080 in 2.11 s). Both streams began at zero and lasted eight seconds. These measure timestamps, dimensions and throughput. Perceptual quality, lip sync and word accuracy still need broader human review.

External Brave profile reads were a failure point. Removed them and disabled extractor configuration files. Tested that legacy flags are ignored. Embedded Google sign-in is restricted. Browser login is now delegated to the default browser. Public access and local recordings are separate from account sign-in.


### Restart, export and framing verification
An end-to-end test revealed a 21-microsecond phantom segment, Whisper tokens ending 0.88 seconds beyond the recording, and a Qwen score key outside the known dimensions. The segment scheduler now absorbs tails up to 100 ms. Only automatic ASR padding up to two seconds can be discarded or clipped at a real media edge. Invalid manual timestamps still fail. Extra score names are ignored and the validated ratings are retained. The two failed jobs resumed from disk on the next service start. All four test sources then had a completed export and the UI listed four ready files. The two gameplay jobs intentionally reused overlapping input for test purposes. Deduplication is within a session.

A local HLS replay served over loopback exercised the recorder, FFmpeg segmentation, start-date folder, saved ledger and interrupted checkpoint reload. The replay used a local resolver and five-second test segments. The production scheduler was separately exercised with 120.000021 s and 240.010667 s files. No authenticated or external stream was used. WebKit embedding was evaluated against the official Google native-app rules. Creator dashboard launch uses a fixed HTTPS allowlist with a passing Rust test. The default browser owns sessions. There is no connection claim or password handling. Draft-only metadata has a versioned clip reference and an optional list of provider and account references. No publication or scheduling service runs.

A 20-second gameplay transition fixture changed from a visible camera to gameplay only. The render passed duration and A/V checks. Frame inspection showed one isolated camera before the transition and full gameplay after it. An overly tall screenshot box and repeated blurred face were corrected. A later render passed inspection again. Detection remains an estimate. The 16 GB scheduler limits speculative work to a single window and serializes MLX inference. The long-duration thermal test remains open.

At this phase the suite passed 123/123 checks, including the new file move, crash recovery, deduplication, rejection, origin, transcript, draft, framing, feedback and single software retry cases. Feedback dataset schema 2 excludes reviews without training authorization and separates commercial permission. One Rust test passed. The UI smoke test passed again with four completed clips.


### Final local test scope
127 Python tests and one Rust test passed. The final long-file test covered 31 windows in 3,720 seconds of synthetic silent input. The HLS test used a local replay. The recorder and saved ledger passed again after enabling fragmented recording. A truncated test recording yielded 6.037 seconds of playable complete fragments without modifying the damaged input. The production 9B engine made a 12.31-second educational selection and rejected an overlapping candidate. The packaged preparation benchmark measured 15.15 s sequentially and 10.99 s with one lookahead, a 27.4% reduction in this run. See [release notes and file inventory](CHECKLIST/28_UPGRADE_04.md) and [Mac setup](MAC_SETUP.md).

### Open items
- Persistent ClipForge account sessions and secure in-app credential storage remain open. The browser retains its own sign-in. Registered provider applications, approved scopes, callback handling and token revocation are needed for app-side accounts. ClipForge does not read external login data.
- Complete end-to-end coverage remains open. Local capture, local inference, export, recovery, UI and packaging passed in the stated test scope. Real provider sign-in, real sustained multi-stream outages, broad editorial quality and a clean independent Mac installation remain unverified.
- Commercial release remains open. The private app is ad hoc signed. Developer ID signing, notarization, licensing and distribution review, platform approval where applicable and release testing are outstanding.


### Installation
Verified the extracted ZIP, installed app signature, source module equality and running version 0.4.0. The default browser handoff and model setup required no local credentials. An isolated empty home directory offered the two models with automatic export and two-minute defaults. Local artifacts and limitations are recorded in [the release report](CHECKLIST/28_UPGRADE_04.md).

## Social follow-up · 17 December 2026

- [x] Verify multiple named destinations, browser routing and source selection in the local app workflow.
- [x] Generate platform-specific post text and captioned media, then exercise cleanup and source protection on synthetic files.
- [x] Verify the private-only Social transfer request, channel checks, interrupted transfers and per-account cleanup conditions with simulated providers.
- [x] Exercise app-owned macOS Keychain storage with disposable test data.
- [ ] Verify real YouTube private delivery and reconnect with registered OAuth credentials. This private build has no configured Google client.
- [ ] Verify manual Instagram and Twitch delivery with eligible accounts. Automatic durable private drafts are unavailable through the evaluated platform interfaces.

See [the implementation and remaining checks](CHECKLIST/32_SOCIAL.md).

## Content Groups · 0.7.0 · 17 December 2026

- [x] Create, rename, archive, restore and delete brands in Social → Groups. Preserve existing account assignments on upgrade.
- [x] Detect available browsers and Brave profile directories. Check profile identity, local aliases, missing profiles and duplicate bindings.
- [x] Save one group per source and enforce group membership in selection, rendering, upload and cleanup. Test separate groups, same-platform accounts and restored queue configuration.
- [x] Render synthetic footage into a dedicated brand folder with matching IDs in generated companion files.
- [x] Exercise private channel checks, manual handoffs, failures, duplicate prevention, restart handling and verified cleanup with simulated services.
- [x] Verify the packaged application starts after upgrading the existing database. Check row counts, account identity and database integrity.
- [x] Document group setup, Brave profile creation, OAuth, manual destinations and privacy in the [setup guide](MAC_SETUP.md).
- [ ] Confirm creation of a new Brave profile through the live macOS menu and automatic discovery. The menu script compiled. No profile was created on the user's Mac.
- [ ] Complete a fresh Google grant, private transfer, processing and remote verification on an authorized test channel.
- [ ] Exercise Instagram and Twitch with eligible signed-in accounts and manually confirm durable copies.

See the [Content Groups guide](CHECKLIST/33_CONTENT_GROUPS.md) and [test record](CHECKLIST/08_TEST_RESULTS.md).

## ClipForge Browser · 0.7.1 · 19 December 2026

- [x] Reproduce the downloader's human verification response and check access to the manual site challenge.
- [x] Exercise browser source selection and failed-link recovery in the isolated dashboard.
- [x] Record an unmuted synthetic player and measure visible crop, audio and timing.
- [x] Check local import and group isolation with uploads and export cleanup off.
- [x] Verify the packaged app, upgrade backup, installed service and existing database.
- [ ] Check site verification and playback with the user present. No account challenge was automated.
- [ ] Test longer authorized YouTube and Twitch playback, profile persistence and audio sync on other Macs.

See [ClipForge Browser](CHECKLIST/34_SOURCE_BROWSER.md).

## Overnight access · 0.7.2 · 19 December 2026

- [x] Check queued links on request without using browser credentials.
- [x] Hold restricted recordings, retain partial results and continue the next source in scheduler tests.
- [x] Exercise the queue with an active YouTube cooldown and a local file.
- [x] Test a successful recheck and replacement by a new local file with uploads disabled.
- [ ] Observe a full unattended overnight run with real authorized sources and a provider challenge.

## Browser recovery · 0.7.3

- [x] Test same-profile launch retries, missing profile repair and group isolation with simulated accounts.
- [ ] Verify new customer setup, browser updates and Google sign-in on additional Macs.

## 0.12.1

[Recorded short selection, local training and pending checks](CHECKLIST/42_SELECTION_LEARNING.md)
