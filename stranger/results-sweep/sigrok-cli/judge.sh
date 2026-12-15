set -x
git config --global --add safe.directory "*"
cd /w/sw
echo "=== A: Ubuntu sigrok-cli, Ubuntu decoders (report only)"
python3 -m pemu.sigrok_cli compare --no-fail /out/manifest.json
echo "=== B: Ubuntu sigrok-cli, decoders at the pinned commit"
git -C /build/libsigrokdecode rev-parse HEAD
SIGROKDECODE_DIR=/build/libsigrokdecode/decoders python3 -m pemu.sigrok_cli compare /out/manifest.json; echo "B exit $?"
echo "=== C: sigrok-cli 0.7.2 + libsigrokdecode built at the pinned commit"
LD_LIBRARY_PATH=/root/srd/lib SIGROKDECODE_DIR=/build/libsigrokdecode/decoders python3 -m pemu.sigrok_cli compare --cli /root/srd/bin/sigrok-cli /out/manifest.json; echo "C exit $?"
