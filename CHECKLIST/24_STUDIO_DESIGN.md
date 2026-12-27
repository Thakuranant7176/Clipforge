# 24 — ClipForge 0.2.8 desktop design

2026-12-14 · [Design guide](../design-system/clipforge/MASTER.md)

The four primary sections remain. Home puts the source first, with a shortcut to the configured output directory and a row of real previews. Advanced tools and manual detection controls are collapsed initially. No change to detection, model selection or export policy.

The local service adds GET `/quality/gallery`. The desktop and managed service must be updated together. The response includes file availability and compact display metadata. The full candidate route remains available for detailed review. Local frame extraction supplies the posters, with up to 36 entries cached in memory. My clips initially shows up to 12 matches and can show more.

Manual verification on this Mac covered the native build, startup, all four sections, retaining an unsubmitted URL between video and live modes, the local file control, framing and caption options, playback, opening and closing the editor without saving, and opening the configured Clips folder. Three playable tiles appeared on Home. My clips separated three available exports from seven missing ones. Both gallery and full candidate queries identified three existing outputs. Missing media was left untouched.

No new capture, download, edit save, export, inference benchmark or automated test suite was run for this design change. Earlier capture and recovery limitations remain documented in [22](22_EXPORT_RECOVERY.md) and [23](23_SIMPLE_DASHBOARD.md).
