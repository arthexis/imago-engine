#!/usr/bin/env bash
# Run inside a fresh Xvfb display. Exercise the interactive SDL event path.
set -euo pipefail
export SDL_VIDEODRIVER=x11
"$1" "$2" 2>"$3" &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
id=$(xdotool search --sync --onlyvisible --pid "$pid" --name 'Imago / Atlas' | head -1)
xdotool windowfocus "$id"
xdotool mousemove --window "$id" 280 548 click 1
xdotool key --delay 100 bracketright bracketright g plus a Tab Escape
wait "$pid"
trap - EXIT
grep -Fx 'revision=12' "$3"
