# ClipForge 0.12.0 • Editorial tools and research

Mac update installed after a user-approved checkpoint pause. Both original sources remain in the queue. No thumbnail generation.

- [x] Background collection, freshness checks, source labels and offline behavior
- [x] Generate and rank title choices, descriptions and relevant hashtags
- [x] Per-group editorial voice and posting review
- [x] First three seconds and setup preservation
- [x] Cross-recording duplicate detection
- [x] Fresh metadata at handoff without overwriting manual changes
- [x] Overnight activity report
- [x] Competitor research with simulated YouTube responses
- [x] Opt-in performance learning with held-out evaluation
- [x] Permission-based creator monitoring and automatic local queueing with simulated YouTube responses
- [x] Isolated regression tests, desktop checks, documentation and staging
- [x] Test isolated recorded passage failures and preserve the original setup if the optional trim fails

## Verification and pending rollout

- [x] Replace 0.11.0 after the approved checkpoint pause. Verified the original queue and resumed it in 0.12.0.
- [ ] Check the two original recordings through export in the gallery and Finder. The podcast resumed 35B review. The other source is queued and still needs media access for export.
- [ ] Verify with a real YouTube Data API key and an authorized creator after setup. Test private delivery separately with explicit authorization.
- [ ] Compare real title choices and audience response over time. The fixture results establish behavior, not a gain in views or retention.

## What changed

Previously, tags could come from frequent headline words and a fixed category even when the clip had a more specific subject. New editorial prompts ask the selected local model for different hooks, a concrete description and topic tags. A local ranking step checks available evidence, repeated titles, numbers and fresh topical matches. Up to three distinct options appear in Post. This is an aid to review and cannot fact-check every claim. Clips without usable suggestions fall back to source evidence.

A background worker reads public feeds at startup and on a schedule. Analysis wakes the worker without waiting for network replies or starting a second model. Feed freshness is enforced at use. A matching term does not prove it is trending on a particular video platform. Saved suggestions and metadata overrides are associated with the specific export revision. Pending private copy refreshes in the delivery record after six hours, only before a destination has started. The original export files remain unchanged. Manual preparation creates a separate copy with the reviewed metadata.

Opening trims are conservative. They only remove detached hesitation or measured quiet before the main event when there is no protected action in the removed interval. Repetition checks compare distinctive runs of dialogue across exports within a content group and output type. Very short lines, wholly visual repeats and paraphrases can still pass.

An invalid final passage decision previously escaped the coarse topic fallback and stopped all candidates. The new recorded path gives the same model one compact third attempt, using the same numbered evidence. Invalid optional trim suggestions keep the first validated opening. Unresolved decisions are recorded individually and retain the temporary master. Independently approved clips can still render. If nothing passes and some reviews remain unverified, the job stays retryable with its good calls cached. A malformed final editorial vote still blocks approval. The UI message alone could not identify the invalid field. The local tracebacks confirmed overlong review explanations. See the repair below.

## Code map

- Research and discovery use `ai-sidecar/research.py`, `scouting.py`, `social_youtube.py` and `server.py`.
- Metadata, ranking and recovery use `editorial.py`, `social_text.py`, `directors.py`, `quality.py`, `source_index.py`, `passage_review.py`, `recorded_analysis.py`, `smart_capture.py` and `recording_cache.py`.
- Persistence and delivery use `content_groups.py`, `quality_store.py`, `render_engine.py`, `social.py`, `preferences.py`, `performance.py`, `report.py` and `overnight.py`.
- Desktop integration uses `desktop/src/Research.tsx`, `Research.css`, `GroupPost.tsx`, `Social.tsx`, `LiveCapture.tsx`, `App.tsx`, `Preferences.tsx` and desktop version files.
- Tests cover research, editorial copy, studio feedback, full recordings and temporary file retention. See the [test log](08_TEST_RESULTS.md) and [Mac guide](../MAC_SETUP.md#editorial-tools-and-channel-research).

No new model, package, cloud AI service or browser permission is required. The watchlist has an optional YouTube Data API key. No thumbnail features were added.

## Recorded review repair

- [x] Trace the three failed podcast attempts to model explanation length using the local exception log.
- [x] Bound explanatory prose without changing evidence, decisions or saved call identities.
- [x] Exercise recovery, invalid references and old cache reuse, then re-sign.
- [x] After the approved checkpoint pause, install and verify both original queue entries.

The three recorded failures all reported a review reason exceeding 500 characters. Two occurred in passage selection and one in the optional shorter-opening review. A shared validator bounds the explanation shown for passage, editorial, boundary and edit decisions. It preserves the raw model reply in the existing successful-call cache. It does not change decisions, scores, citations, transcript text, title limits or timing validation. Cache schemas remain identical across this repair.

The queue pause saved the two checkpoints at 70 and 41 indexed windows. A read-only replay found 24 and 5 complete candidate reviews. After a backup, installation and a check of the active database, the original until-empty queue resumed at candidate 25 of 69 on the podcast. A separate link already on hold remained unchanged. No channel was connected and no uploads were requested.

- [ ] Confirm final exports after the long recorded review. The other queued video has analysis evidence but its recording is unavailable. YouTube required verification on the access check. Retry only with normal access or a permitted copy.
- [x] Observe the installed model complete the pending podcast decision and advance to 26 of 69 without losing the checkpoint.
