#!/bin/sh
# Export pad theorem P (formal/ni_pad.sh mode P: two whole chips in the
# half-clock model tt_xh, ni_pad.v with NI_HALF) to AIGER, with the passes of
# export_aig.sh. Run `NI_PAD_ONLY=none formal/ni_pad.sh` first: it writes
# formal/build/tt_xh.v from src/ (unchanged RTL).
# Usage: export_pad_aig.sh OUTDIR [HARNESS_DIR]
#   HARNESS_DIR holds ni_pad.v, ni_pad_lib.v, ni_pad_chip.vh (default formal/;
#   run_P.sh copies edited ones into a folder of their own)
#   DEFINES  extra Verilog defines (run_P.sh uses -DNI_COVERS for the covers)
set -e
here=$(cd "$(dirname "$0")" && pwd)
OUT=$1; HD=${2:-$here/..}
XH=$here/../build/tt_xh.v
[ -s "$XH" ] || { echo "missing $XH: run NI_PAD_ONLY=none formal/ni_pad.sh"; exit 2; }
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd); HD=$(cd "$HD" && pwd)
( cd "$HD" && yosys -p "read_verilog -formal $XH; read_verilog -formal -I. -DNI_HALF -DNI_XH ${DEFINES:-} ni_pad_lib.v ni_pad.v; prep -top ni_pad; flatten; async2sync; chformal -assume -early; chformal -cover -remove; opt_clean; formalff -clk2ff -ff2anyinit; setundef -undriven -anyseq; memory_map; opt -fast; techmap; opt -fast; dffunmap; abc -g AND; opt_clean; aigmap; opt_clean; stat; write_aiger -zinit -map $OUT/model.aim $OUT/model.aig" ) > "$OUT/export.log" 2>&1
test -s "$OUT/model.aig"
head -1 "$OUT/model.aig"
