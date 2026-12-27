# ClipForge 0.11.0 recording update • 2026-12-26

## Verified

- [x] Inspect both saved jobs, the recording transfer path, export ledger and model settings.
- [x] Reuse one complete recording per job after restart and for review excerpts. Test offline seeking after closing a loopback fixture server.
- [x] Test incomplete media, replaced files, symlinks, changed group and URL, access denials and partially completed exports. Protect the source and review assets.
- [x] Run the actual render worker with generated audio and video. Confirm the output decodes and the generated temporary recording is removed after success. Check two-output cleanup separately with simulated render receipts.
- [x] Exercise malformed topic responses, bounded retries and direct dialogue review.
- [x] Run 317 Python tests with the bundled runtime. These include source routing, live interruption and resume, queue recovery and simulated private social delivery.
- [x] Compare local 9B and 35B passage reviewers on the same two saved excerpts.
- [x] Locally sign, verify, install while idle and open the updated app. Compare prior export paths and sizes and check the installed model routing.
- [x] Restore and requeue only the two requested checkpoints, with no upload destinations or export cleanup authorization.

## What changed

The former recorded-link path requested separate network ranges for each analysis window and each selected excerpt. A provider verification check during any of those requests could interrupt a late export. Recorded links now download once per job into `.smart-work/<session>/source-cache`. A session and group specific receipt binds the media ID, source URL digest, duration and local filesystem identity. Partial transfers can resume when supported. Media must pass the identity, duration and audio/video checks before reuse. A stale or invalid file cannot stand in for the recording.

Analysis windows, retained passages and eligible final renders use the local copy. Review footage remains available for later edits. The live capture path is unchanged. A declined initial request can still block a link. A legacy job with cached evidence can continue until more source media is required. Use an authorized local recording when the platform requires verification. A different import starts a separate job.

Only the pinned generated video is eligible for removal. A nonempty, fully matched review plan, a completed analysis, completed render tasks, committed export records and matching file checksums are required. Missing, modified, rejected, unrendered or unverified outputs keep the recording. Failed or quarantined transfers can consume extra space. This is separate from any cleanup of a final export after posting and rating.

A malformed topic outline could still stop the job after two replies even with the earlier invalid-line fix. Recorded analysis now uses a bounded direct transcript excerpt after two invalid outline replies. Invalid final judgements are still errors. Successful evidence remains reusable, and no fabricated selection is used.

## Model comparison

Settings → Models → Choose by source was on. The installed app returned Qwen3.5 9B for live and the first scan, and Qwen3.6 35B-A3B for recorded review. The existing memory and compatibility protections remain active. The queue can display the previous model while downloading an old job. Configuration is applied before analysis. Switching reviewers reuses indexed windows and invalidates model-specific decisions.

| Reviewer | Gaming excerpt | Talk excerpt | Generated tokens per second |
| --- | --- | --- | --- |
| 9B | 6.0 s, rejected | 5.1 s, rejected | 24.56 and 24.33 |
| 35B | 91.5 s, accepted | 96.2 s, rejected | 1.47 and 1.52 |

These were timed local passage reviews on a 16 GB Mac, with 38 and 32 seconds of saved evidence. All four replies passed the structured response check. The comparison did not measure complete jobs or audience preference.

## Remaining checks

- [ ] Verify the two production jobs through final selection, render and cleanup. At handoff, the 27-window checkpoint was downloading and the 41-window checkpoint was queued. Both were set to run serially. A third held link was untouched.
- [ ] Confirm selection quality with blind ratings on held-out recordings. Verify real network interruptions during a full transfer and a long overnight run.
- [ ] Confirm actual channel grants and private uploads separately with user authorization. No live social requests were made for validation.
- [ ] Reconcile seven older missing paths. All 32 existing export records and all 25 files available before installation had the same paths and sizes afterward.

No new models or dependencies were added. This is an ad hoc signed local app update. The release checks in [remaining work](39_REMAINING_WORK.md) still apply.
