#!/usr/bin/env bash
set -euo pipefail
test "$(uname -sm)" = "Linux x86_64"
mkdir "${1:?new compiler directory required}"
cd "$1"
curl -fsSL --retry 3 https://github.com/anomalyco/blood/releases/download/v0.0.22/blood-0.0.22-linux-x86_64.tar.gz -o compiler.tar.gz
echo 'f2189452575967f00d754e8a9c67dc6a915f9d8e8110b65514dcf52547e20b7b  compiler.tar.gz' | sha256sum -c -
tar -xzf compiler.tar.gz
./blood --version
