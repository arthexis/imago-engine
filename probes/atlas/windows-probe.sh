#!/usr/bin/env bash
# Probe the pinned compiler on Linux. This does not run Windows code.
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp probes/atlas/*.blood "$work"
cd "$work"
export HOME="$work" BLOOD_CPU=generic
target=x86_64-pc-windows-msvc
export BLOOD_CC=$(command -v clang-18)
"$BLOOD_CC" --version
for kind in staticlib cdylib; do
    if blood build atlas --release --target "$target" --emit "$kind" \
        --emit-header "$kind.h" -o "$kind.dll" >"$kind.log" 2>&1; then
        file "$kind.dll"
    else
        head -c 2000 "$kind.log"
        echo
    fi
done
