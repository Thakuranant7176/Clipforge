"""Streamer folders, session paths, unique clip filenames (spec section 13)."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Iterable, Mapping

SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SESSION_SUBDIRS = ("Candidates", "Exports", "DaVinci", "Metadata")
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WIN_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
                 *(f"lpt{i}" for i in range(1, 10))}


class NamingError(ValueError):
    pass


def slugify(text: str, max_len: int = 40) -> str:
    """ASCII lowercase hyphen slug. 'Kai Cenat' -> 'kai-cenat'."""
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")[:max_len].strip("-")
    return slug or "unknown"


def streamer_folder_name(display_name: str) -> str:
    """Filesystem-safe folder name that stays recognisable ('Kai Cenat' -> 'KaiCenat')."""
    cleaned = _BAD_CHARS.sub("", display_name).strip()
    parts = [p for p in re.split(r"\s+", cleaned) if p]
    if not parts:
        raise NamingError("streamer name is empty after sanitising")
    name = parts[0] if len(parts) == 1 else "".join(p[:1].upper() + p[1:] for p in parts)
    name = name[:64].rstrip(". ")
    if not name or name in {".", ".."}:
        raise NamingError("streamer name is not a valid folder name")
    if name.lower() in _WIN_RESERVED:
        name = "_" + name
    return name


def resolve_streamer_folder(display_name: str, platform: str, streamer_id: str,
                            registry: Mapping[str, str]) -> str:
    """Pick a folder name that never mixes two different streamers.

    `registry` maps existing folder name -> streamer_id. Comparison is
    case-insensitive because macOS (APFS default) and Windows are.
    """
    taken = {k.lower(): v for k, v in registry.items()}
    base = streamer_folder_name(display_name)
    for candidate in (base, f"{base}__{slugify(platform)}",
                      f"{base}__{slugify(platform)}-{slugify(streamer_id, 8)}"):
        owner = taken.get(candidate.lower())
        if owner is None or owner == streamer_id:
            return candidate
    raise NamingError("could not find a collision-free folder name")


def clip_filename(streamer: str, game: str, category: str, date_iso: str,
                  seq: int, ext: str = "mp4") -> str:
    if not DATE_RE.match(date_iso):
        raise NamingError("date must be YYYY-MM-DD")
    if seq < 1:
        raise NamingError("sequence starts at 1")
    ext = ext.lstrip(".").lower()
    if not re.fullmatch(r"[a-z0-9]{1,5}", ext):
        raise NamingError("bad extension")
    return (f"{slugify(streamer)}_{slugify(game)}_{slugify(category)}_"
            f"{date_iso}_{seq:03d}.{ext}")


def next_sequence(existing: Iterable[str], streamer: str, game: str,
                  category: str, date_iso: str) -> int:
    prefix = f"{slugify(streamer)}_{slugify(game)}_{slugify(category)}_{date_iso}_"
    best = 0
    for name in existing:
        m = re.fullmatch(re.escape(prefix) + r"(\d+)\.[a-z0-9]{1,5}", name)
        if m:
            best = max(best, int(m.group(1)))
    return best + 1


def session_dirs(root: Path, folder: str, session_id: str) -> dict:
    """Return the session sub-directory map; refuses anything escaping `root`."""
    if not SESSION_ID_RE.match(session_id):
        raise NamingError("session id must match [A-Za-z0-9_-]{1,64}")
    root_r = Path(root).resolve()
    base = (root_r / folder / "Sessions" / session_id).resolve()
    if not base.is_relative_to(root_r) or base == root_r:
        raise NamingError("path escapes the output root")
    return {name: base / name for name in SESSION_SUBDIRS}


def create_session_dirs(root: Path, folder: str, session_id: str) -> dict:
    dirs = session_dirs(root, folder, session_id)
    for p in dirs.values():
        p.mkdir(parents=True, exist_ok=True)
    return dirs
