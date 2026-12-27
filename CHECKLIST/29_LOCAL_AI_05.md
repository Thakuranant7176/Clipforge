# ClipForge 0.5.0 • Local AI and overnight processing

Private Apple Silicon build • 16 December 2026

[Implementation checklist](../LOCAL_AI_CHECKLIST.md) · [Mac setup](../MAC_SETUP.md) · [Earlier pipeline audit](28_UPGRADE_04.md) · [Third-party notices](../packaging/THIRD_PARTY.md)

## Running this build

Open **ClipForge.app** from Applications. In **Create**, use **Choose video file** or paste a supported YouTube or Twitch link. Start with **Balanced → Find clips**. Use **Start live clipping** for a live source. The app downloads missing weights on first use. The Python engine, media tools and inference libraries are bundled. AI inference runs on the Mac without a paid API.

For multiple recordings, select a mode per recording and use **Queue for later → Run for → Start queue**. The default is eight hours. Leave ClipForge running, plugged in, with the lid open. An active queue prevents idle sleep. A pause or time limit takes effect at a checkpoint, so the current segment and its exports can finish after the deadline. Reopen the app after a crash. A running queue can resume from its saved state while its deadline is valid. Start it again if the time limit has passed. The app does not start itself after a reboot.

**Activity** shows the queue summary, failed jobs, fallback messages and rejections. **My clips → Ready → Show in Finder** selects a finished MP4. The default location is `~/Clips/<start date>/<creator and identifier>/`. Each stream retains its start date across midnight. **To review** holds candidates needing a decision. **Missing files → Find moved clips** can reconnect uniquely named files in a folder you choose.

On the installed app, six older exports were available and seven prior records had missing files. The missing media were previously moved or deleted. Recovery requires a matching file, backup or usable source. The tests used separate databases and output directories. They did not add samples to the user's library or reduce the saved acceptance threshold of 75. Automatic local export remains on.

## Findings and changes

| Problem | Cause and change | Verification |
| --- | --- | --- |
| A processed window could yield no visible MP4 | Recording, selection, review and completed output are different stages. The existing export path stages and commits actual files. The updated analysis reports rejected selections, unavailable evidence, retries and the models used. | The real gaming run finished with an explicit rejection. A separate export appeared on disk with a matching database record. |
| Audio ended early on a trimmed composition | Timestamps after the trim, concatenate and loudness filters could give a shorter audio track with either encoder. Rebuild audio timestamps from the sample count at 48 kHz following normalization. | The 3.5 s fixture previously contained 3.019 s of audio. Both tracks measured 3.5 s after correction. |
| Extra image degradation | An unchanged local original was available, but the render used the intermediate analysis window. Check the original file identity and map the timeline back to it. Use the retained footage if the original changed. | Direct source, changed source and a real VideoToolbox export were checked. |
| Silent footage could lose important events | Speech-only eligibility excluded nonverbal moments. Timed visual and acoustic cues can now support a candidate without speech. Unsupported events are rejected. | Tests covered evidence requirements and a genuine video-only export. A blank silent fixture was rejected. |
| A moving face could leave its crop | A single representative detection did not cover the face's movement. Use the central 90% of sampled positions to fit the camera region, exclude it from gameplay and preserve the whole frame if uncertain. | Moving box and overlap tests passed. Three frames of the inspected gaming export were checked. |
| A restored job could fail or retry incorrectly | Some saved fallback lists were null. Empty predictions could arrive as an unwrapped list. Normalize known empty forms and keep malformed output distinct from a valid rejection. | Restart, malformed response and null checkpoint tests passed. |
| Faulty model files or incorrect cache provenance | Size checks alone could miss changed bytes. Verify files against pinned digests and include the actual speech model in the evidence cache key following fallback. | Same-size corruption, fallback and hash checks passed. |

## Inference and operating modes

| Mode | Speech and visual analysis on the tested Mac | Selection and export |
| --- | --- | --- |
| Fast | Whisper Small and Qwen3.5 4B | Single boundary pass, lighter editing, 720p target |
| Balanced | Whisper Large V3 Turbo and the selected Qwen3.5 model, here 9B | Default second boundary check and saved export settings |
| Maximum Quality | Turbo and Qwen3-VL 8B for visual analysis | Detailed evaluation, 9B reasoning on this Mac, second boundary pass and High Quality export |

The manager inspects available memory, CPU, Metal working set, disk type and free space. Dense models use 4-bit weights, with context budgets of 4,096 or 8,192 tokens. Smaller machines use the lighter path. A custom adapter keeps its compatible base model. A serialized MLX worker unloads large models between stages. A failed model check can select a compatible alternative or produce a visible setup error. Session records and render reports preserve model choices and fallback notes.

Seven model entries have pinned revisions, file sizes and digests. Large files use SHA-256. Git objects use their Git blob hash. Missing or corrupt files are fetched from the specified public revision, checked and retried with a fresh download. Changes to model versions require a reviewed manifest update. Model downloads contain no user footage. No separate inference server installation is needed.

| Model | Approximate download if absent |
| --- | ---: |
| Qwen3.5 4B or 9B | 3.06 GB or 5.98 GB |
| Whisper Small | 0.48 GB |
| Whisper Large V3 Turbo | 1.61 GB |
| PANNs CNN6 | 0.024 GB |
| Qwen3-VL 8B | 5.78 GB |
| Optional Qwen3.6 35B-A3B | 20.43 GB |

The base installation includes one Qwen choice and Whisper Small. Allow additional room for working files. The optional 35B model was downloaded and tested on this Mac and remains cached. The engine now explicitly pins the previously bundled Torch 2.15.0 and SafeTensors 0.8.0. The tested runtime also includes MLX 0.32.5, mlx-vlm 0.8.0, mlx-whisper 0.4.3, OpenCV 5.1.0.95 and FFmpeg 9.1.

### Expert streaming

**Settings → Advanced Settings** offers a local benchmark where RAM, the Metal budget and SSD detection permit it. The loader keeps shared layers resident, reads selected expert rows from memory-mapped SafeTensors and uses a byte-limited least-recently-used cache. It preserves BF16 values and performs grouped 4-bit matrix operations. Prompt processing is chunked to limit temporary memory. The qualification process runs separately, with memory limits, a reserve check and a 100-second watchdog. A fingerprint ties the result to the model revision, loader, runtime, device and memory budget.

Maximum Quality requires at least 8 generation tokens per second and a passing memory check. We have no measured quality advantage that would justify the proposed 5-token exception. This Mac ran below both thresholds. The 35B path stays disabled here. The benchmark confirms the loader can generate, without establishing production throughput on longer prompts or other Macs.

### Detection and scheduling

Each new window covers 120 seconds. The prior window normally contributes 30 seconds of context. Pending moments can retain more footage, up to the existing ten-minute limit. Overlap and time checks limit repeated selections. The two-minute step does not set the final clip length. For recordings, one preparation worker can extract the next window's CPU features and audio events while MLX evaluates the current one. System load, memory, Metal usage, storage and supported thermal indicators gate that worker.

PANNs CNN6 runs on CPU with two threads, using six-second samples every three seconds. It supplies time-linked evidence such as laughter, shouts, applause, crowd sounds, gasps and impacts. These signals alone cannot establish how entertaining a scene is. Selected visual peaks get before, current and after frames, normally three seconds apart. The reasoning stage considers timed words, measured audio, PANNs and visual evidence. It scores available dimensions including hook, context, emotion, entertainment, information and completeness. Auto classification and manual content overrides remain available. No training runs after an individual decision.

The overnight scheduler uses SQLite, one recording at a time, an active-source uniqueness check and the existing per-window checkpoints. It checks available resources between segments, avoids scheduling new work under pressure, and retries recoverable failures twice after 30 and 60 seconds. Authentication and rate-limit failures require attention. Live sources stay in the separate live capture workflow. No capture, render or overnight job can authorize a post.

### Export checks

Final exports use the original local source where safe, otherwise the retained segment. The renderer checks geometry, frame rate, duration, audio presence and stream timing. It checks caption bounds, decodes the complete file and checks excessive black or silent intervals. A source with genuinely absent audio can produce a video-only clip without fabricated captions. Recoverable encoder failures can retry in software. A per-edit `quality.json` records source choice, encoder, timing, caption word count, model decisions and decode status. Quality checks cannot certify dialogue accuracy, artistic framing, lip sync throughout a clip or whether a joke lands.

## Measured results

Apple M5, 10 CPU cores, 16 GB unified memory, roughly 1 TB SSD and a 12.7 GB recommended Metal working set. Timings are individual local observations. Memory columns distinguish MLX allocations from process resident memory. No inference speed or clip yield is guaranteed.

| Test | Result |
| --- | --- |
| Fast, 13.196 s narrated teaching fixture | 21.1 s to one captioned MP4, peak MLX 4.18 GB |
| Balanced, same input | 41.5 s to one captioned MP4, peak MLX 7.18 GB |
| Maximum Quality, same input | 43.7 s to one captioned MP4, peak MLX 7.14 GB |
| Transcription only | Small took 1.28 s and Turbo took 2.17 s. The text matched across 43 timed words. |
| PANNs | Speech probabilities ranged from 0.73 to 0.80 on four hops. Other classes need a labelled accuracy study. |
| Sequential evidence preparation, two looped 120 s windows | 38.754 s and peak process RSS 2,699.8 MiB |
| Overlapped evidence preparation, same windows | 37.246 s and peak process RSS 3,050.9 MiB. Elapsed time decreased 3.9% and memory increased about 351 MiB. |
| 35B SSD test | 5.85 s for shared layers. The 16-token test took 22.115 s including prompt processing. Generation alone reached 1.77 tokens/s. Peak MLX 4.01 GB, peak RSS 5.40 GB, cache 1.57 GB, 47,258 reads and 36,658 cache hits. |

The mode runs used synthesized narration and a specified educational content type. They excluded service startup and downloads. The segment comparison excluded full Qwen evaluation and rendering. These comparisons measure elapsed time and memory. They do not rank creative quality.

**Gaming sample.** A permitted 300.02 s recording completed in 151.0 s with Balanced and automatic classification. The three analysis windows opened at 0, 90 and 210 seconds with shared context. Each was classified as gaming with two timed visual observations. Candidate scores were approximately 71.3, 65.4 and 66.7. None met the saved minimum of 75. A separate threshold of 70 still yielded no accepted output after penalties. This is evidence of conservative selection on one source. More labelled examples are needed to measure missed highlights.

**Isolated export inspection.** A diagnostic run on the first 120 seconds used a separate threshold of 60. It took 89.6 s and produced a 13.611 s MP4 from the original at 1080 × 1920, 30 fps via VideoToolbox with 18 timed caption words. The audio and video began together and ended 10.6 ms apart. Full decode passed. Sampled frames showed a separate camera and gameplay view. The small camera used blurred margins to avoid enlarging it beyond its source detail. This test validates export mechanics. It does not demonstrate publishable yield at the normal threshold.

**Recovery.** An isolated queue process was forced to exit during analysis and restarted against the same database. It completed one narrated export and rejected one silent flat-color video with an explanation. There were no duplicate exports, pending tasks or failures. A full eight-hour run achieving four to five human-approved clips remains unverified.

**Regression and packaging.** The 0.4 baseline passed 127 Python tests. All 145 Python tests passed in the upgraded tree and again with the extracted package. One Rust test passed. TypeScript, Vite and Tauri production builds completed. The browser smoke test used an isolated real service and a simulated Tauri bridge at 1220 × 820 and 730 × 840. It exercised the mode selector, queue add and remove, Settings, Activity, My clips and saving two provider-specific reviews. Packaging, archive checksum, deep strict ad hoc signature verification and launch from Applications passed on this Mac. The installed app reported the 9B model ready and an empty overnight queue. Network interruption tests used controlled inputs. No fresh end-to-end external livestream or live platform upload was tested in this release.

## Review and social accounts

Use **My clips → Prepare a post** to save local titles, descriptions and hashtags by destination. A SHA-256 digest binds the review to the exact export. YouTube Shorts, Instagram Reels and TikTok have manual browser handoff. The user selects the file and posts on the destination website. No passwords or external-browser cookies are read.

A separate YouTube path requires a registered desktop client, a matching saved review, explicit action and native confirmation. It supports private upload or a specific public release time. The system browser flow uses PKCE and loopback state validation with an in-memory access token. There is no stored refresh token. This path is **disabled in the shipped configuration**. It requires an operator-supplied `CLIPFORGE_YOUTUBE_CLIENT_ID` and, if needed, `CLIPFORGE_YOUTUBE_CLIENT_SECRET` outside the project. Tests simulated the provider. No account was connected or content transferred. Direct Instagram and TikTok uploads, automated multi-account management and live provider approval are outstanding. See [Google desktop authorization](https://developers.google.com/identity/protocols/oauth2/native-app), [YouTube video status](https://developers.google.com/youtube/v3/docs/videos) and [TikTok upload integration](https://developers.tiktok.com/doc/content-posting-api-reference-upload-video).

## Distribution limits and remaining work

- Keep this ZIP private. It has an ad hoc signature. Developer ID signing, notarization and clean-machine onboarding on another Mac are outstanding. The MLX runtime currently targets Apple Silicon. Windows and Linux inference backends have not been shipped.
- Upstream model metadata lists MIT for [Whisper](https://huggingface.co/openai/whisper-large-v3-turbo) and Apache 2.0 for [Qwen3.5 4B](https://huggingface.co/Qwen/Qwen3.5-4B), [9B](https://huggingface.co/mlx-community/Qwen3.5-9B-4bit), [Qwen3-VL 8B](https://huggingface.co/mlx-community/Qwen3-VL-8B-Instruct-4bit) and [Qwen3.6 35B-A3B](https://huggingface.co/Qwen/Qwen3.6-35B-A3B). Check notices and use terms for the exact conversions before release.
- Resolve the PANNs conversion history and attribution. The [converted checkpoint](https://huggingface.co/nicofarr/panns_Cnn6) lists Apache 2.0, [upstream code](https://github.com/qiuqiangkong/audioset_tagging_cnn) lists MIT and [original weights](https://doi.org/10.5281/zenodo.3987831) carry CC BY 4.0 attribution. The preliminary model review does not clear the product for redistribution.
- The bundled FFmpeg reports GPL v3 or later. Review corresponding source and distribution requirements for the exact FFmpeg binaries, Mutagen, pycountry and all shipped components. See [FFmpeg licensing](https://ffmpeg.org/legal.html). The bundle's `Contents/Resources/Engine/Notices` inventory covers 575 entries including other targets and development dependencies. 249 lacked an automatically extracted notice, including 245 Cargo entries and four Python packages (mlx-whisper, tokenizers, sentencepiece and tqdm). Reconcile the shipped set and supply required texts and sources before release.
- Run a sustained overnight trial and a blinded review of representative gaming, interviews, education, entertainment and quiet action footage. Measure missed moments, duplicates, caption errors, crop quality, memory growth, heat and acceptable clips per hour. Include multiple simultaneous live captures and a real network interruption. No eight-hour quality target is certified.

## Files changed in 0.5

| Area | Files |
| --- | --- |
| New engine modules in `ai-sidecar/` | `audio_events.py`, `inference.py`, `expert_stream.py`, `expert_profile.py`, `overnight.py`, `distribution.py` |
| Model and service integration | `model_setup.py`, `model_manifest.json`, `requirements-macos.txt`, `server.py`, `system_api.py`, `model_lab.py`, `browser_session.py` |
| Detection, state and scheduling | `smart_capture.py`, `pipeline.py`, `scheduler.py`, `features.py`, `evidence_cache.py`, `context_ai.py`, `directors.py`, `held_moments.py`, `quality.py`, `benchmark_segments.py` |
| Editing and validation | `auto_framing.py`, `editing.py`, `render_engine.py`, `export_checks.py` |
| Automated tests in `ai-sidecar/tests/` | `test_local_ai.py`, `test_expert_stream.py`, `test_export05.py` |
| Desktop | `desktop/src/App.tsx`, `LiveCapture.tsx`, `Overnight.tsx`, `ExpertSettings.tsx`, `PostingReview.tsx`, `StudioClips.tsx`, `Studio.css`, `desktop/package.json` |
| Native and packaging | `desktop/src-tauri/src/lib.rs`, `Cargo.toml`, `Cargo.lock`, `tauri.conf.json`, `packaging/bundle-mac.py`, `packaging/notices.py`, `packaging/THIRD_PARTY.md` |
| Documentation | `README.md`, `MAC_SETUP.md`, `AGENTS.md`, both root checklists, the project memory index and current release pointers in the numbered 00–10 documents, this report |

Private archive `ClipForge-0.5.0-Mac-arm64.zip`
SHA-256 `03d492c8475f100318fb01886a974d30c84a860ba290c232e88f8a52a060bfaa`
