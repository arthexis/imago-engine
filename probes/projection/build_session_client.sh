#!/usr/bin/env bash
set -euo pipefail
if [[ -z "${IMAGO_ATTEMPT:-}" ]]; then
    exec python3 builds/build.py session --output "${1:?new output directory}"
fi
d="$RUNNER_TEMP/transport"
mkdir -p "$d"
base=https://raw.githubusercontent.com/cesanta/mongoose/02bdbb9ed6f0a8f7c42228c6e7cb35d748b60551
for f in mongoose.c mongoose.h LICENSE; do curl -fLsS --retry 2 "$base/$f" -o "$d/$f"; done
(cd "$d"; printf '%s\n' '651d514ee52761c26af774d74e91346bf150c915120d967ec4332a69ea1600f5  mongoose.c' '0ee23157099964b7ca1c7bf3e02b1b8250cbd7838a6938fed63726e720f70b0b  mongoose.h' 'f0d9cfd6f7d92f6ec061a5fb2882f67d2521a151bf09a637c33ca6181834b048  LICENSE' | sha256sum -c)
cc -std=gnu99 -D_GNU_SOURCE -Werror=implicit-function-declaration -include alloca.h -DMG_TLS=MG_TLS_BUILTIN -DIMAGO_OUTBOUND_HOST_TEST -I"$d" -O2 probes/projection/session_launcher.c "$d/mongoose.c" -pthread -o "$d/session-client"
