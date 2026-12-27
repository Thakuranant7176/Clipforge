#!/bin/zsh
set -eu
project_dir="${0:A:h}"
python_bin="$HOME/Library/Application Support/ClipForge/ai-sidecar/.venv/bin/python"
[[ -x "$python_bin" ]] || { print -u2 'Run setup-macos.command first.'; exit 1; }
cd "$project_dir"
PYTHONPATH=ai-sidecar "$python_bin" -m unittest discover -s ai-sidecar/tests -v
