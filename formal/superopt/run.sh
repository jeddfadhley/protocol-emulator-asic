#!/bin/sh
# Proof on the REAL engine RTL (src/pe_engine.v, src/pe_fifo.v) of the
# solver-found uart_tx_min program (sw/programs/uart_tx_min.pasm, found by
# tools/superopt/superopt.py), against the SAME UART spec as the shipped
# uart_tx proof. uart_tx_min_spec.v includes the shared harness with its
# five-word ROM and module name. Same bound, same solver.
# Usage: formal/superopt/run.sh [solver]
set -e
cd "$(dirname "$0")/.."
SOLVER=${1:-yices}
mkdir -p build
# Equivalent netlist encoding for long unrolls. In particular, firmware ROM
# data becomes combinational logic and is fixed even at an induction start.
flat= map=
if [ "${FORMAL_MAP:-0}" = 1 ]; then
    flat=-flatten
    map="memory_map; opt -full;"
fi
# configuration: the shipped one, minus X = 7 (not needed), plus PULL_THRESH = 8
python3 prog/gen.py uart_tx_min build/uart_tx_min.vh out_base=8 set_base=8 set_count=1 \
    out_right=1 pull_thresh=8
yosys -q -p "read_verilog -formal -I build ../src/pe_fifo.v ../src/pe_engine.v superopt/uart_tx_min_spec.v; prep -top uart_tx_min_spec $flat; $map async2sync; dffunmap; write_smt2 -wires build/uart_tx_min_spec.smt2"
echo "== uart_tx_min: every byte, every push time: BMC 110 clocks"
yosys-smtbmc -s "$SOLVER" -t 110 --presat build/uart_tx_min_spec.smt2 > build/uart_tx_min_spec.log || { tail -20 build/uart_tx_min_spec.log; exit 1; }
tail -1 build/uart_tx_min_spec.log
echo "== uart_tx_min: a whole frame is reachable (the proof is not vacuous)"
yosys-smtbmc -s "$SOLVER" -c -t 110 --presat build/uart_tx_min_spec.smt2 > build/uart_tx_min_cover.log || { tail -20 build/uart_tx_min_cover.log; exit 1; }
tail -1 build/uart_tx_min_cover.log
