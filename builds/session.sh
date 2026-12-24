bash probes/projection/build_session_client.sh
mkdir dist
mv "$RUNNER_TEMP/transport/session-client" dist/
cp "$RUNNER_TEMP/transport/LICENSE" dist/MONGOOSE-LICENSE
cd dist
readelf -h session-client
sha256sum session-client MONGOOSE-LICENSE > SHA256SUMS
