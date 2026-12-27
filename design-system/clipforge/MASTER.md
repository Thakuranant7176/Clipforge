# ClipForge desktop design

Adapted from [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/tree/dc798091282c826f85948d65968ac75492e62b9d) for a local video editing dashboard. The app bundles its typeface and icons. The skill is a design resource only.

## Everyday tasks

- Home starts with the source. Keep one primary action beside the input. Retain the pasted URL between Video link and Live stream. Keep framing and caption overrides in Customize.
- Show up to three existing exports on Home. Give each a readable title, creator, duration, playback, Finder access and editing when the source is available.
- My clips separates available exports, clips awaiting review, and missing files. Show the available clips first. Keep search and filters in this view.
- Activity handles active sources and history. Settings holds preferences. Keep diagnostics and specialist tools behind a disclosure.

## Appearance and behavior

Use the tokens in `desktop/src/Studio.css`. Navy surfaces keep focus on the video. Blue indicates primary actions, pink marks the selected source and keyboard focus, and green indicates readiness. Pair color with text or an additional visual indicator. Use the bundled DM Sans, consistent SVG strokes and large controls. Preserve the complete frame and original aspect ratio when playing portrait clips.

Keep motion short and respect reduced motion. Reserve gallery space while loading. Load local still frames near the viewport, avoid autoplay and keep transcripts out of the gallery response. Keep a visible keyboard focus indicator, descriptive playback labels and the skip link. Check the installed window at 1280 × 840 and retain scrolling for smaller windows or expanded options.
