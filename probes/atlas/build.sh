#!/usr/bin/env bash
# Use a prepared directory for completely offline rebuilds.
set -euo pipefail
export LC_ALL=C.UTF-8 TZ=UTC SOURCE_DATE_EPOCH=1767225600 BLOOD_CPU=generic
test "$(uname -sm)" = "Linux x86_64"
src=$(cd "$(dirname "$0")" && pwd)
out=${1:?output directory required}
mkdir -p "$out"
cd "$out"
export HOME="$PWD"
cp "$src/"*.blood .
blood build atlas --release --emit staticlib --emit-header atlas.h -o atlas.a
g++ -std=c++17 -O2 -Wall -Wextra -Werror -I. "$src/canvas.cpp" atlas.a \
    -lSDL2 -lcairo -ldl -pthread -o atlas
readelf -h atlas | grep -F 'Advanced Micro Devices X86-64'
