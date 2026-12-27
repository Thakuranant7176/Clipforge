# Music and Trends · 0.14.0

## Acceptance checks

- [x] Organize ten original instrumentals by category and verify the local audio files.
- [x] Add a Music tab with search, category and genre filters, track previews, permission controls and catalog import.
- [x] Add a Trends tab with source, date, links, refresh status and optional preferences.
- [x] Keep media local and use public metadata for research. Allow independent control of refresh and application.
- [x] Exercise the automatic caption and music choices, manual overrides, silence, stale data and offline behavior.
- [x] Render a controlled 30-second short with an original track, check its second loop and verify its gallery record.
- [x] Verify the signed app, settings, library and range playback after installation.
- [ ] Run a live keyword search with a configured YouTube research key. The test currently uses a simulated API response.
- [ ] Review the mix on real clips from different categories. The controlled render does not measure listener preference.

## December 27 verification

The Python regression run passed all 360 tests. A browser fixture using local test responses covered the Music and Trends tabs, category selection, previews, catalog controls, pinned preferences and filtering at 900 px. A controlled 30-second FFmpeg export used Fast Break with bold captions, recorded its matching source, produced music after the 24-second loop and appeared in the isolated gallery. No existing export was replaced.

All four public sources responded during setup. Of 80 references, 17 had recognizable editing cues. Running the selector on metadata from 35 existing exports in an isolated database suggested a track for 23, left 12 with source audio, and found 12 matching trend references. This checked selection only. It did not rerender those clips or assess subjective quality.

The ad hoc signed 0.14.0 bundle passed signature verification. Both queues were idle and there were no active capture sessions or pending exports. The prior build was retained. The relaunched engine reported ready. All ten installed audio endpoints passed full file digest and partial playback checks. The native sidebar showed both pages, 80 references, the 17 ideas and three tracks in Funk & phonk. Automatic music at 38% intensity, six-hour updates and applying ideas were enabled for this installation. Local learning remains off. The original three groups, four accounts and 24 ratings were present after the update. No social delivery was queued.

## Local library

The first library on this Mac has one 24-second OpenAI Sound instrumental per category. WAV files are registered in SQLite. MP3 copies are available in the same folders. Audio stays outside the repository and the app bundle. Fresh installs have an empty library and both trend switches off.

| Category | Title | Style |
| --- | --- | --- |
| Gaming | Fast Break | Brazilian funk |
| Lifestyle | Velvet Meter | Funk |
| Action | Night Switch | Phonk |
| Comedy | Side Eye | Jazz |
| Podcast | Low Light | Ambient |
| Suspense | Thin Ice | Minimal |
| Emotional | After Rain | Felt piano |
| Sports | Home Stretch | Cinematic |
| Wholesome | Small Wonders | Acoustic |
| Education | Under Glass | Electronic |

In **Music**, preview tracks, filter by use or choose **Funk & phonk**. The tempo shown is an estimate and can be half or double the perceived tempo. Clear **Allowed** to exclude a track. Use **Add a licensed track** to set a specific tempo or add a file with your own license and credits. **Import several catalog tracks** accepts up to 150 files at a time. It matches unique, exact catalog names without extensions and skips unknown files. Confirm the recordings and terms yourself before import. A filename cannot establish ownership.

[The previous catalog](43_MUSIC.md) contains 120 acquisition references. No recordings from that catalog or social sites are downloaded. Tracks are referenced in place and checked against their digest before use. Keep the selected file where it is. Reimport if it changes.

## Trend discovery

**Refresh trends** requests public metadata. **Refresh every six hours** repeats that check on the background research worker while ClipForge is running. A failed source is eligible to retry after an hour. Manual updates wait at least a minute between requests per source. The last successful snapshot expires after 48 hours. The app also filters by publication date. It accepts charts under two days old, monthly roundups under 35 days old and other references under 30 days old.

Sources include the [YouTube channel feed](https://www.youtube.com/feeds/videos.xml?channel_id=UCBR8-60-B28hp2BmDPdntcQ), [Kworb's YouTube music chart](https://kworb.net/youtube/trending_music.html) and Instagram Reel examples curated by [Later](https://later.com/blog/instagram-reels-trends/) and [Buffer](https://buffer.com/resources/trending-audio-instagram/). The channel feed covers one channel. Instagram references come from public roundups with publication dates and links to the Reels. Neither source represents a complete platform ranking. Only the chart provides ranks. A page change or access error can temporarily remove coverage.

**Search YouTube by keyword** uses the existing research key in macOS Keychain and the [YouTube Data API](https://developers.google.com/youtube/data/reference/rest/v3/search/list). It sends the entered query and requests recent short videos ordered by views. These may include regular videos. Automatic requests do not include the user's footage, transcript, profile or group details. No Safari access is required.

## Applying an idea

**Apply matching ideas to new shorts** compares title and audio labels with local scene analysis, category, mood and editorial evidence. Explicit rules map the text to a limited set of existing caption and soundtrack choices. Ambiguous entries stay available for reference. **Prefer idea** favors a particular match while it is fresh and compatible with the scene. A preferred reference does not force music onto a clip.

With automatic editing enabled, a suitable idea can change the default highlighted caption style and influence the musical build, pause before a reveal, or backing track. The mixer uses only allowed local files. A manual soundtrack, no-music choice, nondefault caption style or stored edit takes precedence over its corresponding automatic choice. An existing music signal, dense speech or sensitive content can suppress the effect. Long Highlights skip trend styling. Prior exports stay untouched.

Inspect **My clips → Edit → Music** for the inspiration, track and timing. The export's companion edit JSON records the music decision. References are clues about a format. ClipForge does not watch the linked videos, copy their audio, train on them, predict virality or publish a post.
