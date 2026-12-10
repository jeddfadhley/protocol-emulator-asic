#!/bin/sh
# Full measurement on the Mac at -j2 (about 30 min): engine harness, then scenarios.
cd "$(dirname "$0")/../.."
python3 scratchpad/ongrid/ongrid.py -j2 --ticks 20000 --seeds 2 --out scratchpad/ongrid/engine.json > scratchpad/ongrid/engine.log 2>&1
python3 scratchpad/ongrid/chip.py -j2 --out scratchpad/ongrid/chip.json > scratchpad/ongrid/chip.log 2>&1
echo done > scratchpad/ongrid/run_all.done
