#!/bin/sh
# Timing non-interference proofs (see formal/ni_timing.v), unbounded by
# k-induction with yosys-smtbmc. Usage: formal/ni_run.sh [solver]
set -e
cd "$(dirname "$0")"
SOLVER=${1:-yices}
DEPTH=${DEPTH:-6}
SRC=../src
mkdir -p build

# Lift the engine's internal decision and timing signals to ports, without
# touching the RTL: the proof runs on the same source that was taped out.
SIGS="tick delay done trapped jump jump_addr annul pc page time_cnt to_cnt divcnt div_hit
      stalled clkdiv prog pinmap pincfg shiftcfg timeout trap smask iv iq trap_fill trap_iq bottom_fill bottom_iq page_prefix"
SEL=$(for s in $SIGS; do printf ' pe_engine/%s' "$s"; done)
yosys -q -p "read_verilog $SRC/pe_fifo.v $SRC/pe_engine.v; hierarchy -top pe_engine; proc; flatten; expose$SEL; rename pe_engine pe_engine_x; write_verilog -noattr build/pe_engine_x.v"

prove() {
  name=$1; defs=$2
  yosys -q -p "read_verilog build/pe_engine_x.v; read_verilog -formal $defs ni_timing.v; prep -top ni_timing; async2sync; dffunmap; write_smt2 -wires build/$name.smt2"
  echo "== $name: BMC depth $DEPTH"
  yosys-smtbmc -s "$SOLVER" -t "$DEPTH" --presat build/$name.smt2 > build/$name.bmc.log || { tail -20 build/$name.bmc.log; exit 1; }
  tail -1 build/$name.bmc.log
  echo "== $name: k-induction depth $DEPTH"
  yosys-smtbmc -s "$SOLVER" -i -t "$DEPTH" --presat build/$name.smt2 > build/$name.ind.log || { tail -20 build/$name.ind.log; exit 1; }
  tail -1 build/$name.ind.log
}

prove ni_decisions ""
prove ni_straight  "-DNI_STRAIGHT"
prove ni_refill    "-DNI_REFILL"
echo "== ni_refill: reach opposite branch, cancellation and timeout outcomes"
yosys-smtbmc -s "$SOLVER" -c -t 12 --presat build/ni_refill.smt2 > build/ni_refill.cover.log || { tail -20 build/ni_refill.cover.log; exit 1; }
tail -1 build/ni_refill.cover.log
echo "Timing non-interference: all three theorems proved."
