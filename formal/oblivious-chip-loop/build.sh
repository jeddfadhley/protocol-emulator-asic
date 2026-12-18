#!/bin/sh
# Build the chip netlists for Theorem T at chip level with the pad loop
# (step B3, formal/oblivious-chip-loop/ni_chip.v). As formal/oblivious-chip/
# build.sh (step B2), except that the three line decoders (pe_line) are no
# longer cut: they are the RTL, and their state is lifted to ports.
# The design is src/ unchanged, through the same Yosys flow as formal/ni_pad.sh:
# the whole top level, flattened, with the SRAM macros deleted and their read
# data (three instruction memories, the packet RAM) cut into free inputs, the
# SPI slave's bus outputs cut into free inputs, and the shared MAC's outputs
# cut into free inputs (the line decoders stay in). Internal
# signals the harness reads are lifted to ports (expose); no logic changes.
#   build/tt_c.v   one solver step per clock
#   build/tt_cr.v  tt_c with the host read data (bus_rdata) as a port, for
#                  the adaptive-host negative control (controls.sh)
#   build/tt_ch.v  the same netlist stepped in half clocks (formal/ni_pad.sh's
#                  rewrite, with the same counting checks)
set -e
cd "$(dirname "$0")"
S=../../src
mkdir -p build
SRC="$S/project.v $S/pe_spi.v $S/pe_core.v $S/pe_engine.v $S/pe_fifo.v $S/pe_dma.v $S/pe_mac.v $S/pe_line.v $S/pe_sram.v $S/RM_IHPSG13_1P_512x16_c2_bm_bist.v $S/RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
TOP=tt_um_jeddfadhley_protocol_emu
C=u_core
# cut: the memories' read data and the MAC's outputs
CUT="$C.instr0:in_instr0 $C.instr1:in_instr1 $C.instr2:in_instr2 $C.pram_rdata:in_pram_rdata
  $C.mac_q:in_mac_q $C.mac_busy:in_mac_busy $C.mac_owner:in_mac_owner
  $C.mac_en:in_mac_en $C.mac_acc:in_mac_acc $C.mac_req:in_mac_req
  $C.mac_we:in_mac_we $C.mac_addr:in_mac_addr $C.mac_wd:in_mac_wd"
BUS="bus_we bus_re bus_rc bus_pre bus_addr bus_wdata miso"
ESIGS="tick delay done trapped jump jump_addr annul pc page time_cnt to_cnt divcnt div_hit
       stalled clkdiv prog pinmap pincfg shiftcfg timeout trap smask wake armed edge_lvl edge_sel
       x y osr isr osr_cnt isr_cnt tx_count rx_count crc crc_x crcpoly crcpoly_x pop_armed
       out_mask late_val oe_mask flag_set flag_clr"
CSIGS="pin_out pin_oe pin_late pin_neg pad_if_low pad_if_high ctrl ctrl2 flags restart step flush
       fetch0 fetch1 fetch2 imem_sel imem_page bank freeze sync1 sync2 dma_chs
       dpush0 dpush1 dpush2 dpop0 dpop1 dpop2"
# each line decoder's whole state (pe_line), and what it gives its engine
LSIGS="cfg bitinc sample_at stat phase prev_in prev_lvl man_lvl man_pending man_valid man_due
       man_start man_hunt seen unlocked quiet run_val stuff_pend hold run_len rx_bit rx_clk rx_evt"
REN=""; EXP=""; CUTP=""
for e in 0 1 2; do for s in $ESIGS; do
  REN="$REN rename $C.u_e$e.$s e${e}_$s;"; EXP="$EXP e${e}_$s"
done; done
for e in 0 1 2; do for s in $LSIGS; do
  REN="$REN rename $C.u_l$e.$s l${e}_$s;"; EXP="$EXP l${e}_$s"
done; REN="$REN rename $C.len$e c_len$e; rename $C.lrx$e c_lrx$e;"; EXP="$EXP c_len$e c_lrx$e"; done
for s in $CSIGS; do REN="$REN rename $C.$s c_$s;"; EXP="$EXP c_$s"; done
for c in $CUT; do REN="$REN rename ${c%%:*} ${c##*:};"; CUTP="$CUTP ${c##*:}"; done
# $1 netlist name, $2 extra nets to expose
net() {
  yosys -q -p "read_verilog -DPEMU_HOSTDEC_COMB $SRC
    hierarchy -top $TOP; delete t:RM_IHPSG13_*; proc; flatten
    cd $TOP; $REN
    expose -input $BUS $CUTP
    expose $EXP $2; cd ..; opt_clean; memory; opt_clean; rename $TOP $1
    write_verilog -noattr build/$1.v"
}
net tt_c ""
# for the adaptive-host negative control only: the host's read data as a port
net tt_cr "bus_rdata"

npos=$(grep -c "always @(posedge clk)\( begin\)\{0,1\}$" build/tt_c.v); nneg=$(grep -c "always @(negedge clk)\( begin\)\{0,1\}$" build/tt_c.v)
nall=$(grep -c "always @" build/tt_c.v)
if [ $((npos + nneg)) != "$nall" ] || [ "$nneg" = 0 ]; then
  echo "tt_c.v has clocked blocks the half-clock model does not handle ($npos pos, $nneg neg, $nall in all)"; exit 1
fi
sed -e 's/^module tt_c(/module tt_ch(ni_rise, ni_fall, /' \
    -e 's/^  input clk;$/  input clk;\
  input ni_rise;\
  input ni_fall;/' \
    -e 's/always @(posedge clk)\( begin\)\{0,1\}$/always @($global_clock) if (ni_rise)\1/' \
    -e 's/always @(negedge clk)\( begin\)\{0,1\}$/always @($global_clock) if (ni_fall)\1/' build/tt_c.v > build/tt_ch.v
[ "$(grep -c 'if (ni_rise)\( begin\)\{0,1\}$' build/tt_ch.v)" = "$npos" ] && [ "$(grep -c 'if (ni_fall)\( begin\)\{0,1\}$' build/tt_ch.v)" = "$nneg" ] \
  && grep -q "^  input ni_fall;" build/tt_ch.v || { echo "tt_ch.v: rewrite failed"; exit 1; }
echo "built build/tt_c.v and build/tt_ch.v ($npos rising, $nneg falling blocks)"
