#!/bin/bash
# Round 7d (stranger/ROUND7D-BOARD.md; Round 7c with the inputs check; Round 7 rules): one command per wiring group.
#
#   ROUND6_TOOLS=<folder> sw/board/round7_start.sh --group 1     (then 2, then 3)
#
# <folder> is Round 6's: pemu_basys3.bit and sigrok-prefix/ (sigrok-cli
# 0.8.0-git-f44dd91 + libsigrok 0bc24877). Steps: bitstream hash; python
# packages (pyftdi 0.57.2, pyusb 1.3.1); the pinned libirmp first on the
# library path, proved by `round7.py preflight` (no board); load the
# bitstream; the link over pyftdi (latency timer 1 ms) and its gate; the
# XIAO; then `round7.py run`, which measures the link again, asks for the
# group's wiring, checks it and runs the group's attempts.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${ROUND6_TOOLS:?set ROUND6_TOOLS to the folder with pemu_basys3.bit and sigrok-prefix/}"
BIT="$ROUND6_TOOLS/pemu_basys3.bit"
WANT=350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f
GOT=$(shasum -a 256 "$BIT" | cut -d' ' -f1)
[ "$GOT" = "$WANT" ] || { echo "bitstream SHA-256 $GOT, expected $WANT"; exit 1; }
python3 - <<'EOF'
import sys
try:
    import numpy, pyftdi, usb
except ImportError as e:
    sys.exit(f"{e}: run  python3 -m pip install pyftdi==0.57.2 pyusb==1.3.1")
if (pyftdi.__version__, usb.__version__) != ("0.57.2", "1.3.1"):
    sys.exit(f"pyftdi {pyftdi.__version__}, pyusb {usb.__version__}: the pre-registration pins 0.57.2 and 1.3.1")
EOF
# Harness fix 1. ir_irmp-r4's decoder dlopens "libirmp.dylib" by bare name.
# dyld searches DYLD_LIBRARY_PATH in order, so the pinned build goes first;
# sigrok-prefix/lib holds another libirmp (Round 6, try 1 of ir_irmp-r4).
IRMP_WANT=1217cb7a2893a29bf103d96933c5c69d2fa71386ee2bc0d3000ae48d261d30bd
mkdir -p build/round7-lib
[ -f build/round7-lib/libirmp.dylib ] || cp build/libirmp/libirmp.dylib build/round7-lib/libirmp.dylib
[ "$(shasum -a 256 build/round7-lib/libirmp.dylib | cut -d' ' -f1)" = "$IRMP_WANT" ] \
  || { echo "build/round7-lib/libirmp.dylib SHA-256 differs from the pinned build"; exit 1; }
export DYLD_LIBRARY_PATH="$PWD/build/round7-lib:$ROUND6_TOOLS/sigrok-prefix/lib"
python3 sw/board/round7.py preflight
export ROUND6_SIGROK_CLI="$ROUND6_TOOLS/sigrok-prefix/bin/sigrok-cli"
"$ROUND6_SIGROK_CLI" --version | head -1
openFPGALoader -b basys3 "$BIT"
python3 sw/board/round7.py check-link
XIAO=$(ls /dev/cu.usbmodem* | head -1)
"$ROUND6_SIGROK_CLI" -d "raspberrypi-pico:conn=$XIAO" --scan | tee /dev/stderr | grep -q "D2" \
  || { echo "the XIAO does not answer as sigrok-pico on $XIAO"; exit 1; }
python3 sw/board/round7.py run --link ftdi://0x0403:0x6010/2 --latency-timer 1 --xiao "$XIAO" "$@"
