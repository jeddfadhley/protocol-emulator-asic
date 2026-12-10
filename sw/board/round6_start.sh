#!/bin/bash
# Round 6 (stranger/ROUND6-BOARD.md): one command for the board run.
#
#   ROUND6_TOOLS=<folder> sw/board/round6_start.sh
#
# <folder> holds pemu_basys3.bit (basys3 run 48342849115, lock 05ab6850) and
# sigrok-prefix/ (sigrok-cli 0.8.0-git-f44dd91 + libsigrok 0bc24877, the
# raspberrypi-pico driver; build of sigrok-pico.yaml run 48420945838 or the
# same commits built on the Mac). It checks the bitstream's SHA-256, loads it
# into the Basys 3 (SRAM), checks the bridge and the XIAO, then runs
# `round6.py run`, which asks for each wiring group in turn.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${ROUND6_TOOLS:?set ROUND6_TOOLS to the folder with pemu_basys3.bit and sigrok-prefix/}"
BIT="$ROUND6_TOOLS/pemu_basys3.bit"
WANT=350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f
GOT=$(shasum -a 256 "$BIT" | cut -d' ' -f1)
[ "$GOT" = "$WANT" ] || { echo "bitstream SHA-256 $GOT, expected $WANT"; exit 1; }
export DYLD_LIBRARY_PATH="$ROUND6_TOOLS/sigrok-prefix/lib"
# ir_irmp-r4's decoder dlopens "libirmp.dylib" by bare name; macOS can strip
# DYLD_LIBRARY_PATH, so the pinned library is placed in the working directory
# (the repo root), as in the dry run (ROUND6-BOARD.md, deviations).
IRMP_WANT=1217cb7a2893a29bf103d96933c5c69d2fa71386ee2bc0d3000ae48d261d30bd
[ -f libirmp.dylib ] || cp build/libirmp/libirmp.dylib libirmp.dylib
[ "$(shasum -a 256 libirmp.dylib | cut -d' ' -f1)" = "$IRMP_WANT" ] \
  || { echo "libirmp.dylib SHA-256 differs from the pinned build"; exit 1; }
export ROUND6_SIGROK_CLI="$ROUND6_TOOLS/sigrok-prefix/bin/sigrok-cli"
"$ROUND6_SIGROK_CLI" --version | head -1
openFPGALoader -b basys3 "$BIT"
(cd sw && python3 -m pemu.fpga check)
XIAO=$(ls /dev/cu.usbmodem* | head -1)
"$ROUND6_SIGROK_CLI" -d "raspberrypi-pico:conn=$XIAO" --scan | tee /dev/stderr | grep -q "D2" \
  || { echo "the XIAO does not answer as sigrok-pico on $XIAO"; exit 1; }
python3 sw/board/round6.py run --xiao "$XIAO" "$@"
