#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
python3 prog/gen.py sent_rx build/sent_rx.vh in_base=9 autopush=1 push_thresh=16
{
    echo 'read_verilog ../src/pe_fifo.v ../src/pe_engine.v'
    echo 'read_verilog -formal -I build prog/sent_rx_spec.v; hierarchy -check -top sent_rx_spec; proc; flatten; memory_map; opt_clean; cd sent_rx_spec'
    for sig in pc delay y time_cnt clkdiv divcnt div_hit prog pinmap shiftcfg annul trap wake; do
        echo "rename u_eng.$sig probe_$sig"
    done
    echo 'rename u_eng.u_rxf.wptr probe_wptr; rename u_eng.u_rxf.rptr probe_rptr'
    echo 'expose w:probe_* w:cyc w:edge_now w:words w:qn w:now w:last w:rx_level w:fetch_q'
    echo 'cd ..; rename sent_rx_spec sent_observed'
    echo 'read_verilog -formal deep/sent_relation.v; prep -top sent_relation -flatten; opt -full; async2sync; dffunmap; write_smt2 -wires build/sent_relation.smt2'
} > build/sent_relation.ys
yosys -ql build/sent_relation.yosys.log -s build/sent_relation.ys
printf 'state 17:*\nassert [active]\n' > build/sent_active.base.smtc
printf 'always\nassert [active]\n' > build/sent_active.ind.smtc
yosys-smtbmc -s "${SOLVER:-yices}" -t 40 --presat --noprogress --smtc build/sent_active.base.smtc --dump-vcd build/sent_relation.base.vcd build/sent_relation.smt2
yosys-smtbmc -s "${SOLVER:-yices}" -i -t 20 --presat --noprogress --smtc build/sent_active.ind.smtc --dump-vcd build/sent_relation.ind.vcd build/sent_relation.smt2
