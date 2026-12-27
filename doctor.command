#!/bin/zsh
set -eu
support_dir="$HOME/Library/Application Support/ClipForge"
export PATH="$support_dir/runtime/bin:$support_dir/runtime/node/bin:$support_dir/runtime/cargo/bin:$PATH"
print 'ClipForge local runtime check'
for binary in "$support_dir/ai-sidecar/.venv/bin/python" "$support_dir/runtime/bin/ffmpeg" "$support_dir/runtime/bin/ffprobe" "$HOME/Applications/ClipForge.app/Contents/MacOS/desktop"; do
 if [[ -x "$binary" ]]; then print "OK $binary"; else print "MISSING $binary"; fi
done
if curl --fail --silent --max-time 3 http://127.0.0.1:8765/health; then print; else print 'App is not running on its default port. Open ClipForge and use System Health.'; fi
