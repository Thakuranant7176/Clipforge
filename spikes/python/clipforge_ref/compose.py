"""Vertical 9:16 composition (spec section 11). Builds FFmpeg argv lists; no shell."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True)
class Layout:
    width: int = 1080
    height: int = 1920
    top_pct: float = 35.0   # webcam share; 30/35/40 presets or custom
    fps: int = 30

    def regions(self):
        """(webcam_w, webcam_h, game_w, game_h); heights forced even for yuv420p."""
        top_h = int(round(self.height * self.top_pct / 100.0 / 2.0)) * 2
        return self.width, top_h, self.width, self.height - top_h


@dataclass(frozen=True)
class CropProfile:
    webcam: Rect
    gameplay: Rect
    webcam_focus: tuple = (0.5, 0.5)
    gameplay_focus: tuple = (0.5, 0.5)


def cover_crop(src: Rect, region_w: int, region_h: int, focus=(0.5, 0.5)) -> Rect:
    """Largest crop inside `src` with the region's aspect ratio (no distortion, no bars)."""
    target = region_w / region_h
    if src.w / src.h > target:          # source too wide -> trim width
        h = src.h
        w = int(round(h * target))
    else:                               # source too tall -> trim height
        w = src.w
        h = int(round(w / target))
    w, h = min(w, src.w), min(h, src.h)
    x = src.x + int(round((src.w - w) * min(max(focus[0], 0.0), 1.0)))
    y = src.y + int(round((src.h - h) * min(max(focus[1], 0.0), 1.0)))
    return Rect(x, y, w, h)


def visible_fraction(src: Rect, crop: Rect) -> float:
    return (crop.w * crop.h) / (src.w * src.h)


def escape_filter_value(value: str) -> str:
    """Escape a filtergraph option value for BOTH ffmpeg parsing levels (argv, no shell).

    Level 2 (option parser): escape ' and ':'. Level 1 (filtergraph parser): escape
    backslash, quote and the specials []=;, . Single-quoting alone is NOT enough:
    the e2e test with a path containing ": " proved it (see 08_TEST_RESULTS T-004).
    """
    v = value.replace("\\", "/")                      # normalise Windows separators
    l2 = v.replace("'", "\\'").replace(":", "\\:")
    return "".join("\\" + ch if ch in "\\'[]=;," else ch for ch in l2)


def build_filter_graph(profile: CropProfile, layout: Layout,
                       ass_path: Optional[str] = None,
                       fontsdir: Optional[str] = None) -> str:
    cw, ch, gw, gh = layout.regions()
    cam = cover_crop(profile.webcam, cw, ch, profile.webcam_focus)
    game = cover_crop(profile.gameplay, gw, gh, profile.gameplay_focus)
    g = (f"[0:v]split=2[a][b];"
         f"[a]crop={cam.w}:{cam.h}:{cam.x}:{cam.y},scale={cw}:{ch}:flags=lanczos,setsar=1[cam];"
         f"[b]crop={game.w}:{game.h}:{game.x}:{game.y},scale={gw}:{gh}:flags=lanczos,setsar=1[game];"
         f"[cam][game]vstack=inputs=2,fps={layout.fps}")
    if ass_path:
        g += f",ass=filename={escape_filter_value(ass_path)}"
        if fontsdir:
            g += f":fontsdir={escape_filter_value(fontsdir)}"
    return g + "[v]"


def build_render_cmd(source: str, out: str, in_s: float, out_s: float,
                     profile: CropProfile, layout: Layout = Layout(),
                     ass_path: Optional[str] = None, fontsdir: Optional[str] = None,
                     encoder: str = "libx264", loudnorm: bool = False,
                     ffmpeg: str = "ffmpeg") -> List[str]:
    if not 10 <= out_s - in_s <= 90:
        raise ValueError("clip duration must be within 10..90 seconds (spec section 9)")
    dur = out_s - in_s
    afilter = "aresample=async=1:first_pts=0"
    if loudnorm:
        afilter += ",loudnorm=I=-16:TP=-1.5:LRA=11"
    if encoder == "libx264":
        venc = ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]
    elif encoder == "h264_videotoolbox":     # macOS, LGPL-friendly (D-009)
        venc = ["-c:v", "h264_videotoolbox", "-b:v", "10M"]
    else:
        raise ValueError(f"unsupported encoder {encoder!r}")
    return [ffmpeg, "-hide_banner", "-y",
            "-ss", f"{in_s:.3f}", "-i", source, "-t", f"{dur:.3f}",
            "-filter_complex", build_filter_graph(profile, layout, ass_path, fontsdir),
            "-map", "[v]", "-map", "0:a:0", "-af", afilter,
            *venc, "-pix_fmt", "yuv420p", "-r", str(layout.fps), "-g", str(layout.fps * 2),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", out]


def build_region_media_cmds(source: str, in_s: float, out_s: float, profile: CropProfile,
                            layout: Layout, webcam_out: str, gameplay_out: str,
                            audio_out: str, ffmpeg: str = "ffmpeg") -> List[List[str]]:
    """Separate editable media for the DaVinci package (spec section 14)."""
    cw, ch, gw, gh = layout.regions()
    cam = cover_crop(profile.webcam, cw, ch, profile.webcam_focus)
    game = cover_crop(profile.gameplay, gw, gh, profile.gameplay_focus)
    dur = f"{out_s - in_s:.3f}"
    base = [ffmpeg, "-hide_banner", "-y", "-ss", f"{in_s:.3f}", "-i", source, "-t", dur]
    venc = ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
            "-r", str(layout.fps), "-an"]
    return [
        base + ["-vf", f"crop={cam.w}:{cam.h}:{cam.x}:{cam.y},scale={cw}:{ch}:flags=lanczos,setsar=1",
                *venc, webcam_out],
        base + ["-vf", f"crop={game.w}:{game.h}:{game.x}:{game.y},scale={gw}:{gh}:flags=lanczos,setsar=1",
                *venc, gameplay_out],
        base + ["-vn", "-af", "aresample=async=1:first_pts=0", "-c:a", "pcm_s16le",
                "-ar", "48000", "-ac", "2", audio_out],
    ]
