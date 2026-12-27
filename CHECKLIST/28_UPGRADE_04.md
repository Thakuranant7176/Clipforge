# ClipForge 0.4.0 • Private Apple Silicon release

16 December 2026 · [Upgrade checklist](../UPGRADE_CHECKLIST.md) · [Installation and daily use](../MAC_SETUP.md)

## What changed for users

Open ClipForge, choose a model on first use and add a recording or supported public link in **Create**. Each new recording uses two-minute analysis windows with shared context. The app selects complete moments and exports automatically by default. **My clips** shows finished files, review items and moved files separately. **Show in Finder** selects the actual MP4. The folder layout remains `~/Clips/YYYY-MM-DD/Creator--channel-id/`, with a stable shortened identifier. Each session keeps its local start date across midnight and reconnects. The existing storage root can be changed in Advanced Settings.

**Options** allows content and framing overrides. Keep Auto detect for general use. Use **Settings** for output shape, quality, captions and export mode. **Settings → Advanced Settings** groups storage, account dashboard links, source profiles, detailed highlight controls, legacy manual tools, health and Model Lab. **Activity** shows analysis progress, export progress, retry actions and connection problems. A source can finish with zero qualifying highlights. Find the reason on its Activity card.

## Investigation and fixes

| Failure or risk | Change and verification |
| --- | --- |
| Source checkpoints, database candidates and export jobs could disagree. A saved section is raw footage. A stale generated-file list survived moved files. | Source status reconciles each session's candidate rows, final export jobs and nonempty files. The gallery excludes unfinished candidates. Retained sources, review decisions, crash recovery at publication and relinking are tested. |
| Analysis blocked behind rendering. A crash during capture could leave closed rows outside the checkpoint. | Automatic export uses the durable local worker. Source context and cursor commit before cleanup. The live recorder keeps its own atomic ledger. Resume checks that footage belongs to the session. A failed job keeps the source and reason. |
| A 120.000021-second recording failed on a tiny second FFmpeg command. | The last real segment owns tails of up to 100 ms. Window timestamps are anchored to the next actual source start so carry padding cannot accumulate. A regression covers the corresponding 240.000021-second case. |
| Whisper produced two trailing tokens beyond a window. Digital silence produced spurious words. | Clip or remove at most two seconds of ASR edge padding before validation. Retain strict manual timestamp validation. Skip ASR on measured digital silence. |
| Model replies could contain unsupported ratings, copied metadata or a malformed neighbor. This stopped an entire video. | Discard unknown rating dimensions and exact top-level input echoes outside the schema. Keep valid independently checked nominations. Retry invalid JSON once and expose a reason on failure. The prompt separates spoken ideas from gameplay outcomes. |
| Single-frame classifications could select a screen as a camera. Fallback crops repeated the face. | Check Qwen boxes against YuNet face tracks. Use stable regions, independently crop the main view and inset, and keep the full source when exclusion removes too much detail. Use an ambient color fill. No recovery of occluded pixels is claimed. |
| Fixed frame rate, scaling and interrupted rendering risked weak or inaccurate outputs. | Preserve compatible whole-file inputs without a lossy intermediate encode, honor fractional source rates up to 60 fps, cap automatic foreground enlargement, preserve one source clock, check start/end timing, decode output before publication and retry encoding errors once in software. Failed exports remain available for review. |
| Brave cookie decryption depended on the external profile and Safe Storage prompt. | Ignore retired flags, disable downloader configuration imports and use the default browser for the two official creator dashboards. Browser account state never moves into the download process. |

## Architecture and limits

Each session has a saved cursor, start date, quality snapshot, optional carry and connection state. A system-wide slot can prepare one later segment concurrently. CPU load, estimated available RAM, Metal working-set headroom, thermal throttling and disk space can disable this. Downloads, the recorder, local evidence extraction and the render worker have separate lifetimes. MLX calls use one worker on this 16 GB machine. A new window normally carries 30 seconds. Unresolved moments can retain more context up to a ten-minute safety limit. Existing interrupted recordings preserve the original cadence. Discontinuities cannot be joined into a single event. Duplicate suppression works within each session. Starting the same recording in a fresh session is an intentional new run.

The existing [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) and [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) support vision. A representative local frame, audio peaks and excerpts inform each window. The system can also fall back to transcript cues. Detected roles include speakers, shared screens, subtitles, facecams and gameplay when supported by the evidence. Automatic camera sampling uses up to 36 frames per clip and at most four stable runs. A manually edited layout is fixed. Very fast changes, overlapping commentary, multiple speakers, HUD details and poor lighting need human review. Selection remains speech-led. Silent action alone cannot reliably produce a complete highlight. Model scores are internal selection signals, never predictions of popularity.

The app uses the default browser to open the creator's platform. Embedded WebKit would duplicate session state and can hit [Google's embedded-user-agent restriction](https://developers.google.com/identity/protocols/oauth2/native-app). ClipForge stores no passwords, OAuth tokens or session cookies. Browser sign-in does not give ClipForge authenticated media access. Use permitted local files for restricted recordings. Future account integration needs registered provider applications, an approved redirect, scoped consent, secure OS storage and revocation. See [Twitch's authorization flows](https://dev.twitch.tv/docs/authentication/getting-tokens-oauth/). A local versioned posting draft has a clip ID, revision, title, description, hashtags and optional provider/account references. No automatic posting or scheduler is enabled.

Review and training are independent. Schema 2 dataset export requires explicit local training authorization and carries separate commercial-use permission. It keeps source-grouped splits, approval/rejection, corrected boundaries, caption and classification corrections, original and edited crop/layout data and regeneration counts. Posting drafts and local output folders are excluded. Model Lab remains a separate, explicit operation. The new classification and caption records are for future use. No weights change after feedback.

## Tests and measurements

The test machine is a 16 GB Apple Silicon Mac. Isolated work folders and SQLite databases kept test exports out of the user's library.

- The original suite passed 106 of 107 checks. The Model Lab resource guard had the wrong precedence. The original 107 passed after correction. All 127 expanded Python checks passed. Coverage includes file moves, missing and empty outputs, duplicate jobs, checkpoint recovery, clock-driven outages, invalid model replies, ASR padding and silence, content-aware layouts, consent and bounded encoder retry.
- The Rust creator-dashboard allowlist test passed. TypeScript, Vite production compilation and the Tauri release build passed. A disposable browser context used the compiled UI, a native bridge test double and a running local sidecar. It exercised Create, Options, Activity, My clips, Settings and Advanced Settings at desktop width and checked narrow-window overflow. A narrow header overflow was corrected.
- With Qwen 4B and Whisper, a recorded gameplay excerpt, an overlapping four-minute source and two synthetic spoken fixtures produced four visible captioned MP4s in separate test sessions. The speech fixtures used a test pattern and macOS voices for an interview and a tutorial. They test routing and selection without testing real multi-camera interviews. After a service restart the two completed exports remained available and both failed gaming sessions resumed successfully. The generic library showed all four results.
- The HLS test fed a local HTTP replay through the recorder with a local resolver. It used short test segments to exercise closure and checkpoint reload. Ten simulated outage scenarios separately test transient retry timing, the deadline, stable recovery, manual cancellation, permanent failures and queue pressure. This does not establish availability of a particular platform or stream.
- A 20-second gaming fixture transitioned from an inset camera to a cropped no-camera scene at ten seconds. Output sampled at five and 15 seconds showed the expected two layouts. The second pass took 3.13 seconds and produced a 20.005-second 1080×1920 MP4. Lip sync and semantic completeness still need human review.

| Measured operation | Result |
| --- | --- |
| Warmed 1080p30, two 120-second sections, serial ASR and measured features | 14.896 s |
| Same source with one additional preparation slot | 13.133 s, 11.8% less elapsed time in this run |
| Peak RSS and peak MLX allocation reported by that process | 1005 MiB and 1203 MiB, separate counters |
| Eight-second Fast square, Balanced portrait and High Quality landscape tests | 1.16 s at 720×720, 2.24 s at 1080×1920 and 2.11 s at 1920×1080. Both streams started at zero and lasted eight seconds. |
| Interview and tutorial renders at 720×1280 from 720p29.97 | 4.46 s for 22.305 s of output and 4.89 s for 26.905 s of output |

The benchmark was repeated after moving measured features ahead of transcription for the silent-window check. The packaged engine took 15.150 s sequentially and 10.993 s with the preparation slot on the same warmed inputs (27.4% less elapsed time). The peak process RSS was 1060 MiB and peak MLX allocation 1203 MiB in this second run.

Qwen 9B initially copied input metadata into an otherwise valid response. Removing matching echoes and requesting compact output allowed a 12.31-second tutorial selection to render. One overlapping nomination was suppressed. The resulting 1280×720 H.264/AAC file has an approximately 29.97 fps video track. The MP4 audio track reported a padded duration of 12.405 s, while decoding yielded 12.31 s. Audio waveform cross-correlation against source at seconds 1, 5 and 9 measured a 0.125 ms absolute offset at 8 kHz in the 4B and 9B educational test exports. Caption events and rendered words were inspected. This measures those examples only.

These are individual development runs. The preparation measurement excludes capture, Qwen and rendering. Render times exclude highlight analysis. They do not measure a complete session's memory footprint or promise a speedup on other machines.

## Release verification

- A low-frame-rate 62-minute silent video was processed in 31 two-minute windows. Before anchoring each carry to the next source timestamp, the final counter rounded up to 3,721 seconds. The repeated run ended at exactly 3,720 seconds and reported why no speech-based highlight was selected. This tests progress, carry, storage cleanup and rejection on a long file. It does not measure sustained inference on 62 minutes of speech.
- Local HLS recording passed again with fragmented MP4 capture. A real test recording truncated partway through a fragment contained 3,150,198 bytes of complete media boxes. Retry recovered 6.037 seconds of fully decodable audio and video while leaving the truncated original intact. Incomplete fragments and older unfinalized MP4s without a usable media index cannot be reconstructed this way. A restarted job shows Capture interrupted in place of a stale connection indicator.
- The packaged 9B model repeated the educational export in 2.13 seconds of render time with matching waveform offsets. A temporary empty home folder selected no existing profile, offered both model choices and loaded automatic export defaults. This used the same machine. The creator browser test verifies the local handoff allowlist. It does not certify an OAuth integration or provider availability.

## Changed files

- Under `ai-sidecar/`, new files are `pipeline.py`, `scheduler.py`, `benchmark_segments.py`, `context_ai.py`, `export_checks.py` and `tests/test_upgrade04.py`.
- Source and state changes touch `smart_capture.py`, `live_capture.py`, `recovery.py`, `job_queue.py`, `quality_store.py`, `quality_api.py`, `editor_api.py`, `model_lab.py`, `server.py`, `browser_session.py` and `tests/test_browser_session.py`.
- Analysis and output changes touch `directors.py`, `held_moments.py`, `evidence_cache.py`, `quality.py`, `auto_framing.py`, `editing.py`, `render_engine.py` and `feedback.py`.
- Under `desktop/src/`, changes touch `App.tsx`, `LiveCapture.tsx`, `StudioClips.tsx`, `ClipEditor.tsx`, `ProcessingQueue.tsx`, `QualityControl.tsx` and `Studio.css`. Native and version updates are in `desktop/package.json`, `desktop/src-tauri/src/lib.rs`, `Cargo.toml`, `Cargo.lock` and `tauri.conf.json`.
- Documentation includes the root checklist, README, Mac setup, AGENTS and current-release references in the project memory index and numbered documents 00–10.

## Dependencies and distribution

No new paid API, mandatory model, external browser profile or separate customer installation is required. Existing MLX-VLM, MLX Whisper, OpenCV YuNet, Pillow, FFmpeg, FFprobe, yt-dlp and Streamlink are used. Pillow is present in the packaged Python environment. The first model selection downloads pinned local weights. The model choices use around 3.55 GB or 6.46 GB with Whisper. Playwright Core was used only for development verification.

This is an ad hoc signed private build. Public release still requires Developer ID signing, notarization, a clean-machine installation test, third-party license and redistribution review, platform access review, broader accessibility and real-content testing, a sustained multi-stream thermal test, and a release and update process. See [build procedure](27_PORTABLE_MAC.md). The package excludes the user's media, preferences, database and downloaded weights.


## Installed artifact

The 0.4.0 ZIP was extracted and the bundled app passed macOS deep, strict code-signature verification. The app was installed over the private build, launched, and verified against its loopback health, model, feature settings, session, and library endpoints. The 28 installed Python modules match the repository sources. The selected model was Qwen3.5-9B with both model choices available locally. Verification is for the ad hoc signature only.

Archive `ClipForge-0.4.0-Mac-arm64.zip` has SHA-256 `1dd716747b7d514ad6c65d185c2ebeca40a421f1af4d5f20ca7c2e2dea1e1e6a`.
