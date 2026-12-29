# Recording recovery and session cleanup

- [x] Check rounded platform clocks against measured tracks and verify the final excerpt.
- [x] Recover the retained recording without a new transfer. Keep challenged sources resumable.
  - Full decode succeeded. Both tracks matched a second transfer. The last 14.355 seconds passed strict excerpt validation. The first two-minute checkpoint completed after restart.
- [x] Preview local storage and flag missing ratings and upload selections together.
- [x] Protect originals, uploaded or selected clips, ratings, receipts and active work.
- [x] Exercise cleanup, stale confirmations and recovery using disposable sessions.
- [x] Verify the installed Account build and inspect the queue without deleting customer media.

Both previously challenged links later passed a metadata check and returned to the queue. The recovered source started processing from the local cache. A metadata check cannot guarantee continued platform access.

## Verification scope

The 25 focused tests passed in the main worktree and with the packaged engine. A separate component check exercised warning text, cancel, confirmation and success. A disposable session moved to the real macOS Trash and kept its original file and rating. Only preview requests were sent against real sessions. One completed session showed two protected clips, zero missing ratings and zero unselected clips. The active job refused cleanup.

The installed private Account build includes the existing Account interface and engine alongside the main changes. Standalone main does not include every Account feature. The original application bundle and a database backup were retained during installation.

- [ ] Verify final exports for the three queued sources after processing finishes.
- [ ] Verify native keyboard and VoiceOver interaction with the confirmation in the desktop webview.
