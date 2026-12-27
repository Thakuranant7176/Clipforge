# ClipForge 0.5 · Local AI and automation

- [x] Inspect and understand the existing ClipForge architecture.
- [x] Verify selected models and commercial licenses.
- [x] Integrate local transcription.
- [x] Integrate audio event detection.
- [x] Integrate visual analysis.
- [x] Implement hybrid highlight detection.
- [x] Implement intelligent clip scoring.
- [x] Implement hardware detection.
- [x] Integrate compatible SSD offloading.
- [x] Implement automatic model switching.
- [x] Add memory and storage management.
- [x] Add Fast, Balanced and Maximum Quality modes.
- [x] Implement overnight processing.
- [x] Add crash recovery and persistent checkpoints.
- [x] Improve facecam detection and intelligent cropping.
- [x] Improve rendering quality.
- [x] Implement automatic quality verification.
- [x] Prepare social media integration.
- [x] Simplify the user interface.
- [x] Benchmark performance and clip quality.
- [x] Test installation and dependency management.
- [ ] Complete commercial licensing review.

## Verification scope

Verified on 16 December 2026 with an Apple M5 and 16 GB of unified memory. See the [implementation report](CHECKLIST/29_LOCAL_AI_05.md), [measurements](CHECKLIST/29_LOCAL_AI_05.md#measured-results), [notices](packaging/THIRD_PARTY.md) and [Mac instructions](MAC_SETUP.md).

- Items 1–7 cover the existing Tauri, SQLite and local engine architecture, pinned model availability, published license metadata, timed transcription, PANNs, Qwen vision and scored evidence. The model license check covers upstream declarations. Product distribution remains subject to item 22.
- Items 8–12 include hardware detection, a real streamed 35B generation test, bounded cache and dense numerical comparison, model switching and three end-to-end captioned exports. The 35B result of 1.77 tokens/s failed the speed target. Maximum Quality uses 9B reasoning on this Mac.
- Items 13–14 include a forced exit during analysis and restart with the same queue. The final result was one export and one explained rejection, with no duplicate. Recovery requires reopening the app after a process exit.
- Items 15–17 include moving camera and region tests, a corrected 3.5 s audio trim, silent-source validation and a fully decoded 1080 × 1920 gameplay export with 10.6 ms end-time difference.
- Items 18–19 cover local provider-specific review, the browser handoff design, simulated YouTube authorization checks and a desktop browser smoke test at two sizes. No live account, upload or public schedule was used. Direct upload was disabled in 0.5. See the [0.6 Social report](CHECKLIST/32_SOCIAL.md) for private YouTube uploads and remaining verification.
- Items 20–21 include limited real and synthetic benchmarks, 145 Python tests in both the working tree and extracted package, one Rust test, a production build, verified ZIP, ad hoc signature and launch on this Mac. The gaming sample had zero qualifying clips at 75. A separate diagnostic threshold of 60 tested export. A fresh second Mac and a sustained eight-hour run with four or five human-approved clips remain unverified.
- Item 22 remains open. Reconcile PANNs conversion provenance and attribution, identify shipped dependencies, complete notices and meet applicable source obligations for the bundled binaries. Complete Developer ID signing, notarization and independent installation checks before public release.
