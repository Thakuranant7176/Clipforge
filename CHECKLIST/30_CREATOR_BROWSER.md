# ClipForge 0.5.1 • Creator browser

17 December 2026 • Private build for Apple Silicon

## What changed

The old dashboard launcher passed every URL to macOS without a browser preference. Google consent had a separate call with the same behavior. Both now use a shared launcher. On this Mac the owner confirmed the Brave profile in a local test window and it was saved as **Brave · Editing**. The preference stays outside the repository, ZIP, backups of the clip database and exported videos. Other installations start with the system browser.

- **Settings → Creator browser** shows the current selection. Choose a different profile or the system browser to switch. The setting persists on this Mac. Use Refresh after adding a profile.
- **My clips → Prepare a post → Open YouTube upload** selects the MP4 in Finder and requests the YouTube upload page in the chosen profile. Check the channel and choose the file in the browser. Instagram, TikTok, Twitch and YouTube Studio links use the same selection.
- Sign-in stays in the browser. Choosing a profile does not grant API upload permission or authorize source downloads. The existing YouTube API integration requires a registered client, separate consent and explicit approval. It is disabled on this installation. No automatic posting was added.

## Implementation

The new native commands in `desktop/src-tauri/src/creator_browser.rs` use the bundled isolated Python runtime to run `ai-sidecar/creator_browser.py` without loading the AI engine. Changes in `lib.rs` and `system.rs` register the commands and locate the bundle. Only named destinations are accepted. `distribution.py` reports the browser on the review screen and routes the optional Google consent flow through the same launcher. UI changes are in `App.tsx`, `CreatorBrowser.tsx`, `PostingReview.tsx` and `Studio.css`.

The app stores the choice atomically in `~/Library/Application Support/ClipForge/creator-browser.json` with owner-only permissions. Brave names can be private on macOS. The picker checks standard profile directory metadata and displays the folder ID where a local label is unavailable. It never reads browser files, cookies, logins or account addresses. The launcher checks folder identity on every request, rejects symlinks, detects replacement or deletion and refuses to switch to another profile after a launch error. It uses a dedicated Brave window with [Chromium profile selection flags](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/chrome/common/chrome_switches.h). The default browser setting for other apps remains unchanged. A Brave profile can contain several Google accounts or channels. Confirm the selected channel before posting.

## Checks

- An actual local test page opened in Brave with the requested profile. The owner confirmed the active profile was Editing. An independent process read back the saved selection.
- 152 Python and two Rust tests passed. `ai-sidecar/tests/test_creator_browser.py` covers selection, reset, missing or replaced profiles, stale screen selections, damaged configuration, untrusted arguments, launch failure and OAuth routing with no login or network transfer.
- The production TypeScript, Vite and Tauri builds, ZIP checksum and extracted ad hoc signature verification passed. The idle 0.5.0 app was backed up before replacement. The installed 0.5.1 app launched with 9B ready. Six existing MP4s remained available.
- Headless Brave exercised the production frontend with the installed review service and a simulated Tauri bridge. The creator setting and post review showed the selected profile. YouTube dashboard, YouTube upload and Instagram actions used the expected profile, with Finder selection for posting. The installed native helper separately issued a successful YouTube Studio launch request. The signed-in channel was not inspected. No upload, scheduling or publishing took place.
- The ZIP remains a private, ad hoc signed build. The [0.5 release limits](29_LOCAL_AI_05.md#distribution-limits-and-remaining-work) still apply.

Archive SHA-256 `a948404abd45f30b1a4794189d25314f2f286211b551d8a1d0852115288ec7de`
