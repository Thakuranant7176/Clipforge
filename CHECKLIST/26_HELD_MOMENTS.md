# 26 — Recovering moments at the end of a window

December 16, 2026 · Desktop 0.2.9 · Pipeline 2.3.1

Both sources began on December 15. Their archives correctly stayed in that date after midnight. At the first check neither source had a final output. Live Insaan had only rejected predictions. Two elvisb1t events scored above the configured cutoff and had complete directed boundaries, but were held near the end of their windows. The recorder carried video forward. The next pass relied on a fresh nomination, so the original selection could be forgotten before automatic cleanup.

## Current sessions

Recovered the available Twitch event and made a separate editorial cut of the YouTube choice and reaction from retained footage. Both used local caption timing corrections, the existing editor and final export queue. The Live Insaan edit is a manual selection. The Twitch edit uses revised boundaries and a corrected title because the detector description did not match the audio. Neither is evidence of an automatic end-to-end export by the new code. No settings, historical predictions, training feedback, or permissions were changed. Earlier discarded Twitch footage was unavailable.

- **Live Insaan** · Swim for it — did we get the good ending? · 45.4 seconds of video · 100,994,079 bytes.
- **elvisb1t** · Bond is still in training · 34.5 seconds of video · 74,091,067 bytes.

Both MP4s decoded fully, with H.264 at 1080 × 1920 and AAC starting at zero. Audio duration differed from video by 0.105 s and 0.094 s respectively. Inspected sample captioned frames, received HTTP 206 from each final media route and confirmed one existing output per active source. No claim of frame-perfect perceptual sync or perfect transcription.

## Pipeline change

The detector marks complete, eligible events held solely for overlap. The next pass queries only that session and available time range. It checks eligibility, gaps, review preferences, existing selections and hourly limits, then remaps timing to the new retained window for the ordinary export path. Incomplete or unsupported events are never automatically promoted by this path. Overlapping detections cannot supersede an exported or approved clip.

Using an isolated pre-recovery SQLite copy and the actual next Twitch window, the original decision had zero moments. The new resolver returned one automatic selection at 28.899–58.859 seconds in that window, mapping to 688.963–718.923 seconds in the session. The edit validator accepted it. Marking it exported in the isolated copy and rerunning returned zero. No automated suite or model benchmark ran. Changed modules compiled, matched their installed copies and imported from the managed environment. The active processes were intentionally left running on their existing code. The next normal launch loads the changes. A fresh live automatic export with the new pipeline is still unverified.
