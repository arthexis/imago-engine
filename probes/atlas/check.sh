#!/usr/bin/env bash
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export SDL_VIDEODRIVER=dummy
for pass in a b; do
    bash probes/atlas/build.sh "$work/$pass"
    python3 -m probes.atlas.fixture > "$work/$pass/trace.json"
    "$work/$pass/atlas" "$work/$pass/trace.json" --capture ']]g' > "$work/$pass/check.png"
done
for file in atlas atlas.h trace.json check.png; do
    cmp "$work/a/$file" "$work/b/$file"
    sha256sum "$work/a/$file"
done
python3 probes/atlas/verify.py "$work/a/atlas" "$work/a/trace.json"
if [[ "${ATLAS_WINDOW:-0}" == 1 ]]; then
    timeout 25s xvfb-run -a -s '-screen 0 1280x960x24' bash probes/atlas/window.sh \
        "$work/a/atlas" "$work/a/trace.json" "$work/window.log"
fi
