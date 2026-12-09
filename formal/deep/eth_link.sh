#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
python3 prog/gen.py eth_tx build/eth_tx.vh out_base=0 set_base=0 side_base=0 out_count=1 set_count=1 diff=1 out_right=1 autopull=1 timeout=0xffff crc_init=11 y=11
{
    echo 'read_verilog ../src/pe_fifo.v ../src/pe_engine.v'
    echo 'read_verilog -formal -DETH_LINK_PULSES -I build prog/eth_tx_spec.v; hierarchy -check -top eth_tx_spec; proc; flatten; memory_map; opt_clean; cd eth_tx_spec'
    for sig in pc delay page trap wake prog shiftcfg pinmap pincfg set_mask side_mask div_hit divcnt clkdiv annul crc to_cnt timeout y; do
        echo "rename u_eng.$sig probe_$sig"
    done
    echo 'expose w:probe_* w:idle_seen w:cyc w:flag0 w:fetch_q w:poe w:pout w:plate w:s_e w:s_l'
    echo 'cd ..; rename eth_tx_spec eth_observed'
    echo 'read_verilog -formal deep/eth_link.v; prep -top eth_link -flatten; opt -full; async2sync; dffunmap; write_smt2 -wires build/eth_link.smt2'
} > build/eth_link.ys
yosys -ql build/eth_link.yosys.log -s build/eth_link.ys
printf 'state 128:*\nassert [idle_seen]\n' > build/eth_link.base.smtc
printf 'always\nassert [idle_seen]\n' > build/eth_link.ind.smtc
yosys-smtbmc -s "${SOLVER:-yices}" -t 144 --presat --noprogress --smtc build/eth_link.base.smtc --dump-vcd build/eth_link.base.vcd build/eth_link.smt2
yosys-smtbmc -s "${SOLVER:-yices}" -i -t 16 --presat --noprogress --smtc build/eth_link.ind.smtc --dump-vcd build/eth_link.ind.vcd build/eth_link.smt2
