# Context-aware music • 0.13.0

## Acceptance record

- [ ] Complete YouTube and Instagram editing-style research. Public metadata and a first editorial rubric are available. Direct audiovisual annotation, timing measurements and cross-country comparisons remain open.
- [x] Create the categorized research database. 371 distinct URLs verified in SQLite and CSV. Unknown fields stay empty.
- [x] Prepare the reference song list. 57 sound labels, including ten repeated labels. Specific recordings and ambiguous credits need human confirmation.
- [x] Prepare the licensed music acquisition list. 120 unique catalog entries with credits and source URLs. No audio is distributed. Check current terms and actual file identity at acquisition.
- [x] Implement scene and emotion classification. Evidence-based rules, tested on fixtures and replayed on 35 existing records. Accuracy has no human benchmark yet.
- [x] Implement context-aware track ranking. Three alternatives when available, including a separate decision to leave audio unchanged.
- [x] Implement automatic music synchronization and mixing. Controlled noise, impulses, tone, cuts, missing file and failed filter tested.
- [x] Integrate music settings into the dashboard. Desktop build and browser UI test with mocked local responses.
- [x] Implement feedback collection. Local opt-in only. Tested persistence and model isolation.
- [ ] Train and evaluate the specialized ranking model. Synthetic acceptance test passed. Personal training and measured preference gains require authorized judgments on independent sources.
- [x] Benchmark on the M5 MacBook Pro. Local analysis and ranker only. See below.
- [ ] Test the complete automated clipping and music workflow. Tested queue through gallery on generated fixtures. A fresh source through real inference and listening review with a licensed track remains open.

## Using it

In Settings → Music settings → Add a licensed track, select personal audio, a commercial license, or a catalog entry. Supply the local audio file, review credits and confirm permission. The catalog's source button copies the address for independent acquisition. No media downloads, background browsing, or social posts are initiated by this feature. WAV, MP3, FLAC, M4A, AIFF and OGG are accepted, from four seconds to 512 MB. Keep the file in place. Reimport after moving or replacing it. Disable a library checkbox to exclude the track.

Enable automatic selection for new renders. Start with low intensity. Under My clips → Edit → Music, compare alternatives, choose a specific track or No music, set the level and shift the music in seconds. Positive values delay the bed. Render audio preview runs the regular editor preview with video. Check the result above the controls before exporting. Save the edit to retain overrides. Automatic choices can change if you modify the library, preferences or ranking model between renders. Select the exact track to pin it.

Only allowed files with matching SHA-256 can render. The app stores a path, digest, analysis, consent timestamp, rights declaration and optional attribution locally. An importer's confirmation binds the selected file to its license. It cannot verify ownership or identify a recording from its name. The export's .edit.json records the decision and track details without the local path. Check attribution in .posting.json and .social.txt, especially after manual changes. Earlier renders remain untouched.

## Research ledger • December 27, 2026

The reproducible data snapshot is [research CSV](../ai-sidecar/models/music-research.csv), [sound references](../ai-sidecar/models/music-references.csv) and [production catalog](../ai-sidecar/models/music-catalog.csv). The companion SQLite file contains music_research, music_references and music_catalog. The active library and feedback use the separate application DB. CSVs are included in the app under Engine/ai-sidecar/models.

315 individual YouTube Shorts pages were sampled by rotating through 19 public channel grids sorted within channel by displayed views. 56 individual [Instagram Reels](https://www.instagram.com/reel/DhQfKqGB8F2/) had parsable public engagement headers from a set linked in [Later's trend index](https://later.com/blog/instagram-reels-trends/). The index supplies secondary audio names and format context for Reels. 62 Shorts had potentially informative sound labels and 21 Reels had secondary labels after filtering. A platform label can refer to a creator sound. Counts reflect matching strings, and some artist identifications are possible matches from release metadata. An original-sound tag reveals nothing about whether a track plays. Sampling favors visible popular channels and Reels featured by an editorial site. View counts have no age or exposure correction. No causal lift or retention comparison is supported.

Category hints use channel subject, title clues and editorial trend context. Proposed mood and use are hypotheses. Place mentions and title script cannot establish audience, spoken language or cultural identity. The public pages did not provide verified in/out points, audio energy, actual beat alignment, expressions or silence. Empty research columns reserve these observations for authorized review. No account sessions, private metrics, music recordings, platform videos or lyrics were collected.

Examples that informed the rules include [NBA one-on-one](https://www.youtube.com/shorts/GlDS8Ir5vPE), which carries a remix label also seen on other sports entries, and the same slowed sound label appearing on both [a TED Short](https://www.youtube.com/shorts/VnmtHdw82CE) and [a motivation Short](https://www.youtube.com/shorts/UAU56gRwo6I). This makes a song label a weak genre predictor. The [Instagram reveal example](https://www.instagram.com/reel/DhQfKqGB8F2/) is credited as original audio by Later. Its described crop reveal suggests a visual cue even where a recognizable song is absent. These observations motivate ranking by content and testing silence. They do not establish what was audible at a given second.

## Listening rubric for the next review

All tempo ranges and musical directions below are editorial proposals. Treat each row as a comparison against the unmodified original. The current implementation uses a target BPM, mood neighbors, feature scores and a single main cue. More complex entrances and transitions in the rubric need listening tests.

| Context | Instrumental starting point | Timing and reason to leave space |
| --- | --- | --- |
| Comedy, memes and sarcasm | Light plucks, 95–120 BPM, restrained | Let the setup play, thin out just before the turn, end with the laugh. Leave deadpan completely dry. |
| Gaming and reactions | Percussive electronic, 120–155 BPM, energetic | Anchor a transient to the result and duck during reactions. Preserve game sound cues. |
| Loss and emotional moments | Sparse keys, 60–80 BPM, low | Enter after the situation is clear, fade before a raw response. Skip intimate grief. |
| Motivation | Building strings or drums, 95–125 BPM | Increase toward the change in outlook, then let the last words land cleanly. |
| Suspense and horror | Low pulses or drones, 70–100 BPM | Grow into the reveal and remove the bed just before impact. Keep footsteps audible. |
| Action and cinema | Rhythmic orchestration, 105–145 BPM | Align to movement or impact. Stop at scene resolution. Avoid competing with an existing score. |
| Interviews and teaching | Light ambient, 65–95 BPM | Prefer a sparse opening or a demonstration. Preserve questions, answers and detailed speech. |
| Psychology and reflection | Soft sustained textures, 65–90 BPM | Respect hesitation. Keep silence around disclosures or a change of perspective. |
| Wholesome | Gentle acoustic, 80–110 BPM | Introduce warmth at recognition and end on the real reaction. |
| Competitive sport | Driving percussion, 115–160 BPM | Build to the point, preserve whistles, crowd and commentary. |
| History and national themes | Restrained orchestral, 75–120 BPM | Choose scale from the event. Avoid triumphant cues over tragedy or inventing national associations. |
| Country and language | User-tagged occasion, tempo chosen by scene | Compare local-language and subtitled versions with consenting viewers. Keep vocals out of dense speech. Never infer taste from nationality. |
| Lifestyle | Relaxed groove, 90–120 BPM | Time a change to the reveal or motion. Try vocals only over speech-free footage with permission. |

For reference matching see [the Jackson 5 remix listing](https://www.youtube.com/watch?v=-M0DD_wJc3s), [BATIDAO FUNK](https://music.apple.com/us/song/1872783213) and other links in the reference CSV. The production shortlist uses [Incompetech catalog metadata](https://incompetech.com/music/royalty-free/music.html), filtered to Kevin MacLeod entries with a [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) license, source, numeric tempo and usable duration. Preserve credit, source, license link and modification notice. Consult [the composer's guidance](https://music.kevin.macleod.incompetech.com/music/royalty-free/faq.html) and check any third-party rights. Only metadata was checked. One composer, 19 catalog genres, 12 tracks per mood. No guarantee of platform claim clearance.

## Implementation and checks

- music_library.py caches the first minute's RMS, onset periodicity, transient, dynamics and brightness. Beat estimates can drift on tempo changes, long intros and live material. Short seams use gain ramps. The mix never retimes the source. FFmpeg applies background gain, fades, sidechain compression keyed from source audio, and limiting. The sidechain responds to other loud sounds too.
- music_match.py remaps in-range Whisper words, Qwen director and detector judgments, visual observations, motion, audio changes and PANNs onto retained spans. New PANNs results include [AudioSet music class 137](https://raw.githubusercontent.com/qiuqiangkong/audioset_tagging_cnn/master/metadata/class_labels_indices.csv). Older analyses can lack this signal. No extra model is loaded. Word cues are mainly English, with limited Hindi and occasion cues. Scores express relative fit only.
- Advanced learning uses explicit feedback, stored locally by group, category and content type. It records approval, rejection, replacement, silence, levels and offsets. Unrated level and timing corrections are retained for review. They do not automatically become positive votes. Evaluation runs manually or every 20 decisions. A ridge model fits residuals from scene and track feature vectors. Latest rated pair per clip and track wins. Require 20 pairs, five sources, positive and negative labels in both sets and lower held-out squared error than baseline and incumbent. Reset removes learned weights. Turning learning off suspends collection and application. No Qwen changes.
- M5, 16 GB. A 6-second synthetic click import took 37 ms for feature extraction. 120 rankings of 120 catalog rows with shared test features, SQLite reads and a 90-word fixture took median 0.82 ms, p95 0.87 ms. Test process peak RSS was 125 MiB. Decoding full music files, model inference and overnight thermal behavior were outside this benchmark.
- Controlled noise under a test signal fell to 11.6% of initial measured band amplitude, measured zero during the planned gap and returned to 98.6% after looping. Peak 0.428 linear. This does not measure intelligibility on actual speech. Synthetic ridge fixture, 44 train and 6 held out, reduced MSE from 0.2500 to 0.0784. No personal ratings were used. Read-only scene replay on 35 stored records checked compatibility only.

## Release check

Built and installed 0.13.0 on the idle Mac. The previous app is preserved at the staging location. All 355 isolated Python tests passed, including seven music tests. The browser test used simulated responses. The installed local service returned the 120-entry catalog with empty allowed library, automatic music off and learning off. Private ad hoc signing passed. Packaging reported 249 dependencies without extracted license files, so commercial distribution still needs a dependency audit.
