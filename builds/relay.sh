source builds/sdk.sh
# Compile scoped relay for ARM32 and build fixture
mkdir -p dist
"$WEBOS_SDK/bin/arm-webos-linux-gnueabi-gcc" -std=c99 -Wall -Wextra -Werror -O2 probes/relay/relay.c -o dist/launcher
readelf -h dist/launcher | grep -E 'Class:.*ELF32'
readelf -h dist/launcher | grep -E 'Machine:.*ARM$'
readelf -l dist/launcher | grep -F '/lib/ld-linux.so.3]'
python3 probes/relay/build_fixture.py dist/Imago-Mailbox-Probe.mkxpz
ruby -rzlib -rzip -e 'puts :ok' 2>/dev/null || true
python3 -c 'import zipfile; open("./imago-script.bin","wb").write(zipfile.ZipFile("dist/Imago-Mailbox-Probe.mkxpz").read("Data/Scripts.rvdata2"))'
ruby -rzlib -e 'File.binwrite("./imago-script.rb", Zlib::Inflate.inflate(Marshal.load(File.binread("./imago-script.bin"))[0][2]))'
ruby -c ./imago-script.rb
cd dist
sha256sum launcher Imago-Mailbox-Probe.mkxpz > SHA256SUMS
