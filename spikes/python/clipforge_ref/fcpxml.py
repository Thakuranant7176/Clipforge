"""Editable DaVinci timeline via FCPXML (spec section 14).

STATUS: generated XML is validated for well-formedness and internal consistency
only. It has NOT been imported into DaVinci Resolve (no Resolve in the build
sandbox). Two things are explicitly UNVERIFIED and must be tested on the Mac:
  * FCPXML version acceptance (we emit 1.8 with asset@src; community guidance
    for Resolve is "use <= 1.9, plain .fcpxml not .fcpxmld")
  * adjust-transform position units (assumed: percent of frame height)
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

from .compose import Layout

FCPXML_VERSION = "1.8"
# UNVERIFIED assumption (T-FCPXML-POS): position units = % of frame height.
POSITION_PERCENT_OF_FRAME_HEIGHT = True


def rational(frames: int, fps: int) -> str:
    return "0s" if frames == 0 else f"{frames}/{fps}s"


def position_units(px_up: float, frame_h: int) -> float:
    """Pixels (positive = up) -> FCPXML position value."""
    return round(px_up * 100.0 / frame_h, 4)


def region_positions(layout: Layout):
    """(webcam_y, gameplay_y) position values to place regions top/bottom."""
    _, cam_h, _, game_h = layout.regions()
    cam_up = layout.height / 2 - cam_h / 2
    game_up = layout.height / 2 - (cam_h + game_h / 2)
    return position_units(cam_up, layout.height), position_units(game_up, layout.height)


def build_fcpxml(clip_id: str, duration_s: float, layout: Layout, media_dir: Path,
                 webcam_file: str = "webcam.mov", gameplay_file: str = "gameplay.mov",
                 audio_file: str = "audio.wav", version: str = FCPXML_VERSION) -> str:
    fps = layout.fps
    frames = int(round(duration_s * fps))
    if frames <= 0:
        raise ValueError("duration must be positive")
    dur = rational(frames, fps)
    fd = f"1/{fps}s"
    cw, ch, gw, gh = layout.regions()
    media_dir = Path(media_dir).resolve()
    cam_y, game_y = region_positions(layout)

    root = ET.Element("fcpxml", version=version)
    res = ET.SubElement(root, "resources")
    ET.SubElement(res, "format", id="r1", name=f"FFVideoFormat{layout.width}x{layout.height}p{fps}",
                  frameDuration=fd, width=str(layout.width), height=str(layout.height),
                  colorSpace="1-1-1 (Rec. 709)")
    ET.SubElement(res, "format", id="r2", name=f"FFVideoFormat{cw}x{ch}p{fps}",
                  frameDuration=fd, width=str(cw), height=str(ch))
    ET.SubElement(res, "format", id="r3", name=f"FFVideoFormat{gw}x{gh}p{fps}",
                  frameDuration=fd, width=str(gw), height=str(gh))
    ET.SubElement(res, "asset", id="r4", name="Webcam", start="0s", duration=dur,
                  hasVideo="1", format="r2", src=(media_dir / webcam_file).as_uri())
    ET.SubElement(res, "asset", id="r5", name="Gameplay", start="0s", duration=dur,
                  hasVideo="1", format="r3", src=(media_dir / gameplay_file).as_uri())
    ET.SubElement(res, "asset", id="r6", name="Audio", start="0s", duration=dur,
                  hasAudio="1", audioSources="1", audioChannels="2", audioRate="48000",
                  src=(media_dir / audio_file).as_uri())

    lib = ET.SubElement(root, "library")
    ev = ET.SubElement(lib, "event", name="ClipForge")
    proj = ET.SubElement(ev, "project", name=clip_id)
    seq = ET.SubElement(proj, "sequence", format="r1", duration=dur, tcStart="0s",
                        tcFormat="NDF", audioLayout="stereo", audioRate="48k")
    spine = ET.SubElement(seq, "spine")
    game = ET.SubElement(spine, "asset-clip", ref="r5", name="Gameplay", offset="0s",
                         start="0s", duration=dur, format="r3", tcFormat="NDF")
    ET.SubElement(game, "adjust-transform", position=f"0 {game_y}", scale="1 1")
    cam = ET.SubElement(game, "asset-clip", ref="r4", name="Webcam", lane="1", offset="0s",
                        start="0s", duration=dur, format="r2", tcFormat="NDF")
    ET.SubElement(cam, "adjust-transform", position=f"0 {cam_y}", scale="1 1")
    ET.SubElement(game, "asset-clip", ref="r6", name="Audio", lane="-1", offset="0s",
                  start="0s", duration=dur, audioRole="dialogue")

    ET.indent(root)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'
            + ET.tostring(root, encoding="unicode") + "\n")
