# Sourced only inside a private attempt.
f=arm-webos-linux-gnueabi_sdk-buildroot_linux-aarch64.tar.bz2
python3 builds/download.py "https://github.com/webosbrew/native-toolchain/releases/download/webos-d7ed7ee.6/$f" 45a2d12ff557457d92cde4fddaa77a6f1090fca03adc43bb74397e5e0c379501 "$RUNNER_TEMP"
WEBOS_SDK="$RUNNER_TEMP/arm-webos-linux-gnueabi_sdk-buildroot"
(cd "$WEBOS_SDK" && ./relocate-sdk.sh)
