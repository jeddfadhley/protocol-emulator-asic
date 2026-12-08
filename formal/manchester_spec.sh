#!/bin/sh
# ISA 2.6 equivalence from reset with Manchester selected whenever enabled.
# The always-low check uses the selected pin after INV on every clock.
set -eu
cd "$(dirname "$0")"
mkdir -p build
solver=${1:-yices}
# Expose the flops used in the refinement relation (as in ni_run.sh).
signals="cfg bitinc phase sample_at prev_in seen man_hunt man_start man_due man_pending man_valid man_lvl unlocked quiet hold run_val stuff_pend run_len"
ports=""
for sig in $signals; do ports="$ports pe_line/$sig"; done
yosys -qp "read_verilog ../src/pe_line.v; hierarchy -top pe_line; proc; expose $ports; write_verilog -noattr build/man_dut.v"

yosys -qp "read_verilog build/man_dut.v; read_verilog -formal -DREFINEMENT manchester_spec.v f_manchester.v; prep -top f_manchester -flatten; async2sync; dffunmap; write_smt2 -wires build/man.smt2"

check() {
  job=$1; shift
  yosys-smtbmc -s "$solver" "$@" --presat --dump-vcd "build/man.$job%.vcd" build/man.smt2 > "build/man.$job.log" || { tail -15 "build/man.$job.log"; exit 1; }
  tail -2 "build/man.$job.log"
}

echo "Manchester, arbitrary BITINC, RX and host writes: BMC depth ${DEPTH:-128}"
check bounded -t "${DEPTH:-128}"
echo "Manchester, arbitrary BITINC, RX and host writes: induction"
check base -t 3
check induction -i -t 3
echo "Manchester reachability: overlapping results, live SAMPLE and three bit periods"
check cover -c -t 104
grep 'Reached cover statement' build/man.cover.log
