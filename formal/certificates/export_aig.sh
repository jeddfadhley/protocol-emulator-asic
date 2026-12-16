#!/bin/sh
# Export a Theorem T harness (formal/oblivious-all) to AIGER, as SymbiYosys
# prepares a model for its AIGER engines (abc pdr, rIC3). The SMT-LIB2 flow of
# formal/oblivious-all/run.sh and this flow start from the same Yosys netlist
# (pe_engine_x.v: the taped-out RTL with internal state lifted to ports).
# Usage: export_aig.sh OUTDIR [HARNESS_DIR]
#   HARNESS_DIR holds ni_taint.v and rule.vh (default ../oblivious-all;
#   controls.sh copies edited ones into a folder of their own)
#   DEFINES  extra Verilog defines (covers_aig.py uses -DCOVERS)
set -e
here=$(cd "$(dirname "$0")" && pwd)
OUT=$1; HD=${2:-$here/../oblivious-all}
SRC=$here/../../src
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd); HD=$(cd "$HD" && pwd)
SIGS="tick delay done trapped jump jump_addr annul pc page time_cnt to_cnt divcnt div_hit
      stalled clkdiv prog pinmap pincfg shiftcfg timeout trap smask
      x y isr osr crc crc_x crcpoly crcpoly_x isr_cnt osr_cnt wake armed edge_lvl edge_sel
      tx_count rx_count pop_armed"
SEL=$(for s in $SIGS; do printf ' pe_engine/%s' "$s"; done)
yosys -q -p "read_verilog $SRC/pe_fifo.v $SRC/pe_engine.v; hierarchy -top pe_engine; proc; flatten; expose$SEL; rename pe_engine pe_engine_x; write_verilog -noattr $OUT/pe_engine_x.v"
# AIGER: assumptions become AIGER constraints, assertions become bad-state
# properties (one per assert), covers are dropped. Registers with no initial
# value stay free in the first state (-zinit adds an input for each).
( cd "$HD" && yosys -p "read_verilog $OUT/pe_engine_x.v; read_verilog -formal ${DEFINES:-} -I. ni_taint.v; prep -top ni_taint; flatten; async2sync; chformal -assume -early; chformal -cover -remove; opt_clean; formalff -clk2ff -ff2anyinit; setundef -undriven -anyseq; memory_map; opt -fast; techmap; opt -fast; dffunmap; abc -g AND; opt_clean; aigmap; opt_clean; stat; write_aiger -zinit -map $OUT/model.aim $OUT/model.aig" ) > "$OUT/export.log" 2>&1
test -s "$OUT/model.aig"
head -1 "$OUT/model.aig"
