#!/bin/sh
# Formal checks with Yosys + yosys-smtbmc (no SymbiYosys needed).
# For each module: bounded model check from reset, then k-induction for an
# unbounded proof. Usage: formal/run.sh [solver]   (default: yices)
set -e
cd "$(dirname "$0")"
SOLVER=${1:-yices}
DEPTH=${DEPTH:-20}
SRC=../src
mkdir -p build

check() {
  top=$1; defs=$2; shift 2
  yosys -q -p "read_verilog -formal -DFORMAL $defs $*; prep -top $top; async2sync; dffunmap; write_smt2 -wires build/$top.smt2"
  echo "== $top: BMC depth $DEPTH"
  yosys-smtbmc -s "$SOLVER" -t "$DEPTH" --presat build/$top.smt2 > build/$top.bmc.log || { tail -20 build/$top.bmc.log; exit 1; }
  tail -1 build/$top.bmc.log
  echo "== $top: k-induction depth $DEPTH"
  yosys-smtbmc -s "$SOLVER" -i -t "$DEPTH" --presat build/$top.smt2 > build/$top.ind.log || { tail -20 build/$top.ind.log; exit 1; }
  tail -1 build/$top.ind.log
}

# The hardening flow rejects designs that fail Yosys's structural checks
# (e.g. a variable driven from two always blocks): check both build variants.
for v in "" -DPEMU_LUTRAM; do
  yosys -q -p "read_verilog $v $SRC/project.v $SRC/pe_spi.v $SRC/pe_core.v $SRC/pe_engine.v $SRC/pe_fifo.v $SRC/pe_dma.v $SRC/pe_mac.v $SRC/pe_line.v $SRC/pe_sram.v $SRC/RM_IHPSG13_1P_512x16_c2_bm_bist.v $SRC/RM_IHPSG13_1P_1024x16_c2_bm_bist.v $SRC/RM_IHPSG13_1P_64x16_c2.v; hierarchy -top tt_um_jeddfadhley_protocol_emu; proc; check -assert"
  echo "== yosys check $v: passed"
done

check pe_fifo   -DFORMAL_FIFO_TOP $SRC/pe_fifo.v
check pe_engine ""                $SRC/pe_fifo.v $SRC/pe_engine.v
check pe_dma    ""                $SRC/pe_dma.v
check pe_mac    ""                $SRC/pe_mac.v
check pe_line   ""                $SRC/pe_line.v   # v5 S5
# v5-speed: the registered host bus decode (src/project.v) equals the decode
# of bus_we/bus_addr in every clock, so the checks below, the co-simulation
# and the pad-level proofs (which all use the plain decode) hold for the chip
check f_hostdec ""                $SRC/pe_core.v $SRC/pe_spi.v hostdec.v
# v5: the core with abstract SRAMs (pe_sram): instructions come from the
# fetched address, never from a clock whose port a host write took; one
# packet RAM access per clock. Shallower: the whole core is large.
DEPTH=${CORE_DEPTH:-8} check pe_core "" $SRC/pe_core.v $SRC/pe_engine.v $SRC/pe_fifo.v $SRC/pe_dma.v $SRC/pe_mac.v $SRC/pe_line.v $SRC/pe_sram.v
echo "All formal checks passed."
