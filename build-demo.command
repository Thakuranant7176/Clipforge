#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
VENV="$ROOT/spikes/python/.venv"
FFMPEG_PREFIX="$(brew --prefix ffmpeg-full 2>/dev/null || true)"
[[ -x "$VENV/bin/python" ]] || { echo "Run ./setup-macos.command first." >&2; exit 1; }
[[ -n "$FFMPEG_PREFIX" ]] && export PATH="$FFMPEG_PREFIX/bin:$PATH"
OUT="${1:-$HOME/Desktop/ClipForge-Demo-$(date +%Y%m%d-%H%M%S)}"
cd "$ROOT/spikes/python"
PYTHONPATH=. "$VENV/bin/python" demo_package.py "$OUT"
echo "Demo package: $OUT/pkg"
