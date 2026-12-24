# Acquire pinned Mongoose dependency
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

# Native host TLS integration
d="$RUNNER_TEMP/transport"
cc -std=gnu99 -D_GNU_SOURCE -Werror=implicit-function-declaration -include alloca.h -DMG_TLS=MG_TLS_BUILTIN -DIMAGO_OUTBOUND_HOST_TEST -I"$d" -O2 probes/outbound/launcher.c "$d/mongoose.c" -pthread -o "$d/host"
cc -std=gnu99 -D_GNU_SOURCE -Werror=implicit-function-declaration -include alloca.h -DMG_TLS=MG_TLS_BUILTIN -DIMAGO_OUTBOUND_HOST_TEST -I"$d" -O2 probes/outbound/continuous_launcher.c "$d/mongoose.c" -pthread -o "$d/continuous-host"
python3 -m venv "$RUNNER_TEMP/venv"
"$RUNNER_TEMP/venv/bin/pip" install --no-cache-dir websockets==15.0.1
IMAGO_OUTBOUND_CLIENT="$d/host" IMAGO_CONTINUOUS_CLIENT="$d/continuous-host" "$RUNNER_TEMP/venv/bin/python" -m unittest discover -s probes/outbound -v

source builds/sdk.sh
# Compile ARM32 TLS launcher and original fixture
d="$RUNNER_TEMP/transport"
mkdir -p dist
"$WEBOS_SDK/bin/arm-webos-linux-gnueabi-gcc" -std=gnu99 -D_GNU_SOURCE -Werror=implicit-function-declaration -include alloca.h -DMG_TLS=MG_TLS_BUILTIN -I"$d" -O2 probes/outbound/launcher.c "$d/mongoose.c" -pthread -o dist/launcher
"$WEBOS_SDK/bin/arm-webos-linux-gnueabi-gcc" -std=gnu99 -D_GNU_SOURCE -Werror=implicit-function-declaration -include alloca.h -DMG_TLS=MG_TLS_BUILTIN -I"$d" -O2 probes/outbound/continuous_launcher.c "$d/mongoose.c" -pthread -o dist/continuous-launcher
readelf -h dist/continuous-launcher | grep -E 'Class:.*ELF32'
readelf -l dist/continuous-launcher | grep -F '/lib/ld-linux.so.3]'
readelf -h dist/launcher | grep -E 'Class:.*ELF32'
readelf -h dist/launcher | grep -E 'Machine:.*ARM$'
readelf -l dist/launcher | grep -F '/lib/ld-linux.so.3]'
readelf -d dist/launcher
python3 probes/relay/build_fixture.py dist/Imago-Mailbox-Probe.mkxpz
cp "$d/LICENSE" dist/MONGOOSE-LICENSE
cd dist
sha256sum launcher continuous-launcher Imago-Mailbox-Probe.mkxpz MONGOOSE-LICENSE > SHA256SUMS
