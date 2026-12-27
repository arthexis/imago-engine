#!/usr/bin/env bash
# Linux toolchain compatibility probe only. No Windows execution or uploads.
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp probes/atlas/*.blood "$work"
cd "$work"
export HOME="$work" BLOOD_CPU=generic
target=x86_64-pc-windows-msvc
BLOOD_CC=$(command -v clang-18)
export BLOOD_CC
"$BLOOD_CC" --version
if blood build atlas --release --target "$target" --emit staticlib \
    --emit-header atlas.h -o atlas.lib >static.log 2>&1; then
    test -s atlas.lib
    file atlas.lib
else
    cat static.log
    grep -qF -- "--staticlib is supported for arm64 Apple and Linux ELF targets only" static.log
fi
if blood build atlas --release --target "$target" --emit cdylib \
    --emit-header atlas.h -o atlas.dll >dynamic.log 2>&1; then
    file atlas.dll | grep 'PE32+.*x86-64'
    test -s atlas.h
else
    cat dynamic.log
    # On the Linux runner require code generation to reach the MSVC link.
    # Reject unrelated errors including missing compiler or refused Blood code.
    grep -qF 'native link failed for atlas' dynamic.log
    grep -qF "could not open 'kernel32.lib'" dynamic.log
    grep -qF "could not open 'ucrt.lib'" dynamic.log
    if grep 'lld-link: error:' dynamic.log | grep -vE "could not open '(kernel32|synchronization|bcrypt|ws2_32|legacy_stdio_definitions|msvcrt|ucrt|vcruntime)\.lib'"; then
        exit 1
    fi
    echo 'Windows DLL unavailable: target SDK and runtime import libraries missing.'
fi
