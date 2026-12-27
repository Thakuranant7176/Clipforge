# ClipForge 0.5.2 • Setup and local model selection

17 December 2026 • Private Apple Silicon build

## First launch

Choose a Balanced highlight model and a creator browser on the same setup screen. Default browser follows macOS. If Brave is in Applications, available profile folders appear as additional choices. Select a profile, optionally use **Check in YouTube Studio** and use **Name profile** to give it a local label. This changes only ClipForge. A saved browser works after restart. No browser login is required for local clipping. Use **Settings → Creator browser** to change the choice later.

The chooser reuses the [profile launcher](30_CREATOR_BROWSER.md). A label belongs to the selected folder identity. Editing it never renames the actual Brave profile. Other installations do not inherit the profile or its label. Explicit profile selection currently supports Brave on macOS. Any macOS default browser can be used without profile selection.

## Model visibility

**Settings → Local AI · Models by mode** shows the engine's plan for the current Mac. The new `GET /setup/modes` endpoint and processing jobs share the same hardware, adapter and SSD qualification logic. The preview neither loads weights nor starts downloads. The download estimate counts a model shared by multiple roles once per mode. **Activity → Source details** groups recorded model choices by task. Older jobs without model records omit this information. A job can skip irrelevant steps or fall back if a model fails.

| Mode on the tested 16 GB M5 | Transcription | Events | Vision | Selection |
| --- | --- | --- | --- | --- |
| Fast | Whisper Small | PANNs CNN6 | Qwen3.5 4B | Qwen3.5 4B |
| Balanced | Whisper Large V3 Turbo | PANNs CNN6 | Qwen3.5 9B | Qwen3.5 9B |
| Maximum Quality | Whisper Large V3 Turbo | PANNs CNN6 | Qwen3-VL 8B | Qwen3.5 9B |

The Qwen models are 4-bit. MLX runs speech and Qwen in stages. PANNs uses PyTorch on CPU. OpenCV supports face tracking and reframing. FFmpeg handles composition, captions, audio and encoding. The 35B-A3B model is installed here. Its [existing SSD benchmark](29_LOCAL_AI_05.md#measured-results) measured 1.77 generation tokens/s against an 8 tokens/s threshold. The cached diagnostic now says why the model did not qualify. The measured data and qualification result are unchanged.

## Verification

- 156 Python tests and two Rust tests passed. New coverage includes a fresh Mac without Brave, optional profile labels, preview and job parity, unique download totals, memory limits and SSD eligibility.
- The production frontend was exercised in headless Brave with an isolated home directory, simulated Tauri calls and first-run model responses, and the real browser selection helper. The default route, choice, optional name, reload, reset and model selection request passed. No test model download or login was performed. Setup was inspected at 1220 × 820 and 900 × 680.
- TypeScript, Vite, Tauri, ZIP checksum and ad hoc signature verification passed. The app was upgraded while idle. The saved creator preference checksum was identical before and after installation. The installed service reported zero missing model bytes for every mode. The production Settings and posting UI passed against the installed service using a simulated native bridge. The [previous full mode runs](29_LOCAL_AI_05.md#measured-results) agree with the reported selections. No new inference benchmark was needed.
- A clean second Mac, Developer ID signing, notarization and [redistribution checks](29_LOCAL_AI_05.md#distribution-limits-and-remaining-work) remain outstanding. The release adds no dependencies and does not enable direct API uploads.

Changed code includes `ai-sidecar/creator_browser.py`, `inference.py`, `model_setup.py`, their browser and local model tests, `desktop/src-tauri/src/creator_browser.rs`, `desktop/src/CreatorBrowser.tsx`, `ModelSetup.tsx`, `LocalModels.tsx`, `LiveCapture.tsx`, `App.tsx`, `Studio.css` and the desktop package version files.

ZIP SHA-256 `6ac4388877969fc1b7f943f61d3de102964a6fea6477d8efbc631df9caf45078`
