#!/usr/bin/env bash
# Reviewed runtime build recipe. Its exact bytes are part of the cache identity.
set -euo pipefail
ENGINE_REV=ef4d336850bf749b531386522109a165c002354b
WASI_SHA=0507679dff16814b74516cd969a9b16d2ced1347388024bc7966264648c78bfb
BINARYEN_SHA=e487e0eac1f02a6739816c617270b033e5d3f8ca90439301fd0286460322fd76
root="$(cd "$(dirname "$0")/../.." && pwd)"
recipe="$(sha256sum "$root/probes/projection/runtime-build.sh" | cut -d' ' -f1)"
bundle="$root/.native-runtime"
engine="$root/engine"
identity() {
    printf 'engine=%s\nrecipe=%s\nwasi_sdk=30\nwasi_sha256=%s\nbinaryen=126\nbinaryen_sha256=%s\nhost=ubuntu-24.04-x86_64\n' "$ENGINE_REV" "$recipe" "$WASI_SHA" "$BINARYEN_SHA"
}
host_check() {
    test "$(uname -m)" = x86_64
    test "$( . /etc/os-release; printf '%s:%s' "$ID" "$VERSION_ID")" = ubuntu:24.04
}
host_check
test "$root" = "${IMAGO_ATTEMPT:?use builds/build.py native}"
test "$(cat "$root/engine-revision")" = "$ENGINE_REV"
export TZ=UTC LC_ALL=C.UTF-8 SOURCE_DATE_EPOCH=1704067200 BINARYEN_CORES=1
export CFLAGS="-ffile-prefix-map=$root=/imago/build"
export CXXFLAGS="$CFLAGS"
case "${1:-}" in
    stage1)
        sha256sum -c <<'OVERLAY'
a8af806a676699482a7ce889c03f5eb8d1b63c86a07fc1daa5d744b6f32f48cb  builds/runtime.py
330a05b04339421d156a97bf90b42bb308497b0cfde5c1cef80573704b4cc999  builds/ruby_types.py
3b72db4a380087734100e17877fea587f081777d7d59b33536a62a25f9589049  builds/external_sf.h
fe0864aab574dcad170eac13603bd12390ca57426ab9ab9fa2716173d4ce9345  builds/normalize.py
OVERLAY
        python3 builds/download.py https://github.com/WebAssembly/wasi-sdk/releases/download/wasi-sdk-30/wasi-sdk-30.0-x86_64-linux.tar.gz "$WASI_SHA" "$RUNNER_TEMP/wasi-sdk"
        python3 builds/download.py https://github.com/WebAssembly/binaryen/releases/download/version_126/binaryen-version_126-x86_64-linux.tar.gz "$BINARYEN_SHA" "$RUNNER_TEMP/binaryen"
        cd "$engine/libretro"
        make -j2 WASI_SDK="$RUNNER_TEMP/wasi-sdk" WASM_OPT="$RUNNER_TEMP/binaryen/bin/wasm-opt"
        python3 "$root/builds/normalize.py" "$root"
        # A fresh interpreter has a different hash seed. Check both outputs.
        mkdir "$RUNNER_TEMP/bindings"
        ln -s "$PWD/build/lib/tags" "$RUNNER_TEMP/bindings/tags"
        (cd "$RUNNER_TEMP/bindings" && ruby "$engine/libretro/sandbox-bindgen.rb")
        for f in mkxp-sandbox-bindgen.{cpp,h}; do
            cmp "build/libretro-stage1/sandbox-bindgen/$f" "$RUNNER_TEMP/bindings/$f"
            sha256sum "build/libretro-stage1/sandbox-bindgen/$f"
        done
        ;;
    host)
        meson setup "$engine/build" "$engine" --buildtype release -Db_lto=false -Dstatic_libstdcpp=true -Dneon=false -Dlibretro=true -Dlibretro_save_states=true
        ninja -C "$engine/build" -j2
        mkdir -p "$bundle"
        install -m 0755 "$engine/build/mkxp-z_libretro.so" "$bundle/mkxp-z_libretro.so"
        identity > "$bundle/BUILD-IDENTITY"
        (cd "$bundle"; sha256sum mkxp-z_libretro.so BUILD-IDENTITY > SHA256SUMS)
        ;;
    verify)
        test -d "$bundle" && test ! -L "$bundle"
        for f in mkxp-z_libretro.so BUILD-IDENTITY SHA256SUMS; do
            test -f "$bundle/$f" && test ! -L "$bundle/$f"
        done
        # Strict checksum list: no injected paths, no arbitrary file reads.
        (cd "$bundle"; sha256sum mkxp-z_libretro.so BUILD-IDENTITY | diff -u SHA256SUMS -)
        identity | diff -u "$bundle/BUILD-IDENTITY" -
        file "$bundle/mkxp-z_libretro.so" | grep -E 'ELF 64-bit.*x86-64'
        dependencies="$(ldd "$bundle/mkxp-z_libretro.so")"
        printf '%s\n' "$dependencies"
        if grep -q 'not found' <<< "$dependencies"; then exit 1; fi
        ;;
    *) echo "usage: runtime-build.sh stage1|host|verify" >&2; exit 2 ;;
esac
