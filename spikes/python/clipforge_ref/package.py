"""DaVinci export package (spec section 14). Works without Resolve installed."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Sequence

from . import ass_karaoke as ak
from .compose import CropProfile, Layout, build_region_media_cmds
from .fcpxml import build_fcpxml

README = """# {clip_id} - DaVinci Resolve package

Open in DaVinci Resolve (Free or Studio): File > Import > Timeline... and choose `timeline.fcpxml`.

Layout: webcam on video track 2 (top), gameplay on video track 1 (bottom), audio below.
Media paths inside `timeline.fcpxml` are absolute and point at THIS folder. If you move the
folder, re-run "Re-link timeline" in ClipForge (or relink media in Resolve's Media Pool).

Captions: `Captions/subtitles.srt` can be imported via File > Import > Subtitle.
`subtitles.ass` is for burn-in/other tools; Resolve does not import it natively (unverified).

Status: timeline import in DaVinci Resolve 21.1 Free has not been verified yet.
"""


def _run(cmd: Sequence[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({r.returncode}): {' '.join(cmd)}\n{r.stderr[-1500:]}")


def build_package(pkg_dir: Path, clip_id: str, source: str, in_s: float, out_s: float,
                  profile: CropProfile, layout: Layout, words: Sequence[ak.Word],
                  style: ak.CaptionStyle, final_captioned: Optional[Path] = None,
                  final_clean: Optional[Path] = None, extra_meta: Optional[dict] = None) -> Path:
    pkg_dir = Path(pkg_dir)
    media, caps = pkg_dir / "Media", pkg_dir / "Captions"
    media.mkdir(parents=True, exist_ok=True)
    caps.mkdir(parents=True, exist_ok=True)

    for cmd in build_region_media_cmds(source, in_s, out_s, profile, layout,
                                       str(media / "webcam.mov"), str(media / "gameplay.mov"),
                                       str(media / "audio.wav")):
        _run(cmd)

    rel = ak.rebase_words(words, in_s, out_s)
    (caps / "subtitles.ass").write_text(ak.to_ass(rel, style), encoding="utf-8")
    (caps / "subtitles.srt").write_text(ak.to_srt(rel, style), encoding="utf-8")
    (caps / "word_timing.json").write_text(ak.to_word_timing_json(rel), encoding="utf-8")

    (pkg_dir / "timeline.fcpxml").write_text(
        build_fcpxml(clip_id, out_s - in_s, layout, media), encoding="utf-8")

    for src, name in ((final_captioned, "final_captioned.mp4"), (final_clean, "final_clean.mp4")):
        if src:
            shutil.copy2(src, pkg_dir / name)
    thumb_src = final_captioned or final_clean
    if thumb_src:
        _run(["ffmpeg", "-hide_banner", "-y", "-ss", "1", "-i", str(thumb_src),
              "-frames:v", "1", "-q:v", "3", str(pkg_dir / "thumbnail.jpg")])

    meta = {"clip_id": clip_id, "source_in": in_s, "source_out": out_s,
            "layout": layout.__dict__, "caption_style": style.__dict__,
            "crop_profile": {"webcam": profile.webcam.__dict__,
                             "gameplay": profile.gameplay.__dict__}}
    meta.update(extra_meta or {})
    (pkg_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (pkg_dir / "README.md").write_text(README.format(clip_id=clip_id), encoding="utf-8")
    return pkg_dir
