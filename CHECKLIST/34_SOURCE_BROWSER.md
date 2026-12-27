> Historical feature removed in 0.7.4. See [background clipping](../MAC_SETUP.md#if-a-link-asks-for-verification).

# ClipForge Browser · 0.7.1

## When YouTube asks for verification

1. Open **Activity**. On the failed link choose **Open in ClipForge Browser**. For a fresh source, use **Create → Open browser** after pasting the YouTube or Twitch link. Choose the content group first if applicable.
2. Complete any platform verification in the browser window yourself. Use only material you are allowed to record. If the site still requires an unsupported login, use the external creator dashboard to obtain an authorized copy and **Choose video file** in ClipForge.
3. Play the video and unmute it. Make the whole player visible. Use **Record player** and confirm recording. If macOS asks for permission, enable access for the indicated ClipForge app under **System Settings → Privacy & Security → Screen & System Audio Recording**. Reopen the app if requested.
4. Leave the player visible and stationary. Avoid scrolling, switching videos or using full screen. Player controls, subtitles, ads and overlays inside the video area can appear in the recording. Wait for **Stop & find clips** before counting the section you want to record.
5. Choose **Stop & find clips** when you have enough context. Local analysis starts after recording finishes. An interrupted recording may return to Create for review. Check **Activity** for progress and **My clips** for finished exports. The earlier failed link is a separate entry and can be dismissed.

**Use link** returns the address to Create and uses direct public access. It does not transfer the browser session to the downloader. For a link that only plays inside ClipForge Browser, use **Record player** instead.

## Storage and privacy

- The browser uses WebKit on macOS 15 or later. It runs separately from the dashboard. Browser site data uses a separate store for each selected content group. The ungrouped browser uses its own default store. **Clear data** clears the open playback profile. Clear it before deleting a group if you want to remove the site's stored data.
- ClipForge does not import Brave cookies, pass browser sessions to the downloader or automate verification. Creator sign-in and posting still use the configured external browser. Google OAuth is separate from playback.
- Only the visible player rectangle of the helper's own window is selected. Web Audio supplies sound from the playing video. The microphone and system-wide audio are disabled. Protected playback, blocked audio access, embedded login restrictions or unsupported players can prevent recording.
- Original MP4s are retained under `~/Movies/ClipForge/Browser Recordings/Personal` or a group ID folder. Final clips follow the existing group and date rules. This recovery flow starts local analysis with uploads and automatic cleanup off. No accounts are inherited from the failed source.
- Capture is real-time and requires free space for the original, temporary sound and final combined recording. Output is limited by the visible player's size, source resolution and screen scale, up to 1920 pixels on the long side at a target of 30 fps. A direct source or authorized original file is preferable for long streams or maximum quality.

## Development

The macOS packaging script builds the Swift helper in `desktop/source-browser` and signs it inside the app. The Tauri command in `desktop/src-tauri/src/source_browser.rs` communicates over inherited pipes and checks hosts, group IDs and returned paths. The helper uses Apple frameworks and the existing bundled FFmpeg. No new AI models are needed. For local development, build the Swift main and PlayerAudio sources together with Swift 5 mode and an arm64 macOS 15 target. The debug bridge looks for `desktop/src-tauri/target/debug/ClipForgeBrowser`. For a full recording test use the packaged app with its bundled FFmpeg or compile the separate BROWSER_TEST harness with Tests.swift, a local test page and an FFmpeg path. The release helper does not include the test harness.
