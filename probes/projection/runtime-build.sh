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
case "${1:-}" in
    stage1)
        test "$(git -C "$engine" rev-parse HEAD)" = "$ENGINE_REV"
        mkdir -p "$RUNNER_TEMP/wasi-sdk" "$RUNNER_TEMP/binaryen"
        curl -fLsS --retry 2 https://github.com/WebAssembly/wasi-sdk/releases/download/wasi-sdk-30/wasi-sdk-30.0-x86_64-linux.tar.gz -o "$RUNNER_TEMP/wasi-sdk.tar.gz"
        curl -fLsS --retry 2 https://github.com/WebAssembly/binaryen/releases/download/version_126/binaryen-version_126-x86_64-linux.tar.gz -o "$RUNNER_TEMP/binaryen.tar.gz"
        printf '%s  %s\n' "$WASI_SHA" "$RUNNER_TEMP/wasi-sdk.tar.gz" | sha256sum -c
        printf '%s  %s\n' "$BINARYEN_SHA" "$RUNNER_TEMP/binaryen.tar.gz" | sha256sum -c
        tar -xzf "$RUNNER_TEMP/wasi-sdk.tar.gz" -C "$RUNNER_TEMP/wasi-sdk" --strip-components=1
        tar -xzf "$RUNNER_TEMP/binaryen.tar.gz" -C "$RUNNER_TEMP/binaryen" --strip-components=1
        cd "$engine/libretro"
        make -j2 WASI_SDK="$RUNNER_TEMP/wasi-sdk" WASM_OPT="$RUNNER_TEMP/binaryen/bin/wasm-opt"
        ;;
    host)
        test "$(git -C "$engine" rev-parse HEAD)" = "$ENGINE_REV"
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
