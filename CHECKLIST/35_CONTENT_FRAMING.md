# Content-aware framing

This checklist follows the eight-page ClipForge brief. Check an item only after running its corresponding check. Keep sample footage and profile data off Git.

- [x] Inspect the existing capture, selection, framing, editing and export paths and the crop examples. Version 0.7.5 preserves whole podcast shots, filters for small edge faces, and limits automatic layout changes to four sections.
- [x] Check named Safari work profiles and prevent stale browser choices from opening another profile.
- [x] Detect and track faces across the full frame. Select a sustained speaker using time-aligned speech and mouth motion. Ignore one- and two-word interjections.
- [x] Crop individual speakers and wide interviews in portrait, preserve microphone context, and center captions below the face. Preserve manual adjustments.
- [x] Preserve gaming camera and gameplay panels, including the no-camera case. Choose the layout from the content in live and recorded inputs.
- [x] Support scene-aware ordinary video, film, education, presentations, speeches, sports, music, vlogs and behind-the-scenes footage. Carry choices through capture, review and feedback.
- [x] Keep stand-up and panel exchanges intact. Follow performer and judge turns, retain gestures and widen for relevant reactions.
- [x] Apply the same framing to held moments, preview, manual finalization and automatic export. Verify cuts, timing, output files and audio.
- [x] Check real stills from the supplied brief and exercise switching, interruptions and gaming with controlled video tests.
- [x] Build the Mac app and verify the installed version, saved groups and work profiles.
- [x] Run local transcription, framing, caption rendering and audio checks on a real two-person interview. Compare the original shot with the portrait export.
- [ ] Review natural cross-talk in larger panels, fast sports, live stage acts and music performances before public release. The supplied examples are stills. Controlled tests and a two-person interview do not establish accuracy for these conditions.

## What changed

The old tracker looked for small faces near the edges, which works for a gaming overlay. Podcast close-ups and conversations now use a separate full-frame tracker. It measures mouth movement at word times, suppresses brief interruptions and follows confirmed speaker changes. Each clip has its own tracks. There is no face identity database. Stand-up selection considers the setup, response, payoff and immediate audience reaction.

**Create → Options → Content** defaults to automatic detection. For a panel, select **Stand-up or panel show**. For an interview, select **Podcast or interview**. Use portrait output and automatic framing. To fix a shot, see [Adjust a shot](../MAC_SETUP.md#adjust-a-shot). Existing exported clips remain unchanged.

## Verification

- The sidecar passed 213 tests. The Apple Silicon app built, launched and reported version 0.8.0. The database integrity check passed after installation. The three work groups retained their Safari routes. No profile login or social upload was needed.
- Controlled checks used timed mouth motion on the supplied stills and known word timings. The two-person example switched at 5, 7, 9 and 11 seconds, ignoring a brief interruption. The three-person example changed at 4, 8 and 12 seconds. The stage example returned to the performer and then widened for the reaction. Four- and five-person tracking tests used simulated observations. Guides in the input stills are part of those images. The renderer draws no such borders.
- Checked a gaming recording with a camera and a controlled example without one. Tested a 14-second captioned export and a 12.5-second edit with a cut. Preview and final rendering share the edited timeline.
- Used a [public-domain White House interview](https://commons.wikimedia.org/wiki/File:Sir_David_Attenborough_and_President_Obama-_The_Full_Interview.webm) with local Whisper word timings. A 45-second excerpt included seven detected shots and 270 frame samples. Initially a listener's movement near his mouth drew the crop away from the question. Stronger evidence for contested changes and a check for brief returns within the same phrase corrected the two observed false switches. The 720 × 1280 export started both tracks at zero. The H.264 and AAC durations differed by 0.0033 seconds. This measures stream timing only.
- A separate controlled split-screen test paired two real speaking excerpts with a held frame and a listener cutaway. The crop correctly began on the left despite a pause, then switched right at 5.34 seconds for the 5.4-second handoff.

## Limits

Face and mouth visibility matter. Off-camera speech, talking over one another, laughter and occlusion can produce uncertain or incorrect choices. An existing single-person reaction shot can only show the person filmed. Podcast captions default to 62% of portrait height and can be moved. Microphone position is not measured. Sports tracking estimates movement after camera compensation. It can miss a small ball or follow the crowd. These cases need human review.

Safari work mode uses the configured label and a confirmed clipboard handoff. Paste links in the named work window yourself. ClipForge cannot verify the active Safari account. No new models, paid services or browser credentials are required for framing.
