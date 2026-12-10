#!/bin/sh
# Second scenario batch, after run_all.sh and the RTL run (Mac -j2 cap).
cd "$(dirname "$0")/../.."
while [ ! -f scratchpad/ongrid/run_rtl.done ]; do sleep 20; done
python3 scratchpad/ongrid/chip.py -j2 --out scratchpad/ongrid/chip2.json main ext more:dali more:dshot more:jtag more:hdlc more:mdio more:limits more:irda more:pdm more:i2s more:replay > scratchpad/ongrid/chip2.log 2>&1
echo done > scratchpad/ongrid/run_chip2.done
