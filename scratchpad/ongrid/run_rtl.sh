#!/bin/sh
# RTL cross-check (5 scenarios, Icarus), after run_all.sh has finished (Mac -j2 cap).
cd "$(dirname "$0")/../.."
while [ ! -f scratchpad/ongrid/run_all.done ]; do sleep 30; done
cd test && make COCOTB_TEST_MODULES=ongrid_rtl PYTHONPATH="$PWD/../scratchpad/ongrid:$PWD/../sw" > ../scratchpad/ongrid/rtl.log 2>&1
echo done > ../scratchpad/ongrid/run_rtl.done
