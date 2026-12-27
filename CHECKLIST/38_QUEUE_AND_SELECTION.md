# ClipForge 0.11 · Source priority and recorded selection

The previous build had separate direct and overnight paths. Direct submissions could run three analyses at once. Overnight classified every URL as recorded, ordered work by creation time and retried twice. The Mac retained a 35B profile which missed the interactive throughput threshold. This update separates interactive speed from recorded editorial quality.

## Implementation and verification

- [x] Check real 35B generation with a memory guard and no minimum speed for recordings on the 16 GB M5.
- [x] Check source-specific model routing, model attribution and preserved manual selections in controlled tests.
- [x] Verify 30–40 second targets, short punchlines, longer exceptions and continuous 1–15 minute Highlights.
- [x] Verify selective recorded review using evidence, setup, payoff and cross-candidate comparison, with no forced quota.
- [x] Check live detection, checkpoint handoff, live export priority and recording serialization.
- [x] Check Activity drag, keyboard reordering, persistence and manual retry.
- [x] Check bounded network and ordinary error recovery, skip, no duplication and restart.
- [x] Check a release build, install when idle, compare existing library, ratings and settings.
- [ ] Measure selection quality with human ratings on unseen recordings and check a full night of mixed sources.

No public post or account action is part of validation.
Verified 309 Python and 2 Rust tests, simulated outages and Chromium UI controls. Real 35B reviewed synthetic passages and kept a 13s punchline over 34s of filler in 142s. Signed locally and installed with queue idle. All 32 export records unchanged, 25 files present before and after.
0.11 hotfix: checked candidate 37 against copied saved evidence with simulated invalid IDs. Direct passage fallback and isolated rejection. Bounded detector synopsis length. 55 focused tests passed.
