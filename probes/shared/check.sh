#!/usr/bin/env bash
# Run in a dedicated Python environment with Evennia and Ruby on PATH.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
evennia --init genesis_mud
cd genesis_mud
ln -s "$repo/probes" probes
ln -s "$repo/imago_engine" imago_engine
evennia test probes.shared.pilot_test 2>&1 | tee ../result
grep -q '^Ran 2 tests' ../result
grep -q '^OK$' ../result
