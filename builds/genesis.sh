# Acquire pinned Mongoose
d="$RUNNER_TEMP/transport"
mkdir "$d"
base=https://raw.githubusercontent.com/cesanta/mongoose/02bdbb9ed6f0a8f7c42228c6e7cb35d748b60551
for f in mongoose.c mongoose.h LICENSE; do curl -fLsS --retry 2 "$base/$f" -o "$d/$f"; done
cd "$d"
sha256sum -c <<'SUMS'
651d514ee52761c26af774d74e91346bf150c915120d967ec4332a69ea1600f5  mongoose.c
0ee23157099964b7ca1c7bf3e02b1b8250cbd7838a6938fed63726e720f70b0b  mongoose.h
f0d9cfd6f7d92f6ec061a5fb2882f67d2521a151bf09a637c33ca6181834b048  LICENSE
SUMS
cd "$IMAGO_ATTEMPT"

# App-local keep-awake lifecycle
set -eu
d="$RUNNER_TEMP/awake"
mkdir "$d"
cc -std=gnu99 -fPIC -shared -Wall -Wextra -Werror probes/genesis/tv_awake.c -ldl -o "$d/awake.so"
cc -std=gnu99 -DFAKE_SDL -fPIC -shared -Wall -Wextra -Werror probes/genesis/test_tv_awake.c -o "$d/libfake_sdl.so"
cc -std=gnu99 -Wall -Wextra -Werror probes/genesis/test_tv_awake.c -L"$d" -lfake_sdl -o "$d/test"
IMAGO_TV_AWAKE_STATUS="$d/state" LD_LIBRARY_PATH="$d" LD_PRELOAD="$d/awake.so" "$d/test"

# Native host transport acceptance
d="$RUNNER_TEMP/transport"
cc -std=gnu99 -D_GNU_SOURCE -Werror=implicit-function-declaration -include alloca.h -DMG_TLS=MG_TLS_BUILTIN -DIMAGO_OUTBOUND_HOST_TEST -I"$d" -O2 probes/genesis/tv_launcher.c "$d/mongoose.c" -pthread -o "$d/host"
python3 -m venv "$RUNNER_TEMP/venv"
"$RUNNER_TEMP/venv/bin/pip" install --no-cache-dir websockets==15.0.1
IMAGO_TV_CLIENT="$d/host" "$RUNNER_TEMP/venv/bin/python" -m unittest discover -s probes/genesis -p test_tv_transport.py -v

source builds/sdk.sh
# Compile reviewed ARM32 launcher
d="$RUNNER_TEMP/transport"
mkdir dist
"$WEBOS_SDK/bin/arm-webos-linux-gnueabi-gcc" -std=gnu99 -D_GNU_SOURCE -Werror=implicit-function-declaration -include alloca.h -DMG_TLS=MG_TLS_BUILTIN -I"$d" -O2 probes/genesis/tv_launcher.c "$d/mongoose.c" -pthread -o dist/launcher
readelf -h dist/launcher | grep -E 'Class:.*ELF32'
readelf -h dist/launcher | grep -E 'Machine:.*ARM$'
readelf -l dist/launcher | grep -F '/lib/ld-linux.so.3]'
readelf -d dist/launcher
"$WEBOS_SDK/bin/arm-webos-linux-gnueabi-gcc" -std=gnu99 -fPIC -shared -Wall -Wextra -Werror -Wl,-z,defs probes/genesis/tv_awake.c -ldl -o dist/libimago-tv-awake.so
readelf -h dist/libimago-tv-awake.so | grep -E 'Class:.*ELF32'
readelf -h dist/libimago-tv-awake.so | grep -E 'Machine:.*ARM'
cp "$d/LICENSE" dist/MONGOOSE-LICENSE
cd dist
sha256sum launcher MONGOOSE-LICENSE libimago-tv-awake.so > SHA256SUMS
