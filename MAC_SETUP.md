# ClipForge 0.15.6 for Apple Silicon Macs

## Track uploads

Open **Upload → Progress** beside the group tabs. The number on the button counts pending destinations. Choose **All groups** or filter the queue by group. Closing the panel leaves your selected clips and current group in place.

**Upload speed** measures the data ClipForge sends from this Mac, in bytes per second and Mbps. Each direct upload shows bytes sent and a percentage. Transfers fetched by the platform from a hosted link have no local speed reading. At 100% sent the platform may still be processing the file.

**Destinations ready** shows how many destinations in the current batches have finished. A clip sent to two accounts counts twice. **Up next** shows the queue in delivery order with scheduled and retry times. **Social** has the controls for destinations that need attention.

## Clean up one session

In **Activity**, choose **Delete session** beside **Dismiss** or on a skipped source with saved work. Dismiss and Remove leave media on disk. Stop the source and wait for exports and active transfers to finish first.

One dialog shows the total file size, ungraded clips, clips without an upload selection and protected clips. Cancel to finish rating or choosing uploads. Selections count once saved to the upload queue or recorded in upload history. Ticking a box without submitting a choice does not save it.

**Move to Trash** removes the session from Activity, including its saved progress, working files, captured live segments and unselected clips with their generated companions and review footage. The operation keeps original imports, ratings, learning history, selected and uploaded clips, and upload records. It sends no requests to social platforms. The file size is a logical total. Shared disk blocks can reduce the space recovered. Empty Trash in Finder when you are sure. Recovering files from Trash does not restore the queue entry.

If the session changes during confirmation, check the updated counts. ClipForge blocks unsafe paths, custom or renamed outputs it cannot verify, and shared sources. If macOS cannot move a retired folder to Trash, the message gives its location for manual review. An interrupted move before the database update is rolled back on startup.

## Recover a skipped link

Choose **Check again** for a held source or **Use file** for a permitted recording when no clips exist. Both work during other processing. A replacement file keeps the group and starts with uploads off. A successful check returns the link to the queue. YouTube can request verification again at download time.

[Editorial tools and channel research](#editorial-tools-and-channel-research) · [Verification and rollout checklist](CHECKLIST/41_EDITORIAL.md)

[0.11 queue and selection](CHECKLIST/38_QUEUE_AND_SELECTION.md) · **Settings → Models → Choose by source** uses 9B for live streams and the first pass, then 35B for recorded review on qualified Macs. Shorts aim for 30–40 seconds, including punchlines as short as 10 seconds and exceptional endings up to 70 seconds. Drag waiting items in **Activity → Source queue**. Connection failures retry for up to eight minutes. Other recoverable errors get two retries before the queue moves on.

This private build is ad hoc signed. It has no Developer ID signature or Apple notarization. macOS may block a downloaded copy. Use a signed, notarized build for public distribution.

## Music and Trends

Open **Music** in the sidebar to preview tracks, filter by category, and choose which recordings ClipForge may use. Turn on **Choose music automatically** for new clips. Files stay on your Mac. Add local audio you have permission to use. Keep it in place after import. Use **My clips → Edit → Music** to choose a specific track, adjust timing, preview the mix or select **No music**.

In **Settings → Trends**, choose **Refresh trends** to check public YouTube and Instagram Reels references. Background refresh and applying matching ideas to new shorts are independent switches. You can use these without a social login. Optional keyword search needs a YouTube Data API v3 key in Keychain. Public references can guide captions and music timing. Only allowed local tracks can be mixed. See [sources, controls and limits](CHECKLIST/44_MUSIC_TRENDS.md).

## Start clipping

1. If ClipForge is installed, open it from Applications. To install the private ZIP, expand it and drag ClipForge.app to Applications. Quit any older version before replacing it.
2. Choose a local highlight model. In **Creator browser**, choose the work profile for ungrouped links. For Safari, paste the link from **Check in YouTube Studio** into the matching work window to verify the channel. You can also do this later. Qwen3.5 4B needs less memory. ClipForge recommends 9B on Macs with at least 16 GB. The first download includes Whisper for captions and needs about 3.55 GB or 6.46 GB respectively, plus space for media. Leave the app open during setup. An upgrade can reuse the existing 9B cache.
3. In **Create**, paste a supported YouTube or Twitch link or click **Choose video file**. Use material you have permission to process. Choose **Short clips** or **Highlights** beside the category buttons. Leave **By source** selected or choose **Fast** or **Maximum Quality**. Click **Find clips** or **Find highlights**.
4. Keep ClipForge open. **Activity** shows the current step, analyzed duration and any interruption. **Source details** shows technical model choices and coverage. A full progress bar means ClipForge has read the selected footage. Candidate review and encoding can still be running.
5. Go to **My clips → Ready**. **Show in Finder** selects the MP4. **Clips folder** opens the configured root, normally `~/Clips`. Each stream keeps its original local date and channel folder, including after midnight.

### Choose an output

**Short clips** uses your usual export settings. **Highlights** produces one continuous landscape passage per file, normally 1–15 minutes long. Choose **Auto** or a preference of about 1, 2, 5, 10 or 15 minutes. The story and ending take priority. No unrelated footage is inserted to hit a target. Captions are optional and default to the Podcast style when enabled. If a recording is too short, use **Short clips**. When no self-contained passage qualifies, Activity explains the result.

**Recordings** include local files, supported uploads and finished replays. ClipForge builds a timeline for the available recording or requested range, then compares candidates across it before queueing any new clips. A two-minute section is a unit of analysis. The chosen passage can cross sections. For an accessible recorded link, ClipForge downloads the full recording once per job, even if you chose a shorter analysis range. Allow free space for the recording, the audio and video tracks used to assemble it, review footage and exports. Leave the app running. Once the recording is verified, ClipForge reads it locally for analysis and export. Keep imported files available in their original locations. If a replay is still being processed, wait for a complete recording or import a permitted copy. Signing into a work profile does not change source access.

**Temporary video storage** is under the job’s hidden `.smart-work` folder in your Clips or content group folder. A retry reuses a verified recording. If the first transfer stops, the downloader can resume where the provider supports it. ClipForge removes its verified temporary video only after every selected clip has a matching completed render and the exported files pass their checksum checks. No clips selected, a pending review, a failed export or a missing file keeps the recording. The export, local imports, saved analysis and review footage are separate. See [recording checks](CHECKLIST/40_RECORDING_CACHE.md).

**Live sources** use roughly two-minute sections with shared context. A moment can wait for its conclusion. Live Highlights wait for one continuous minute plus context, or for a confirmed end after at least one minute. An interruption starts a new continuous range. If you want to compare moments across the entire broadcast, run its completed replay as a recording.

### Adjust an existing clip

Open **My clips → Edit**. Under **Crop and framing**, use **Zoom**, **Horizontal position**, **Vertical position** and **Camera height** for detected split layouts. A camera embedded in the source covers real pixels. Reframing can exclude the inset, but cannot restore the obscured picture. For weak camera borders, adjust the source boxes. **Restore AI edit suggestion** loads a fresh suggestion for an older automatic split when retained media is available. Save a revision before restoring if you want to keep unsaved changes.

Use **Caption style and text corrections** for an individual clip or **Settings → Export defaults** for defaults. Hover, focus or click Clean white, Bold outline, Translucent box, Podcast, Active word, Karaoke sweep, Gentle pop or Phrase fade. Drag captions inside the guides or use the position controls and **Reset position**. Sample text is labeled. The immediate preview approximates styling. Move to spoken dialogue and click **Render 4 s preview** to check the export subtitle renderer. This short preview is muted. Unsupported characters produce a review message instead of a silent text change. Correct any transcription mistake in the editor.

Use **Render preview** to check broader framing and effects. **Regenerate clip** requires the retained review source. ClipForge validates a new revision before changing which export is shown. If rendering fails, the previous file stays available. **Activity → Retry** resumes the same interrupted analysis with saved evidence. Starting a new source creates a separate job. Keep the source and job folder in place until processing ends.

## Categories, ratings and local learning

Pick **Auto Detect**, **Podcast**, **Gaming**, **Latent** for stand-up and panel shows, or **Anonymous** for general content. **+ Other** creates a category using your chosen editing style. Each category is independent of the destination group. In **My clips**, search by name or category, filter the library and use the selector below a clip to correct its category. This updates organization and future learning. It leaves the current video untouched.

Drag the slider below a clip to rate it from 1 to 10. The arrow keys adjust the rating in steps of 0.1. You can update it while the clip remains in the library. Ratings and approval are separate. To retain an export marked for cleanup, choose **Keep local** before rating it or confirming the last post.

In **Settings → Learn from my ratings**, enable local learning and click **Evaluate ratings**. Each group and category needs at least eight training and four held-out rated clips with scoring evidence. Clips from one source stay together. A stable split reserves about a quarter of sources, so you may need more than twelve ratings. Comparisons check ranking agreement with your ratings and caption style agreement on highly rated clips. **Apply version** appears only after a measured improvement. Choose **Restore originals**, switch off learning or select another validated version to undo the change. No base weights change. This feature runs entirely on your Mac and is separate from Model Lab.

Under **Settings → Appearance**, select a palette and choose **Light**, **Dark** or **System**. System follows the Mac’s appearance. The app remembers both choices and respects reduced motion. At narrow widths, hover over a sidebar icon for its label. **Settings** is the gear near the bottom.

## If a link asks for verification

Direct capture reads the video and audio from an accessible source while ClipForge runs in the background. You can mute your Mac and close browser tabs. In **Activity**, use **Check link** on a failed source for a fresh metadata-only diagnosis. YouTube may require age confirmation, a human check, membership, sign-in or private access. A Safari login is separate from background access. **Choose recording** lets you select an authorized local file with the same category and group and uploads off. Existing recordings in Movies → ClipForge → Browser Recordings are still usable.

## Choose a mode

See **Settings → Models** for the current plan and **Activity → Source details** for job-specific selections. The engine downloads and checks missing models on first use. Sizes are approximate and exclude temporary space and your footage. With the base model installed, PANNs adds 24 MB. On a 16 GB M5, Balanced uses Whisper Large V3 Turbo (1.61 GB extra). Fast uses Whisper Small and the lighter 4B model (3.06 GB if missing). Maximum Quality adds Qwen3-VL 8B (5.78 GB) on suitable hardware. Activity shows which models ran and any fallbacks.

**Settings → Advanced Settings** includes an optional 35B test on eligible Macs. It requires an extra 20.43 GB if the model is missing. A slow result can qualify for recorded review if memory and SSD checks pass.

### Manage model files

Open **Settings** and click **Models** at the top right. Choose a processing mode, select installed models for the four roles and save the mode. **Automatic** restores the hardware-aware default for that role. Audio levels can replace audio event recognition on a smaller Mac. A local adapter locks vision and clip selection to its compatible base.

Under **Model files**, check the revision, disk usage and compatibility before downloading. For **Import folder**, select the directory containing the exact files for the listed revision. ClipForge verifies sizes and checksums against its [local manifest](ai-sidecar/model_manifest.json) before installing a managed copy. Arbitrary checkpoints and executable model code are unsupported.

**Change folder** sets the destination for new downloads and imports. Use **Move to new folder** for eligible installed models. To replace a model, select another for each mode using it, then remove the unused copy and download or import the replacement. Shared cache data may remain. Stop active work before changing models. The startup base, resident models and explicit selections stay protected. Automatic choices may download again when needed.

## Process recordings overnight

1. Add a local recording or supported public recording link in **Create**. Select a mode and click **Queue for later**. Repeat for other recordings. Live links take priority automatically.
2. Before starting, click **Check links** in the overnight queue. ClipForge reads public recording metadata without signing in, downloading the whole video or starting a processing job. A successful check only confirms access at that moment. If you need unattended access to a particular video, queue a permitted recording already on your Mac.
3. Choose **Run for** and click **Start queue**. The default is twelve hours. Keep ClipForge open, plug in the Mac and leave the lid open. Pausing or reaching the time limit allows the current segment and exports to finish.
4. Open **Activity** for the summary. Reopen ClipForge after a crash to resume within the saved time limit. If the time limit expired, start the remaining queue again. Use **My clips → Ready → Show in Finder** for the finished files.

### If YouTube asks for human verification

ClipForge holds the link under **Needs access** and continues other recordings. The held item remains in the queue after a restart. Temporary network failures still get bounded retries. During a YouTube rate limit the scheduler lets local files and Twitch recordings go first.

After the queue finishes or pauses, choose **Check again** to check the link directly. An accessible link goes back into the queue. Choose **Start queue** when ready. **Use file** replaces the link with an authorized local recording in the same group and category. This starts a new job with uploads and automatic removal off. If the original already produced clips or review items, add only the remaining footage separately to avoid duplicates.

Google sign-in for Social happens in the external browser. Direct capture does not use browser cookies or Social credentials.

## Set up Content Groups

**Upgrading from 0.6**  Existing connections remain under **Social → Groups → Existing accounts without a group**. To move a YouTube channel, first create the group and test its profile. Finish pending deliveries. Select **Remove → Confirm removal** for the old connection, then **Connect YouTube** inside the group and authorize the same channel. Removal clears the local grant. Previous clips and upload receipts remain in place. You can leave an existing connection ungrouped if you want to keep using it that way.

1. Open **Social → Groups → Create group**. Give each brand a name and optional description. Under **Advanced settings**, set the title style and up to three priority hashtags. Edit, archive, restore or delete groups from the same screen.
2. Choose **Connect browser profile**. With Safari work profiles enabled, the wizard suggests a matching available name. Use **Test profile**, copy the link, paste it into the named work window and check the channel before selecting **Connect profile**. Each group reserves its own profile.
3. Choose **Connect YouTube**. Use **Advanced settings · Google client** for Google Cloud setup. Enable YouTube Data API v3, configure consent and test users, create a Desktop OAuth client and import its JSON. Sign in once per channel and confirm the displayed name and ID. Use **Add another account** to repeat. ClipForge saves refresh grants only in macOS Keychain and uploads privately.
4. For Instagram and Twitch enter your username, open the platform, sign in and choose **Verify account** after checking the active username. This is your manual confirmation. ClipForge never reads browser cookies, passwords or sign-in data. It stores group settings, account labels and platform identifiers locally.
5. In **Create**, add a link or file and select **Content group**. To use Social, enable **Upload after rendering** and check one or more accounts. Uncheck deletion to keep exported files. Finish with **Find clips** or **Queue for later**. Each group uses a separate folder under **Clips → Groups**, organized by the original start date and creator.
6. Use **Social → Uploads & performance** to review private YouTube videos in Studio. Instagram opens its site, where you choose **Create → Post**. Twitch opens Video Producer for eligible accounts. Check the active account and use **Show in Finder** and the post details to upload manually. Only confirm a permanent, playable copy. A temporary draft is insufficient.

### Performance and keeping local copies

For YouTube, publish manually in Studio after review. **Check YouTube now** uses the connected channel’s official [YouTube Data API](https://developers.google.com/youtube/v3/docs/videos#statistics) to check the video ID, channel, visibility and processing state. Only a processed public upload qualifies. ClipForge checks due uploads on startup and every 48 hours while running. Errors retry after an hour. Hidden or unsupported counts show as unavailable. No background publishing occurs.

Instagram and Twitch use manual tracking. After the upload, verify a permanent saved copy, then click **Confirm I posted this** only after publishing. Enter available views, likes, comments and shares. Browser sessions alone do not grant access to analytics.

When selecting destinations, uncheck **Remove exports only after I rate them and every destination is posted** to keep all exports locally. Every selected destination needs a confirmed post and you must rate the exact export. **Keep local** cancels removal. ClipForge checks ownership and file hashes before removing its MP4, caption script and generated companions. Original recordings, retained review footage, ratings, learning versions, metrics and receipts remain. If a receipt is uncertain, check Studio before retrying. [Read the group setup and privacy guide](CHECKLIST/33_CONTENT_GROUPS.md).

## Set defaults
**Settings** controls clip shape, encoding preset, captions, position and automatic export. Fast targets 720p, Balanced and High Quality target up to 1080p. Choose **Create → Options → Content style** to override detection. **Keep full frame** disables tracking. **Choose split panels** lets you draw fixed camera and gameplay areas. Automatic tracking is used by default for new portrait clips.

### Adjust a shot

In **My clips → Edit**, choose **Follow detected framing** when available. Scrub the original to the section you want to change. Expand **Crop and framing**, then choose **Keep this shot wide** or adjust the main view coordinates and click **Use main view for this shot**. **Reset shot** restores the detected crop. Check **Render preview** before **Create final clip**. Editing a tracked clip preserves the original shot timings through trims and cuts. Extending it beyond the analyzed section keeps those extra frames wide.

Podcast captions default to 62% of portrait height. Use **Caption style and text corrections** to move them for an unusual microphone position. Tight speaker crops may enlarge the original pixels up to four times. Use a high-resolution source or widen the crop for small faces. A face hidden behind another participant, a microphone or the camera angle can require manual correction. Existing exports remain unchanged.

## Troubleshooting

- **Activity** shows source progress, connection problems, rejection reasons and any failed exports. An interrupted analysis can be retried from its saved window. Live recovery allows up to five retries with a 30-second wait and a five-minute ceiling. Authorization failures need a permitted source. Lost minutes of a stream cannot be reconstructed.
- If the app closed while exporting, check **Activity → Export queue & history** for the retained job. Use **Retry** once the cause is fixed. A saved recording window is still raw material. Retry can also process intact fragments from an interrupted recording in the new format. It cannot reconstruct missing frames or older files without a usable index.
- **To review** holds moments that need a decision. Choose **Create final clip** to render.
- In **Missing files**, choose **Find moved clips** and select the folder containing the original MP4s. Only unique, unchanged filenames reconnect. Duplicate matches are skipped. Deleted footage requires a backup or the original recording.
- Use **Settings → Models** to change processing models between jobs. Go to **Settings → Advanced Settings → System & storage** for diagnostics. Model Lab currently requires 9B.
- Link access depends on the platform. Try a permitted local recording if the stream is offline or access is restricted. Open your creator dashboard from **Settings → Creator browser**. Login and saved sessions stay in your chosen browser. ClipForge cannot use that login to download protected sources.
- The bundled engine includes Python, media tools and Python packages. There is no Terminal setup for this build.

See [verification and release notes](CHECKLIST/29_LOCAL_AI_05.md) for developer instructions.

## Repair a missing browser profile

Creator account sign-in uses your chosen external browser. Local file processing works independently of browser profiles.

If a profile disappears, first restore the original browser or profile. In **Social → Groups**, choose **Repair profile**, select the intended replacement, click **Test profile** and verify the window before **Confirm replacement**. YouTube channel IDs and grants stay attached to the group. Remove manual accounts before repair and verify them again afterward. Review paused deliveries in Social before retrying. Update **Settings → Creator browser** separately if the global selection also changed.

### Safari work windows

For manual routing, put a JSON array of work profile names in `~/Library/Application Support/ClipForge/safari-work.json`. Select the corresponding label in Settings and Social → Groups. This replaces the browser picker with work labels and blocks default browser launches through the creator helper. Names are reminders. ClipForge cannot check which Safari window is active. Open the matching window manually, approve Copy link, paste it there and check the account. Complete Google consent per channel. Confirm Instagram and Twitch usernames manually. Source capture uses media audio directly and has no access to Safari logins.

## Editorial tools and channel research

**Installing over an older copy** — Allow the queue, rendering and social transfers to finish. Quit ClipForge, replace the app in your Applications folder with the staged app, then open it. Keep the same working folders and models. Running jobs continue on the older version until you replace it. Avoid opening two versions together.

1. Open **Social → Research** to choose the trend region. India is the initial selection. Choose **Turn off trend feeds** to stay with local copy. The separate YouTube watchlist has its own controls.
2. In **Social → Groups**, create or edit a group. Under **Advanced settings**, set the editorial voice, title style and optional priority hashtags. The automatic voice follows the clip type. Choose the group at intake to use its voice for AI drafting.
3. Use automatic editing for model suggestions. Fast mode, silent excerpts and unavailable suggestions can use local title and transcript fallbacks. **My clips → Post → Review titles and tags** shows available options, the description, tags and matching feed names. Choose a title or edit it. For saved copy, **Suggest fresh copy for this post** is reversible with **Restore saved copy**. Preparing a manual upload writes a separate handoff folder. Check the destination and copy before publishing. Group permissions and the separate private YouTube flow still apply.
4. **Activity → Overnight report** shows a rolling 24-hour summary for the updated app. Source totals refer to jobs that finished during the period. The report also checks for recent missing files, review items and blocked links.
5. Under **Social → Uploads & performance**, verified manual posts can record average percentage watched, average watch time in seconds and subscribers gained. In **Settings → Learn from my ratings**, enable learning and optionally include manually recorded retention for this evaluation. A clip needs a rating, a confirmed post on the same export and at least 50 views. At least eight training examples and four held-out examples with retention are required within the same group and category. Otherwise the evaluation uses ratings alone. Ratings contribute 70% and retention 30% when eligible. Apply a tested version explicitly or restore originals. No base-model weights are changed.

### Public feeds and optional YouTube watchlist

[Google Trends](https://support.google.com/trends/answer/3076011?hl=en-IN) supplies regional search terms every six hours. The [Mastodon trends endpoint](https://docs.joinmastodon.org/methods/trends/) on mastodon.social supplies public hashtags every twelve hours. The feeds receive no clip, transcript, creator account or title query. They do not measure YouTube Shorts or Instagram Reels trends. Unavailable feeds retry later. Matching stays on the Mac.

For channel research, enable YouTube Data API v3 in a Google Cloud project. Create a key restricted to that API. Open **Social → Research → YouTube research key → Add key**. Enter it only in the native dialog. ClipForge stores this separate key in macOS Keychain. The research key cannot authorize private uploads. Watchlist queries send channel and video identifiers to YouTube and consume API quota.

- Choose a group and add a public YouTube @handle or channel ID. **Research only** checks recent public items daily. It does not clip them or use their titles to train a model.
- **Auto-queue for clipping** requires permission. It checks the latest 20 upload entries about every 15 minutes, including processed replays, and looks for live streams hourly. It considers new items after enrollment and streams currently live. Missed short broadcasts, busy channels, provider delays and quotas can limit coverage. Protected or inaccessible media still needs a permitted recording.
- Auto-queued jobs keep their group and saved storage root. Uploads are off for those jobs. Remove a channel to stop future checks. Removing the research key stops monitoring across groups. Already queued jobs stay in Activity.

If a recorded passage cannot be verified, see **Activity → Source details**. A skipped decision leaves the recording in place. If nothing can be approved, use **Retry** to resume from saved evidence. Do not delete the working folder during recovery.

## Category ranking and learning

For 0.12.1 and later, start a new recorded Short as usual. The category buttons select the editing approach. Auto Detect works without a manual choice.

In **Settings → Advanced Settings → Highlight selection**, Category ranking sets the maximum score adjustment. Default 5. Set it to 0 and save to restore the earlier selector for new sources. The category examples ship in a small local model file. No new model download or subscription is needed.

In **Settings → Learn from my ratings**, rate several clips from different recordings in the same category and content group, then select **Evaluate ratings**. Drafts stay inactive. Eligible improvements show a comparison and an **Apply version** button. **Restore originals** turns personal adjustments off. The general category model has a separate control. See [training sources and limitations](CHECKLIST/42_SELECTION_LEARNING.md).

The private Mac installer can wait for the queue to finish and the user to quit. It never stops a running application. The previous version is retained in the exchange folder. If ClipForge is reopened before verification finishes, the update can be deferred. Check the installed version before starting a comparison.
