#!/bin/zsh
set -eu
app="$HOME/Applications/ClipForge.app"
if [[ ! -d "$app" ]]; then
  print -u2 'ClipForge is not installed. Run setup-macos.command once.'
  exit 1
fi
/usr/bin/open "$app"
