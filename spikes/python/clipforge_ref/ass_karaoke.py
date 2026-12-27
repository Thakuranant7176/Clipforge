"""Gaming Bold caption engine (spec section 12).

Design (D-005): one ASS Dialogue event per *word state*. Each event shows the
whole caption page and colours exactly the active word. ASS `\\k` karaoke tags
are deliberately NOT used: they leave words highlighted after they are spoken,
but the spec requires the highlight to return to the base colour.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from typing import List, Sequence


MIN_SPACING = 0.02  # seconds; keeps every event >= 2 cs even for glitchy ASR timing


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # seconds, clip-relative
    end: float


@dataclass(frozen=True)
class CaptionStyle:
    name: str = "GamingBold"
    font: str = "Poppins"
    bold: bool = True
    size: int = 128
    base_color: str = "#FFFFFF"
    highlight_color: str = "#FFD84D"
    outline_color: str = "#101010"
    outline: int = 10
    shadow: int = 4
    play_w: int = 1080
    play_h: int = 1920
    margin_v: int = 560          # distance of caption bottom from frame bottom
    margin_lr: int = 90          # safe side margins
    uppercase: bool = True
    max_chars_per_line: int = 14
    max_lines: int = 2
    pop_scale: int = 108         # active word starts at this % and settles to 100
    pop_ms: int = 80
    max_gap: float = 0.8         # silence that forces a new page
    hold_gap: float = 0.25       # gaps up to this keep the highlight on the previous word
    tail: float = 0.20           # page stays after the last word


def ass_style_color(hex_rgb: str, alpha: int = 0) -> str:
    r, g, b = _rgb(hex_rgb)
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def ass_inline_color(hex_rgb: str) -> str:
    r, g, b = _rgb(hex_rgb)
    return f"&H{b:02X}{g:02X}{r:02X}&"


def _rgb(hex_rgb: str):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", hex_rgb.strip())
    if not m:
        raise ValueError(f"bad colour {hex_rgb!r}")
    v = int(m.group(1), 16)
    return (v >> 16) & 255, (v >> 8) & 255, v & 255


def sanitize_words(words: Sequence[Word]) -> List[Word]:
    """Drop blanks, force monotonic starts, give degenerate words a minimum length."""
    out: List[Word] = []
    last_start = 0.0
    for w in words:
        t = re.sub(r"\s+", " ", w.text).strip()
        if not t:
            continue
        s = max(w.start, last_start + MIN_SPACING) if out else max(w.start, 0.0)
        e = max(w.end, s + 0.04)
        out.append(Word(t, s, e))
        last_start = s
    return out


def rebase_words(words: Sequence[Word], clip_start: float, clip_end: float) -> List[Word]:
    """Words fully/partly inside the clip, shifted so the clip starts at t=0."""
    dur = clip_end - clip_start
    out = []
    for w in words:
        if w.end <= clip_start or w.start >= clip_end:
            continue
        out.append(Word(w.text, max(0.0, w.start - clip_start), min(dur, w.end - clip_start)))
    return out


def _wrap(words: Sequence[Word], max_chars: int) -> List[List[int]]:
    lines: List[List[int]] = [[]]
    width = 0
    for i, w in enumerate(words):
        add = len(w.text) + (1 if lines[-1] else 0)
        if lines[-1] and width + add > max_chars:
            lines.append([])
            width = 0
            add = len(w.text)
        lines[-1].append(i)
        width += add
    return lines


def paginate(words: Sequence[Word], style: CaptionStyle) -> List[List[Word]]:
    pages: List[List[Word]] = []
    cur: List[Word] = []
    for w in words:
        if cur:
            gap = w.start - cur[-1].end
            sentence_end = cur[-1].text[-1] in ".?!" and len(cur) >= 3
            too_big = len(_wrap(cur + [w], style.max_chars_per_line)) > style.max_lines
            if gap > style.max_gap or sentence_end or too_big:
                pages.append(cur)
                cur = []
        cur.append(w)
    if cur:
        pages.append(cur)
    return pages


def _clean(text: str, upper: bool) -> str:
    text = text.replace("{", "").replace("}", "").replace("\\", "")
    return text.upper() if upper else text


def _cs(t: float) -> int:
    return int(round(t * 100))


def _ts(cs: int) -> str:
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _page_text(page: Sequence[Word], active: int, style: CaptionStyle) -> str:
    hi = ass_inline_color(style.highlight_color)
    pop = (f"\\fscx{style.pop_scale}\\fscy{style.pop_scale}"
           f"\\t(0,{style.pop_ms},\\fscx100\\fscy100)") if style.pop_scale != 100 else ""
    lines = []
    for line in _wrap(page, style.max_chars_per_line):
        toks = []
        for i in line:
            t = _clean(page[i].text, style.uppercase)
            toks.append(f"{{\\c{hi}{pop}}}{t}{{\\r}}" if i == active else t)
        lines.append(" ".join(toks))
    return "\\N".join(lines)


def build_events(words: Sequence[Word], style: CaptionStyle):
    """Return [(start_cs, end_cs, text, active_index_or_None, page_index)]."""
    ev = []
    pages = paginate(sanitize_words(words), style)
    for pi, page in enumerate(pages):
        next_page_start = pages[pi + 1][0].start if pi + 1 < len(pages) else None
        for i, w in enumerate(page):
            nxt = page[i + 1] if i + 1 < len(page) else None
            if nxt is None:
                end = w.end + style.tail
                if next_page_start is not None:      # never overlap the next page
                    end = min(end, next_page_start)
            elif nxt.start - w.end <= style.hold_gap:
                end = nxt.start                 # highlight hands over without flicker
            else:
                end = w.end
            if nxt is not None:
                end = min(end, nxt.start)
            s, e = _cs(w.start), max(_cs(end), _cs(w.start) + 1)
            ev.append((s, e, _page_text(page, i, style), i, pi))
            if nxt is not None and nxt.start - w.end > style.hold_gap:
                rs, re_ = _cs(w.end), _cs(nxt.start)
                if re_ > rs:                     # page stays up, nothing highlighted
                    ev.append((rs, re_, _page_text(page, -1, style), None, pi))
    return ev


def to_ass(words: Sequence[Word], style: CaptionStyle = CaptionStyle()) -> str:
    bold = -1 if style.bold else 0
    header = f"""[Script Info]
; Generated by ClipForge reference engine
ScriptType: v4.00+
PlayResX: {style.play_w}
PlayResY: {style.play_h}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: None

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: {style.name},{style.font},{style.size},{ass_style_color(style.base_color)},{ass_style_color(style.highlight_color)},{ass_style_color(style.outline_color)},&H80000000,{bold},0,0,0,100,100,0,0,1,{style.outline},{style.shadow},2,{style.margin_lr},{style.margin_lr},{style.margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [f"Dialogue: 0,{_ts(s)},{_ts(e)},{style.name},,0,0,0,,{text}"
             for s, e, text, _a, _p in build_events(words, style)]
    return header + "\n".join(lines) + "\n"


def to_srt(words: Sequence[Word], style: CaptionStyle = CaptionStyle()) -> str:
    """Page-level SRT (no per-word colouring; SRT cannot express it portably)."""
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        h, rem = divmod(ms, 3600000)
        m, rem = divmod(rem, 60000)
        s, ms = divmod(rem, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    out = []
    for n, page in enumerate(paginate(sanitize_words(words), style), 1):
        text = "\n".join(" ".join(_clean(page[i].text, style.uppercase) for i in line)
                         for line in _wrap(page, style.max_chars_per_line))
        out.append(f"{n}\n{ts(page[0].start)} --> {ts(page[-1].end + style.tail)}\n{text}\n")
    return "\n".join(out)


def to_word_timing_json(words: Sequence[Word], source: str = "unknown") -> str:
    return json.dumps({"schema": 1, "timing_source": source,
                       "words": [{"text": w.text, "start": round(w.start, 3),
                                  "end": round(w.end, 3)} for w in sanitize_words(words)]},
                      indent=2)


def with_overrides(style: CaptionStyle, **kw) -> CaptionStyle:
    return replace(style, **kw)
