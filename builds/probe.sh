source builds/sdk.sh
# Compile ARM32 diagnostic launcher
mkdir -p dist
"$WEBOS_SDK/bin/arm-webos-linux-gnueabi-gcc" -std=c99 -Wall -Wextra -Werror -O2 probes/webos/launcher.c -o dist/launcher
readelf -h dist/launcher | grep -E 'Class:.*ELF32'
readelf -h dist/launcher | grep -E 'Machine:.*ARM$'
readelf -l dist/launcher | grep -F '/lib/ld-linux.so.3]'
readelf -d dist/launcher
cd dist
sha256sum launcher > SHA256SUMS
