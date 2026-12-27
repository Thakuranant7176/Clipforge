#!/bin/zsh
# Installs this checkout locally; never downloads model weights.
set -eu
project_dir="${0:A:h}"
support_dir="$HOME/Library/Application Support/ClipForge"
export PATH="$support_dir/runtime/node/bin:$support_dir/runtime/bin:$support_dir/runtime/cargo/bin:/opt/homebrew/bin:$HOME/.cargo/bin:$PATH"
[[ $(uname -s) == Darwin && $(uname -m) == arm64 ]] || { print -u2 'Apple Silicon macOS is required.'; exit 1; }
xcode-select -p >/dev/null || { print -u2 'Install Apple Command Line Tools first: xcode-select --install'; exit 1; }
if [[ -d "$support_dir/runtime/cargo" ]]; then
 export CARGO_HOME="$support_dir/runtime/cargo"
 export RUSTUP_HOME="$support_dir/runtime/rustup"
fi
if ! command -v pnpm >/dev/null || ! command -v cargo >/dev/null || ! command -v ffmpeg >/dev/null; then
 command -v brew >/dev/null || { print -u2 'Install Homebrew from https://brew.sh, then rerun setup.'; exit 1; }
 brew install node pnpm rust python@3.12 ffmpeg
fi
mkdir -p "$support_dir/ai-sidecar" "$support_dir/runtime/bin" "$HOME/Applications"
if [[ ! -x "$support_dir/ai-sidecar/.venv/bin/python" ]]; then
 python_bin="$(command -v python3.12 || command -v python3)"
 "$python_bin" -m venv "$support_dir/ai-sidecar/.venv"
fi
"$support_dir/ai-sidecar/.venv/bin/python" -m pip install -r "$project_dir/ai-sidecar/requirements-macos.txt"
for binary in ffmpeg ffprobe; do
 if [[ ! -x "$support_dir/runtime/bin/$binary" ]]; then ln -s "$(command -v "$binary")" "$support_dir/runtime/bin/$binary"; fi
done
if pgrep -f '^.*/ClipForge.app/Contents/MacOS/desktop$' >/dev/null; then
 print -u2 'Quit ClipForge before installing the updated application, then rerun setup.'; exit 1
fi
cp "$project_dir"/ai-sidecar/*.py "$project_dir"/ai-sidecar/model_manifest.json "$support_dir/ai-sidecar/"
mkdir -p "$support_dir/ai-sidecar/models"
cp "$project_dir"/ai-sidecar/models/* "$support_dir/ai-sidecar/models/"
mkdir -p "$support_dir/ai-sidecar/fonts"
cp "$project_dir"/desktop/src/assets/fonts/* "$support_dir/ai-sidecar/fonts/"
pnpm --dir "$project_dir/desktop" install --frozen-lockfile
pnpm --dir "$project_dir/desktop" tauri build --bundles app
ditto "$project_dir/desktop/src-tauri/target/release/bundle/macos/ClipForge.app" "$HOME/Applications/ClipForge.app"
codesign --force --deep --sign - "$HOME/Applications/ClipForge.app"
codesign --verify --deep --strict "$HOME/Applications/ClipForge.app"
print 'Installed. Existing cached models are reused; no model weights were downloaded.'
"$project_dir/start.command"
