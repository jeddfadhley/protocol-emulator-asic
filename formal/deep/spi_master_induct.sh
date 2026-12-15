#!/bin/sh
# Mode-0 firmware at divider zero with the original unconstrained push timing.
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
python3 prog/gen.py spi_master build/spi_master.vh out_base=1 in_base=2 side_base=0 autopull=1 autopush=1 push_thresh=8 pull_thresh=8
{
    echo 'read_verilog ../src/pe_fifo.v ../src/pe_engine.v'
    echo 'read_verilog -formal -I build prog/spi_master_spec.v; hierarchy -check -top spi_master_spec; proc; flatten; memory_map; opt_clean; cd spi_master_spec'
    for sig in pc delay page trap osr osr_cnt isr isr_cnt prog pinmap pincfg shiftcfg side_mask annul div_hit clkdiv divcnt tx_count; do
        echo "rename u_eng.$sig probe_$sig"
    done
    for slot in 0 1 2 3; do echo "rename u_eng.u_txf.mem[$slot] slot$slot"; done
    echo 'rename u_eng.u_txf.rptr rp; rename u_eng.u_txf.wptr wp; rename u_eng.u_rxf.rptr rrp; rename u_eng.u_rxf.wptr rwp'
    echo 'expose w:probe_* w:slot* w:rp w:wp w:rrp w:rwp w:started w:chosen w:got w:pushes w:qn w:q0 w:q1 w:cur w:nbit w:falls w:rx_level w:fetch_q w:dev w:sck w:sck_p w:mosi w:run w:wait_cnt w:since w:sync1 w:sync2 w:dly'
    echo 'cd ..; rename spi_master_spec spi_observed'
    echo 'read_verilog -formal deep/spi_master_relation.v; prep -top spi_master_relation -flatten; opt -full; async2sync; dffunmap; write_smt2 -wires build/spi_master_relation.smt2'
} > build/spi_master_relation.ys
yosys -ql build/spi_master_relation.yosys.log -s build/spi_master_relation.ys
printf 'state 13:*\nassert [started]\n' > build/spi_active.base.smtc
printf 'always\nassert [started]\n' > build/spi_active.ind.smtc
yosys-smtbmc -s "${SOLVER:-yices}" -t 36 --presat --noprogress --smtc build/spi_active.base.smtc --dump-vcd build/spi_master_relation.base.vcd build/spi_master_relation.smt2
yosys-smtbmc -s "${SOLVER:-yices}" -i -t 16 --presat --noprogress --smtc build/spi_active.ind.smtc --dump-vcd build/spi_master_relation.ind.vcd build/spi_master_relation.smt2
