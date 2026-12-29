# ClipForge

**Version 1 · `v1.00.0` · In active development**

I vibe-coded ClipForge with OpenAI Codex to turn long videos and live streams into clips on my Mac. This is my first version, and I’m still refining how it picks highlights, frames each shot and times captions.

ClipForge runs locally on Apple Silicon Macs. Review the moments it finds and export captioned MP4s in portrait, landscape or square formats.

## Getting started

Open **ClipForge.app** from Applications. Pick a local model, paste a link or choose a video, then click **Find clips**. Finished MP4s appear in **My clips**. Use **Show in Finder** for a specific clip. Automatic local export is enabled by default. No content is posted automatically.

The private macOS build includes a bundled runtime. First use of each model requires a download. With the required models installed, local videos can be processed offline. No Terminal services are required. This build has an ad hoc signature and has not been notarized for public distribution.

Choose **Short clips** for your usual exports or **Highlights** for continuous 16:9 passages of about 1–15 minutes. Recordings are analyzed in two passes, with selection after the full timeline is available. Each supported recorded link uses one temporary local copy per job. ClipForge verifies all selected exports before removing that copy. See [recording storage and recovery](CHECKLIST/40_RECORDING_CACHE.md). Live sessions use two-minute windows and wait for context. See the [output and editing guide](MAC_SETUP.md#choose-an-output) and [verification checklist](CHECKLIST/37_FULL_VIDEO.md).

**Settings → Models → Choose by source** uses 9B for live streams and the first pass, then 35B for recorded review on qualified Macs. Shorts aim for 30–40 seconds, including punchlines as short as 10 seconds and exceptional endings up to 70 seconds. Drag waiting items in **Activity → Source queue**. Connection failures retry for up to eight minutes. Other recoverable errors get two retries before the queue moves on.

Choose **By source** for automatic processing. **Fast** uses lighter models and 720p output. **Maximum Quality** adds visual and editing checks on supported hardware. For a batch, choose **Queue for later** for each recording. Use **Check links** before **Start queue**. Links requiring verification stay under **Needs access** while other recordings continue. Keep the Mac powered and open. Check **Activity** for results, rejected moments and any model changes.

Choose a creator browser in **Settings → Creator browser**. With [Safari work profiles](MAC_SETUP.md#safari-work-windows), paste the copied link into the indicated work window and check the active channel. In **Settings → Models**, choose transcription, audio events, vision and clip selection for each processing mode. Use **Settings** to choose System, Light or Dark appearance.

**Social → Groups** keeps each brand’s accounts, browser profile, title style, hashtags and output folder together. Create a group and connect its accounts. When adding a source, choose **Content group → Upload after rendering** and select destinations. YouTube uploads are private. Instagram supports direct transfer or a hosted file depending on the connection. Manual destinations open in your browser.

In **Upload**, select finished clips by group. Open [Progress](MAC_SETUP.md#track-uploads) beside the group tabs to see transfer speed, percentage sent, processing status and the scheduled queue. Review the results in **Social → Uploads & performance**.

## Organize clips and personalize results

Choose a category under the source link or leave **Auto Detect** selected. **+ Other** adds a category with its own content style. In **My clips**, search, filter, recategorize or rate clips from 1 to 10. Add a note before rating if you want to record what worked. Ratings stay local. To compare a new ranking and caption preference against held-out recordings, opt in under **Settings → Learn from my ratings**. You control when to apply or undo a version.

Optional cleanup waits for a rating of the exact export and confirmed posting on every selected account. A verified private upload is insufficient. Select **Keep local** before the last condition is met to keep an export.

For manual cleanup, choose [Activity → Delete session](MAC_SETUP.md#clean-up-one-session). Check the storage estimate and warnings about unrated or unselected clips before confirming. This keeps original imports, ratings, upload records and selected or uploaded clips.

## Framing by content

Start with **Auto detect** or choose a type under **Create → Options → Content style**. For portrait clips, **Podcast or interview** follows sustained turns using word timestamps and visible mouth motion. **Stand-up or panel show** leaves more space for gestures and reactions. Gaming can stack a detected facecam over gameplay. Shared screens keep the full frame.

Use **My clips → Edit → Crop and framing** to adjust individual shots. Check the preview before posting, especially when several people speak at once or a face is obscured.

## Project guides

- [Editorial tools and verification](CHECKLIST/41_EDITORIAL.md)
- [Queue and clip selection](CHECKLIST/38_QUEUE_AND_SELECTION.md)
- [Studio checklist and verification](CHECKLIST/36_STUDIO.md)
- [Framing checklist and validation](CHECKLIST/35_CONTENT_FRAMING.md)
- [Background clipping and restricted links](MAC_SETUP.md#if-a-link-asks-for-verification)
- [Content Groups and publishing setup](CHECKLIST/33_CONTENT_GROUPS.md)
- [Previous Social implementation](CHECKLIST/32_SOCIAL.md)
- [Setup and model selection](CHECKLIST/31_SETUP_AND_MODELS.md)
- [Creator browser and verification](CHECKLIST/30_CREATOR_BROWSER.md)
- [Local AI and automation checklist](LOCAL_AI_CHECKLIST.md)
- [0.5 implementation, benchmarks and release limits](CHECKLIST/29_LOCAL_AI_05.md)
- [Earlier upgrade checklist](UPGRADE_CHECKLIST.md)
- [0.4 implementation, tests and release limits](CHECKLIST/28_UPGRADE_04.md)
- [Private build and release requirements](CHECKLIST/27_PORTABLE_MAC.md)
- [Live capture fix and verification](CHECKLIST/25_LIVE_RETRY.md)
- [Dashboard verification](CHECKLIST/24_STUDIO_DESIGN.md)
- [Desktop design guide](design-system/clipforge/MASTER.md)
- [Installation and daily use](MAC_SETUP.md)
- [Development progress](CHECKLIST/15_PRODUCTION_PROGRESS.md)
- [Recorded test results](CHECKLIST/08_TEST_RESULTS.md)

Clip quality requires human review. Platform access restrictions still apply. No content is posted automatically.

## Development

This repository contains the source and development materials for the macOS application. The project is being built experimentally with OpenAI Codex and local tools. Contributions and issue reports are welcome, but compatibility and APIs may change without notice.
