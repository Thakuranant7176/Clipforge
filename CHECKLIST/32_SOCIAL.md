# ClipForge 0.6.0 · Social

17 December 2026 · Private Apple Silicon build

## Daily workflow

1. In **Social → Add account**, choose a platform and browser profile. Repeat for each channel or handle. This uses the creator browser as the default. Each entry keeps the browser you picked when you added it.
2. In **Create**, paste a link or select a file. Switch on **Upload after rendering**, then select one or more accounts. You can turn off deletion to keep local files. Changing the source resets all destinations.
3. Choose **Find clips** or **Queue for later**. When connected channels are selected, confirm the private upload destinations in the Mac dialog. Only the first finished export per highlight goes to Social. A preview never enters the delivery queue. In review mode, the queue starts when you create a final clip.
4. Leave ClipForge running. **Social → Uploads** shows each destination separately. Use **Review in Studio** to edit a private YouTube video. You control publication. For a manual account use **Show in Finder**, **Open**, and the copy buttons under **Post details**. Verify which account is active in the browser.
5. A manual upload stays on disk until you choose **Verify saved copy** and confirm a permanent playable copy on that account. A browser tab, temporary draft or upload in progress is insufficient. If you need an offline backup, disable automatic deletion when adding the source.

## YouTube setup

This private build does not ship with a Google project. Google sign-in in a browser alone cannot authorize the YouTube Data API.

- Use **How to get the Google client file** in the account form. In [Google Cloud](https://console.cloud.google.com/apis/library/youtube.googleapis.com), select a project and enable YouTube Data API v3. Configure the Google Auth Platform audience and consent screen, add test users when in testing, create a [Desktop app OAuth client](https://console.cloud.google.com/auth/clients), and download its JSON. Keep that file private.
- Choose **Import Google client** and select the file on this Mac. Then choose **Connect YouTube** and sign in. The [Google desktop flow](https://developers.google.com/identity/protocols/oauth2/native-app) uses a browser, local callback, state and PKCE. Connect one channel at a time. Selecting an existing channel renews its access.
- ClipForge asks for YouTube upload and read-only access. The Google client and per-channel refresh grants live in ClipForge's own macOS Keychain entries. The settings marker only records that configuration was imported. Operators can supply a client with `CLIPFORGE_YOUTUBE_CLIENT_ID` and `CLIPFORGE_YOUTUBE_CLIENT_SECRET` instead. The engine never reads browser cookies or passwords.
- **Remove** forgets the local grant and pauses pending deliveries. It leaves existing remote videos alone. To withdraw the app's access at Google, use [Google account connections](https://myaccount.google.com/connections). Changing the imported client requires reconnecting channels.
- [YouTube uploads](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert) are private videos, with no publish time and subscriber notifications disabled. The channel ID is checked before transfer and checked again with video ID, visibility and [processing status](https://developers.google.com/youtube/data/reference/rest/v3/videos) after transfer. Google project restrictions and quota apply. A commercial rollout needs a registered project, consent and policy review, real account tests and any required verification.

## Instagram and Twitch

Both use manual browser shortcuts. Names identify your destinations locally. Multiple shortcuts using the same browser profile share the website's active login. Use dedicated profiles when possible. Shortcuts cannot switch a website's active login automatically.

[Instagram's Reel container](https://www.postman.com/meta/instagram/request/5kkpkh6/upload-a-reel-to-an-ig-container) is an intermediate publishing resource. ClipForge cannot save it as a durable, reviewable in-app draft. The [Twitch video API](https://dev.twitch.tv/docs/api/reference/videos) does not expose an upload of an arbitrary local MP4 as a private draft. Use Video Producer if your account supports uploads. ClipForge never publishes to either platform.

## Reliability and local storage

Previously the per-clip form had no per-source routing or verified delivery history. The exporter registered the MP4 before writing its companions, which could leave an indexed video without post details. A manually removed output appeared missing.

- Final renders now prepare the edit JSON, optional ASS captions, posting JSON and a readable `.social.txt` before indexing the MP4. The local director provides the hook, description and hashtags. When editing suggestions are unavailable, the formatter uses dialogue from the rendered intervals or the detected evidence. YouTube uses 100 title characters and a conservative 5,000 UTF-8 bytes for description, Instagram uses 2,200 caption characters with up to five tags, and Twitch uses a conservative 100 and 1,000 characters for title and description. Always review the text.
- SQLite stores the source selection, rendition hashes, platform copy and a separate record for each account. The source identifier and destination set must match on queue startup. Delivery starts only after the local export is indexed. An interrupted transfer without a receipt requires checking Studio before retrying. With a known video ID, retries check processing without creating another upload.
- Cleanup defaults on for a selected source. It requires every destination to have a verified or manually confirmed copy. It checks for an active render, a matching candidate path, standard generated filenames, single-link regular files and matching hashes. It removes the exported MP4 and its generated companion files. Original recordings, retained review windows, unrelated files and other renditions are protected. Receipts and copy remain in Social. Completed cleanup is recorded as uploaded and excluded from the Missing files list.
- Local-only clipping remains available without any social account. No new external packages or AI models are needed.

## Verification

- [x] Exercise multiple accounts, route persistence, source selection, channel mismatch, private-only metadata, upload request headers and error handling with simulated providers.
- [x] Exercise actual Keychain write, read, update and removal with isolated test data.
- [x] Render synthetic footage through FFmpeg, check all companion files and exercise manual confirmation with a simulated dialog.
- [x] Test recovery, ambiguous receipt, partial failure, changed outputs, symlinks, source mismatch and protected original footage.
- [x] Check the production frontend in isolated Brave with simulated native UI calls and a separate local service database.
- [x] Generate copy using a synthetic transcript with local Qwen3.5 9B.
- [ ] Verify live OAuth, channel choice and private upload using a registered Google client and authorized test channels. No Google client is configured here.
- [ ] Confirm manual Instagram and Twitch account workflows against eligible real accounts. Their upload steps remain manual.
- [ ] Complete commercial review, licensing, signing, notarization and independent installation tests.

## Implementation map

- Services and formatting live in `ai-sidecar/social.py`, `social_text.py` and `social_youtube.py`. They use `creator_browser.py`, `distribution.py` and `server.py`.
- Input and processing changes cover `smart_capture.py`, `overnight.py`, `quality.py`, `directors.py`, `held_moments.py`, `render_engine.py`, `quality_store.py` and `pipeline.py`. Test coverage is in `tests/test_social.py` and `tests/test_export05.py`.
- The desktop changes cover `Social.tsx`, `Social.css`, `App.tsx`, `StudioIcons.tsx`, `LiveCapture.tsx`, `ProcessingQueue.tsx`, `PostingReview.tsx` and the desktop package, Tauri and Cargo version files.
