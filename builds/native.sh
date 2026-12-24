recipe=probes/projection/runtime-build.sh
bash "$recipe" stage1
bash "$recipe" host
bash "$recipe" verify
mv .native-runtime dist
