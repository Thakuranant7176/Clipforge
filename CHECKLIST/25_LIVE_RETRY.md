# 25 — Live capture and retry, 0.2.9

## Diagnosis

An initial YouTube live connection failed before any media arrived. Retry reused a terminal recorder. The old UI showed a recording phase even on that failure. A public metadata request received YouTube verification guidance mentioning cookies. The installed app returned a real preview using the configured Brave profile. The original sanitized error cannot establish whether the first failure was browser access or verification.

## Changes

- Signed-in YouTube live resolution uses the same app process as preview. An in-memory 90-second result can be shared. Explicit retries and reconnections refresh it. The recorder has a bounded wait. An already running browser lookup can finish in the background after cancellation. No new credentials or permission grants are required by this change.
- An initial retry discards the failed recorder, uses current browser preferences and preserves the job's source and output settings. Duplicate active sources are rejected. Existing captured footage stays on the recovery path.
- A successful FFmpeg launch alone no longer sets the live status to recording. Media bytes or a closed segment must be observed. The dashboard separates connecting, waiting, recording and failure. YouTube verification guidance and local browser access errors receive different messages.

## Manual verification

The release build and Python compilation completed. Backed up the prior bundle, modified managed service files, database and failed checkpoint, then installed and signature-verified the new bundle. The local service reported 0.2.9. The restored card showed zero active and a failed connection. One click on Retry restored the user's existing live source, first connecting and then waiting for video. The service reported Connected and Recording live stream. The first local segment grew from 17,039,408 to 32,505,904 bytes in its date and creator directory. Automatic export was enabled. This checks live input and retry. A finished highlight requires analysis and a qualifying moment. No automated suite or model benchmark ran.
