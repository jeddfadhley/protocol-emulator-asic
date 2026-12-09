#!/bin/sh
# Arbitrary times and values for the two permitted pushes, as in prog/run.sh.
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
for name in uart_tx uart_tx_min; do
    harness=prog
    config=x=7
    defs=
    if [ "$name" = uart_tx_min ]; then
        harness=superopt
        config=pull_thresh=8
        defs=-DSHORT_UART
    fi
    python3 prog/gen.py "$name" "build/$name.vh" out_base=8 set_base=8 set_count=1 out_right=1 "$config"
    {
      echo "read_verilog ../src/pe_fifo.v ../src/pe_engine.v"
      echo "read_verilog -formal -I build $harness/${name}_spec.v"
      echo "hierarchy -check -top ${name}_spec; proc; flatten; memory_map; opt_clean; cd ${name}_spec"
      for sig in pc delay trap page x osr osr_cnt prog pinmap pincfg shiftcfg mov_mask set_mask side_mask annul div_hit clkdiv divcnt tx_count; do
          echo "rename u_eng.$sig probe_$sig"
      done
      for slot in 0 1 2 3; do echo "rename u_eng.u_txf.mem[$slot] slot$slot"; done
      echo "rename u_eng.u_txf.rptr rp; rename u_eng.u_txf.wptr wp"
      echo "expose w:probe_* w:slot* w:rp w:wp w:started w:busy w:starting w:line w:qn w:pushes w:wait_cnt w:t w:q0 w:q1 w:cur w:fetch_q"
      echo "cd ..; rename ${name}_spec uart_observed"
      echo "read_verilog -formal $defs deep/uart_relation.v; prep -top uart_relation -flatten; opt -full; async2sync; dffunmap; write_smt2 -wires build/${name}_relation.smt2"
    } > "build/${name}_relation.ys"
    yosys -Qql "build/${name}_relation.yosys.log" -s "build/${name}_relation.ys"
    # Configuration completes at step 12. The base checks nineteen active
    # states, enough for even the full sixteen-predecessor induction bound.
    printf 'state 13:*\nassert [started]\n' > build/uart_active.base.smtc
    printf 'always\nassert [started]\n' > build/uart_active.ind.smtc
    yosys-smtbmc -s "${SOLVER:-yices}" -t 32 --presat --noprogress --smtc build/uart_active.base.smtc --dump-vcd "build/$name.relation.base.vcd" "build/${name}_relation.smt2"
    yosys-smtbmc -s "${SOLVER:-yices}" -i -t 16 --presat --noprogress --smtc build/uart_active.ind.smtc --dump-vcd "build/$name.relation.ind.vcd" "build/${name}_relation.smt2"
done
