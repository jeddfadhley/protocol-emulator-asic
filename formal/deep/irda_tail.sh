#!/bin/sh
# Reset base includes 16 terminal states, steps 350 through 365. Induction asserts
# tail unconditionally as an additional goal: the previous tail state must
# imply the next tail state and all original frame assertions.
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
python3 prog/gen.py irda_tx build/irda_tx.vh out_base=8 set_base=8 set_count=1 out_right=1
yosys -qp 'read_verilog ../src/pe_fifo.v ../src/pe_engine.v; hierarchy -top pe_engine; proc; flatten; expose pe_engine/prog pe_engine/annul pe_engine/side_mask; read_verilog -formal -DIRDA_TAIL -I build prog/irda_tx_spec.v; prep -top irda_tx_spec -flatten; memory_map; opt -full; async2sync; dffunmap; write_smt2 -wires build/irda_tail_mapped.smt2'
printf 'always\nassert [tail]\n' > build/irda_tail.smtc
yosys-smtbmc -s "${SOLVER:-yices}" -t 366 --presat --noprogress --dump-vcd build/irda_tail.base.vcd build/irda_tail_mapped.smt2
yosys-smtbmc -s "${SOLVER:-yices}" -i -t 16 --smtc build/irda_tail.smtc --presat --noprogress --dump-vcd build/irda_tail.ind.vcd build/irda_tail_mapped.smt2
