#!/bin/sh
# Pad-level timing non-interference (see formal/ni_pad.v), on the whole
# chip top level, unbounded (k-induction) with yosys-smtbmc.
# Usage: formal/ni_pad.sh [solver]
#   NI_PAD_ONLY="xh foot pins P C uart" is the original default suite.
#   The additional modes release and xh_induct check per-pin OE release and
#   prove the netlist rewrite compositionally for an unbounded run.
#   P_induct and C_induct run the split two-predecessor physical-pad proofs.
#   P_cover and C_cover reach the vacuity covers; leak is the negative
#   control (a data-dependent program must fail at the pads).
#
# The design is read from src/ unchanged. Everything that names the RTL is
# a variable here, so a branch whose chip differs (v5: SRAM program memory)
# sets these and reuses the harness:
#   NI_SRC     source files                 NI_TOP   top module
#   NI_DEL     cells to delete (blackboxes: the art panels, SRAM macros)
#   NI_CORE    the core instance            NI_ENG   the engine instances
#   NI_CUT     nets cut into free inputs, as "net:port" pairs: the
#              instruction memories' and the packet RAM's read data
#
# v5 (ported from main, stage 4): the defaults are v5's chip. The memories
# are the IHP SRAM macros (Yosys defines SYNTHESIS, so pe_sram instantiates
# them); their cells are deleted and their read data (the three instruction
# memories' and the packet RAM's) cut into free inputs, exactly as main cuts
# v4's latch memories. Three engines; the SPI slave's pre-read (bus_pre) is
# a bus output like the others. Stage 3: the MAC's outputs are cut (NI_XCUT);
# stage 5: the line decoders' too, and each engine's own pin view is exposed.
set -e
cd "$(dirname "$0")"
. ./counterexample.sh
SOLVER=${1:-yices}
S=../src
NI_SRC=${NI_SRC:-"$S/project.v $S/pe_spi.v $S/pe_core.v $S/pe_engine.v $S/pe_fifo.v $S/pe_dma.v $S/pe_mac.v $S/pe_line.v $S/pe_sram.v $S/RM_IHPSG13_1P_512x16_c2_bm_bist.v $S/RM_IHPSG13_1P_1024x16_c2_bm_bist.v"}
NI_TOP=${NI_TOP:-tt_um_jeddfadhley_protocol_emu}
NI_DEL=${NI_DEL:-"t:RM_IHPSG13_*"}
NI_CORE=${NI_CORE:-u_core}
NI_ENG=${NI_ENG:-"u_e0 u_e1 u_e2"}
# v5 stage 3: the shared MAC's outputs are cut too (its state is free per
# chip: any busy pattern, any result, any RAM request; pe_mac's own proofs,
# formal/run.sh and formal/mac_run.sh, cover what it does). v5 stage 5: so
# are the line decoders' (pe_line, one per engine: enable, the three
# decoded pins, register reads), which drive no pad and only replace pins
# 12-14 in an engine's view, and pins are free per chip anyway. ni_pad_chip.vh
# feeds them from one free word per chip (NI_XW bits, NI_XPORTS).
NI_XCUT=${NI_XCUT:-"$NI_CORE.mac_q:in_mac_q $NI_CORE.mac_busy:in_mac_busy $NI_CORE.mac_owner:in_mac_owner
  $NI_CORE.mac_en:in_mac_en $NI_CORE.mac_acc:in_mac_acc $NI_CORE.mac_req:in_mac_req
  $NI_CORE.mac_we:in_mac_we $NI_CORE.mac_addr:in_mac_addr $NI_CORE.mac_wd:in_mac_wd
  $NI_CORE.len0:in_len0 $NI_CORE.len1:in_len1 $NI_CORE.len2:in_len2
  $NI_CORE.lrx0:in_lrx0 $NI_CORE.lrx1:in_lrx1 $NI_CORE.lrx2:in_lrx2
  $NI_CORE.lrd0:in_lrd0 $NI_CORE.lrd1:in_lrd1 $NI_CORE.lrd2:in_lrd2"}
NI_CUT=${NI_CUT:-"$NI_CORE.instr0:in_instr0 $NI_CORE.instr1:in_instr1 $NI_CORE.instr2:in_instr2 $NI_CORE.pram_rdata:in_pram_rdata $NI_XCUT"}
# the SPI deserializer's outputs: host traffic becomes free bus inputs.
# v5-speed: PEMU_HOSTDEC_COMB (src/project.v) decodes these free outputs
# directly; on the chip the decode is registered from the SPI slave's next
# values, and formal/hostdec.v (run.sh) proves the two equal in every clock.
NI_BUS=${NI_BUS:-"bus_we bus_re bus_rc bus_pre bus_addr bus_wdata miso"}
mkdir -p build

# Signals the harness reads, lifted to ports (expose) without touching the RTL
ESIGS="tick delay done trapped jump jump_addr annul pc page time_cnt to_cnt divcnt div_hit
       stalled clkdiv prog pinmap pincfg shiftcfg timeout trap smask wake armed edge_lvl edge_sel
       x y osr isr osr_cnt isr_cnt tx_count rx_count tx_head crc out_mask late_val oe_mask cop_ready pin_in"
CSIGS="pin_out pin_oe pin_late pin_neg pin_pad pin_in ctrl ctrl2 flags restart step fetch0 fetch1 fetch2
       dma0 dma1 imem_sel bank freeze"
REN=""; EXP=""; CUTP=""; e=0
for inst in $NI_ENG; do for s in $ESIGS; do
  REN="$REN rename $NI_CORE.$inst.$s e${e}_$s;"; EXP="$EXP e${e}_$s"
done; e=$((e + 1)); done
for s in $CSIGS; do REN="$REN rename $NI_CORE.$s c_$s;"; EXP="$EXP c_$s"; done
for c in $NI_CUT; do REN="$REN rename ${c%%:*} ${c##*:};"; CUTP="$CUTP ${c##*:}"; done

# tt_x: the chip with the cuts; expose -input removes each cut net's driver.
# memory maps the FIFOs' storage to plain flip-flops (same behaviour; tt_xh
# below needs every flip-flop as its own block)
yosys -q -p "read_verilog -DPEMU_HOSTDEC_COMB $NI_SRC
  hierarchy -top $NI_TOP; delete $NI_DEL; proc; flatten
  cd $NI_TOP; $REN
  expose -input $NI_BUS $CUTP
  expose $EXP; cd ..; opt_clean; memory; opt_clean; rename $NI_TOP tt_x
  write_verilog -noattr build/tt_x.v"

# tt_xh: the same netlist stepped in half clocks, for the proofs at the pads.
# Every flip-flop of tt_x is written by Yosys as a one-statement
# `always @(posedge clk)` block (or begin-end block), except the late path's one `always @(negedge clk)`. Each becomes `always @($global_clock) if (ni_rise)`
# (resp. `if (ni_fall)`): one solver step per half clock, a rising-edge
# flip-flop takes its input only on the step that crosses a rising edge, the
# falling-edge one only on a falling edge. This is clk2fflogic's semantics
# for a free-running clock without its extra state, which k-induction needs;
# NI_HALF_FLOW=clk2fflogic uses Yosys's clk2fflogic on tt_x instead (slower,
# used to cross-check). The counts are checked so a netlist with any other
# kind of clocked block stops the run instead of being mis-modelled.
npos=$(grep -c "always @(posedge clk)\( begin\)\{0,1\}$" build/tt_x.v); nneg=$(grep -c "always @(negedge clk)\( begin\)\{0,1\}$" build/tt_x.v)
nall=$(grep -c "always @" build/tt_x.v)
if [ $((npos + nneg)) != "$nall" ] || [ "$nneg" = 0 ]; then
  echo "tt_x.v has clocked blocks the half-clock model does not handle ($npos pos, $nneg neg, $nall in all)"; exit 1
fi
sed -e 's/^module tt_x(/module tt_xh(ni_rise, ni_fall, /' \
    -e 's/^  input clk;$/  input clk;\
  input ni_rise;\
  input ni_fall;/' \
    -e 's/always @(posedge clk)\( begin\)\{0,1\}$/always @($global_clock) if (ni_rise)\1/' \
    -e 's/always @(negedge clk)\( begin\)\{0,1\}$/always @($global_clock) if (ni_fall)\1/' build/tt_x.v > build/tt_xh.v
[ "$(grep -c 'if (ni_rise)\( begin\)\{0,1\}$' build/tt_xh.v)" = "$npos" ] && [ "$(grep -c 'if (ni_fall)\( begin\)\{0,1\}$' build/tt_xh.v)" = "$nneg" ] \
  && grep -q "^  input ni_fall;" build/tt_xh.v || { echo "tt_xh.v: rewrite failed"; exit 1; }

# tt_pins: the pin path alone (for the one-chip lemma ni_pins.v): the same
# top level with the engines' pin-write outputs cut too
PREN=""; PCUT=""; e=0
for inst in $NI_ENG; do for p in om ov lv em ev; do
  PREN="$PREN rename $NI_CORE.$p$e in_$p$e;"; PCUT="$PCUT in_$p$e"
done; e=$((e + 1)); done
yosys -q -p "read_verilog -DPEMU_HOSTDEC_COMB $NI_SRC
  hierarchy -top $NI_TOP; delete $NI_DEL; proc; flatten
  cd $NI_TOP; $PREN
  rename $NI_CORE.pin_out c_pin_out; rename $NI_CORE.pin_oe c_pin_oe
  rename $NI_CORE.pin_late c_pin_late; rename $NI_CORE.pin_neg c_pin_neg
  rename $NI_CORE.pad_if_low c_pad_if_low; rename $NI_CORE.pad_if_high c_pad_if_high
  expose -input $NI_BUS $PCUT
  expose c_pin_out c_pin_oe c_pin_late c_pin_neg c_pad_if_low c_pad_if_high; cd ..; opt_clean
  rename $NI_TOP tt_pins
  write_verilog -noattr build/tt_pins.v"

# smt2 for one proof: $1 name, $2 defines, $3 harness, $4 top, $5 design.
# With NI_HALF the design is tt_xh (half-clock steps, see above);
# $5 = clk2fflogic takes tt_x through Yosys's clk2fflogic instead (ni_pins.v,
# whose design is tt_pins, always does: it is small).
smt() {
  prep="prep -top $4"
  if [ "${NI_FLATTEN:-0}" = 1 ]; then prep="$prep -flatten; opt -full"; fi
  d=tt_x; flow="$prep; async2sync; dffunmap"
  case " $2 " in *" -DNI_HALF "*)
    if [ "${NI_HALF_FLOW:-}" = clk2fflogic ]; then flow="$prep; clk2fflogic"
    else d=tt_xh; fi ;; esac
  case "$5" in tt_pins) d=tt_pins; flow="$prep; clk2fflogic" ;; esac
  yosys -q -p "read_verilog -formal build/$d.v; read_verilog -formal -I. -Ibuild $2 $( [ $d = tt_xh ] && echo -DNI_XH ) ni_pad_lib.v $3; $flow; write_smt2 -wires build/$1.smt2"
}

status() { tr "\r" "\n" < "$1" | grep -o "##.*Status.*" | tail -1; }

prove() {
  name=$1; depth=$2
  t0=$(date +%s)
  yosys-smtbmc -s "$SOLVER" -t "$depth" --presat build/$name.smt2 > build/$name.bmc.log 2>&1 || { tail -20 build/$name.bmc.log; exit 1; }
  echo "== $name: BMC depth $depth: $(status build/$name.bmc.log)"
  yosys-smtbmc -s "$SOLVER" -i -t "$depth" --presat build/$name.smt2 > build/$name.ind.log 2>&1 || { tail -20 build/$name.ind.log; exit 1; }
  echo "== $name: k-induction depth $depth: $(status build/$name.ind.log) ($(( $(date +%s) - t0 )) s)"
}

cover() {
  name=$1; depth=$2; what=$3
  t0=$(date +%s)
  yosys-smtbmc -s "$SOLVER" -c -t "$depth" --presat build/$name.smt2 > build/$name.cover.log 2>&1 || { tail -20 build/$name.cover.log; exit 1; }
  echo "== $name: cover ($what): $(status build/$name.cover.log) ($(( $(date +%s) - t0 )) s)"
}

ONLY=${NI_PAD_ONLY:-"xh foot pins P C uart"}
for m in $ONLY; do case $m in
  xh)
    # The half-clock model tt_xh against Yosys's clk2fflogic of tt_x: both
    # from one all-zero state, the same inputs, every output and the timing
    # state compared on every half clock after reset. BMC to 11 half clocks:
    # reset, a CTRL write, the first instruction and its early and late pin
    # edges (the earliest a late edge can come). Deeper is slow: the two
    # encodings make the solver re-prove all state equal at every step.
    # Then the same check must FAIL when the
    # rewrite moves the falling-edge flip-flop to the rising edge.
    xh_check() {
      yosys -q -p "read_verilog -formal build/tt_x.v build/$1.v ni_xh_equiv.v; prep -top ni_xh_equiv; setundef -zero -init; clk2fflogic; write_smt2 -wires build/$2.smt2" || return 2
      yosys-smtbmc -s "$SOLVER" -t ${DEPTH_XH:-11} --presat build/$2.smt2 > build/$2.log 2>&1
    }
    t0=$(date +%s)
    xh_check tt_xh ni_xh_equiv || { tail -20 build/ni_xh_equiv.log; exit 1; }
    echo "== ni_xh_equiv: BMC depth ${DEPTH_XH:-11}: $(status build/ni_xh_equiv.log) ($(( $(date +%s) - t0 )) s)"
    sed 's/always @(\$global_clock) if (ni_fall)/always @($global_clock) if (ni_rise)/' build/tt_xh.v > build/tt_xh_mut.v
    if xh_check tt_xh_mut ni_xh_mut; then
      echo "!! ni_xh_equiv does not catch a wrong rewrite"; exit 1
    elif ! found_counterexample "$?" build/ni_xh_mut.log; then
      echo "!! wrong-edge check failed to produce a counterexample"; exit 1
    fi
    echo "== ni_xh_equiv: a falling-edge flip-flop moved to the rising edge is caught" ;;
  xh_induct)
    python3 deep/xh_structure.py build/tt_x.v build/tt_xh.v
    yosys -qp 'read_verilog -formal deep/xh_cell.v; prep -top xh_cell; clk2fflogic; write_smt2 -wires build/xh_cell.smt2'
    prove xh_cell ${DEPTH_XH_INDUCT:-24} ;;
  foot)
    smt ni_pad_foot "-DNI_FOOT" ni_pad.v ni_pad
    prove ni_pad_foot 2 ;;
  pins)
    smt ni_pins "-DNI_HALF" ni_pins.v ni_pins tt_pins  # NI_HALF: both edges
    prove ni_pins ${DEPTH_PINS:-6}
    cover ni_pins 16 "a pad changes after a falling edge" ;;
  release)
    smt ni_release "-DNI_HALF -DRELEASE_CHECK" ni_pins.v ni_pins tt_pins
    prove ni_release ${DEPTH_RELEASE:-24}
    cover ni_release 24 "OE falls with no data write and with a same-clock data write the pad must not take" ;;
  P_induct|C_induct)
    name=ni_pad_${m%_induct}_cert
    defines=-DNI_HALF
    if [ "$m" = C_induct ]; then defines="$defines -DNI_CT"; fi
    NI_FLATTEN=1 smt "$name" "$defines" ni_pad.v ni_pad
    python3 deep/pad_induct.py "build/$name.smt2" "$SOLVER" ;;
  P)
    smt ni_pad_P "-DNI_HALF" ni_pad.v ni_pad
    prove ni_pad_P ${DEPTH_P:-8}
    cover ni_pad_P ${COVER_P:-12} "a late edge in one chip and not the other" ;;
  C)
    smt ni_pad_C "-DNI_HALF -DNI_CT" ni_pad.v ni_pad
    prove ni_pad_C ${DEPTH_C:-8} ;;
  P_cover|C_cover)
    # Vacuity: the covers in ni_pad.v (NI_COVERS) under theorem P's or C's
    # own assumptions, both edges. BMC from reset must reach each one.
    defines="-DNI_HALF -DNI_COVERS"
    if [ "$m" = C_cover ]; then defines="$defines -DNI_CT"; fi
    smt ni_pad_$m "$defines" ni_pad.v ni_pad
    cover ni_pad_$m ${COVER_VAC:-16} "edges in both chips, different data, FIFOs fill and drain" ;;
  leak)
    # The negative control: the UART harness (ni_uart.v, same host script,
    # same pin), keeping only the claim at the pads (NI_PADS_ONLY). With the
    # shipped uart_tx, BMC to the same depth passes; with leak_tx (one data
    # bit picks a branch: formal/leak/leak_tx.pasm) it must FAIL.
    python3 prog/gen.py uart_tx build/uart_tx.vh out_base=8 set_base=8 set_count=1 out_right=1 x=7
    python3 prog/gen.py leak/leak_tx.pasm build/leak_tx.vh out_base=8 set_base=8 set_count=1 out_right=1 x=7
    ldep=${DEPTH_LEAK:-52}   # not d: smt() sets d
    smt ni_leak_ok "-DNI_HALF -DNI_PADS_ONLY" ni_uart.v ni_uart
    t0=$(date +%s)
    yosys-smtbmc -s "$SOLVER" -t "$ldep" --presat build/ni_leak_ok.smt2 > build/ni_leak_ok.log 2>&1 || { tail -20 build/ni_leak_ok.log; exit 1; }
    echo "== ni_leak: uart_tx, pads only, BMC depth $ldep: $(status build/ni_leak_ok.log) ($(( $(date +%s) - t0 )) s)"
    smt ni_leak "-DNI_HALF -DNI_PADS_ONLY -DNI_LEAK" ni_uart.v ni_uart
    t0=$(date +%s)
    if yosys-smtbmc -s "$SOLVER" -t "$ldep" --presat build/ni_leak.smt2 > build/ni_leak.log 2>&1; then
      echo "!! ni_leak: the leaking program passes (the pad claim would be vacuous)"; exit 1
    elif ! found_counterexample "$?" build/ni_leak.log; then
      tail -20 build/ni_leak.log; echo "!! ni_leak: the check did not run"; exit 1
    fi
    echo "== ni_leak: leak_tx fails at the pads, as it must ($(tr '\r' '\n' < build/ni_leak.log | grep -o 'Assert failed in .*' | head -1), step $(tr '\r' '\n' < build/ni_leak.log | grep -o 'Checking assertions in step [0-9]*' | tail -1 | grep -o '[0-9]*$'), $(( $(date +%s) - t0 )) s)" ;;
  uart)
    python3 prog/gen.py uart_tx build/uart_tx.vh out_base=8 set_base=8 set_count=1 out_right=1 x=7
    smt ni_uart "-DNI_HALF" ni_uart.v ni_uart
    prove ni_uart ${DEPTH_UART:-6}
    # the reachability cover needs ~18 clocks: one step per clock is enough
    smt ni_uart_cov "" ni_uart.v ni_uart
    cover ni_uart_cov ${COVER_UART:-20} "a pushed byte is pulled" ;;
esac; done
echo "Pad-level timing non-interference: $ONLY proved."
