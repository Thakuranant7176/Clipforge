# ClipForge 0.12.1 • Learning which moments are worth keeping

Built for Apple Silicon. The private Mac build was installed on 2026-12-27 at a saved checkpoint. The existing queue resumed with its original policy.

- [x] Inspect saved decisions, real ratings and source identities without interrupting active analysis.
- [x] Research example moments in Gaming, Podcast, Latent and Anonymous.
- [x] Train a lightweight pairwise ranking model and hold back separate references. Verify the packaged weights are reproducible.
- [x] Verify category guidance, the score adjustment, safeguards and rollback with controlled inputs.
- [x] Test a single dialogue pass where a full short and surrounding context fit. Retain the outline path for denser or longer material.
- [x] Keep neighboring lines in the boundary pass and out of the final standalone critic for enhanced Shorts.
- [x] Fit local rating drafts in eligible categories. Confirm no personal version was activated.
- [x] Test the browser settings, backend, release package and safe update on application copies.
- [x] Verify 0.12.1 installation after the requested checkpoint pause. Confirm the original queue resumes with its saved settings and cached evidence.
- [ ] Measure end-to-end hours per usable clip and compare blind ratings across new recordings. Check how often the 35B model returns all four tags.
- [ ] Apply personal preferences only after the held-out test improves and the user chooses a version.

## Why the previous result was weak

In one 70-window recording, the detector sent 69 proposals to the 35B reviewer. A read-only replay matched all 184 saved review responses. It found 60 coarse topic responses, 68 precise passage responses and 56 opening revisions. The two exported clips had high internal scores but both received less than 5/10. One editorial explanation explicitly credited a line beyond the exported end. A structurally complete story can still be ordinary.

In the new path the editor sees the actual opening, selected dialogue, citations and measured cues from the cut. Neighboring speech remains available to the boundary reviewer and in the saved audit record. The editor can reject all choices. It checks for a concrete change, unsupported excitement, repetition and missing context. A question without an answer is especially suspect for interview clips.

On those original proposals 45 of the 60 coarse reviews had enough room for direct dialogue review. Of the 56 trim calls, 42 followed first decisions below the context or audience threshold. Those are separate checks on historical data. Do not add the figures to predict time saved. Changed prompts and model answers can change the count. Every supported candidate still receives a review, and every eligible selection gets a separate final vote.

## Reference set and provenance

These are illustrative public sources chosen for specific editing patterns. They are not a popularity ranking. Some are longer interviews, compilations or demonstrations. Research used public information about the moments and [YouTube's Shorts discussion](https://blog.youtube/creator-and-artist-stories/youtube-shorts-deep-dive/). No videos, audio, subtitles, audience analytics or transcripts were downloaded for this training set. The preferred and alternative cuts are original editorial annotations written for this project. The alternatives are hypothetical weaker edits. They do not represent viewer votes or measured retention.

| Category | Training references | Separate test reference | Editorial question |
| --- | --- | --- | --- |
| Gaming | [Evo parry](https://www.youtube.com/watch?v=XB1jsrrPPWQ), [s1mple double shot](https://www.youtube.com/watch?v=MN8O8JZjIVk), [Minecraft clutch](https://www.youtube.com/watch?v=KDwxjllOhxQ) | [Worlds base race](https://www.youtube.com/watch?v=BNEUYpkpbqM) | Can a new viewer see the risk, decisive move and result? |
| Podcast | [James Clear on habits](https://www.youtube.com/watch?v=9hZkoJuR-Ug), [Chris Voss on negotiation](https://www.youtube.com/watch?v=waTzPF4P6oY), [Paul Rudd on Hot Ones](https://www.youtube.com/watch?v=gWVHses2GCY) | [Conan and Paul Rudd](https://www.youtube.com/watch?v=TyBzqhz6n_M) | Does a specific answer or reversal change what the audience understands? |
| Latent | [Rahul Subramanian crowd work](https://www.youtube.com/watch?v=2Oy4HpUJSgE), [Jimmy Carr comebacks](https://www.youtube.com/watch?v=3G3Xap4bwpo), [Nate Bargatze airport misunderstanding](https://www.youtube.com/watch?v=gEHjmJDSma0) | [Matt Rife crowd work](https://www.youtube.com/watch?v=ZrU6T2a0XgU) | Does the premise make the punchline work, and does the reaction belong to it? |
| Anonymous | [Brian Cox vacuum drop](https://www.youtube.com/watch?v=QyeF-_QPSbk), [Zach King illusions](https://www.youtube.com/watch?v=ucmdPj0kdZ0), [Mark Rober obstacle course](https://www.youtube.com/watch?v=hFZFjoX2cGg) | [Dude Perfect giant basketball](https://www.youtube.com/watch?v=5_d-ON4ktkc) | Is there a payoff the viewer can actually see or understand? |

The sources are disjoint by video, not necessarily by presenter. Each supplies two comparisons. The test has only one source per category and the same annotation method as training. It checks the ranking code and editorial assumptions. Independent audience evaluation is outstanding.

## How the ranking works

The offline training command from ai-sidecar is `PYTHONPATH=. python training/fit_moments.py`. It fits a regularized pairwise logistic model to the four tags in [the comparison table](../ai-sidecar/training/moments.csv). Shared features capture opening, turn, ending and pacing. Category features let a punchline matter differently from a demonstration. No creator, URL, channel name or view count is a model input. The model file includes the dataset digest, coefficients, centers, example patterns and per-category validation. Reversing the held-out labels changes the results without changing the fitted weights or examples.

The learned examples inform scanning and detailed review. The independent critic returns tags for each retained short. After the existing checks the learned adjustment is bounded by the saved category strength. An explicitly dependent opening, unresolved ending or purely repetitive sequence cannot qualify. Missing tags or an unavailable model leave the original vote in place with a coverage note. Tags and adjustments are recorded with the decision. Content outside the four core styles retains specific editing guidance and uses the general ranking model.

Use **Settings → Advanced Settings → Highlight selection → Category ranking**. The default is 5 points. Set it to 0 to return to the previous workflow. The setting affects new recorded Shorts. Existing jobs keep their saved policy. The recorded selection model stays at 35B where available and live selection remains unchanged. Continuous Highlights remain separate.

**Settings → Learn from my ratings** is independent of the reference model. Personal fits are local, versioned and isolated by category and content group. A draft only uses the training partition, and cannot be applied. Deployment still needs at least eight training and four held-out rated clips, enough comparisons, improved agreement and explicit selection. There are no changes to base model weights.

See [verification](08_TEST_RESULTS.md) and [Mac setup](../MAC_SETUP.md#category-ranking-and-learning).
