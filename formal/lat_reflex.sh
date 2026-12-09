#!/bin/sh
# The reflex theorem (formal/lat_reflex.v): pin-to-pin latency with an
# exact clock count, on the whole chip, for any host traffic outside the
# listed exclusions and any programs on engines 1 and 2. Unbounded
# (k-induction) with yosys-smtbmc, the engine SymbiYosys runs.
# Usage: formal/lat_reflex.sh [solver]
#   LR_ONLY="A B D cover neg" selects parts (default: all).
#
# A  CLKDIV 0: OUT rises exactly at edge k+3
# B  IMEM writes to engine 0 allowed: exactly k+3+f
# D  CLKDIV d, any d in 1..15: exactly the engine's second tick, within
#    [k+3+d, k+3+2d]
# neg  checks that must FAIL (a counterexample, BMC from reset): each
#    weakens one exclusion or breaks the RTL, and the claim must break.
set -e
cd "$(dirname "$0")"
SOLVER=${1:-yices}
ONLY=${LR_ONLY:-"A B D cover neg"}
S=../src
SRC="$S/project.v $S/pe_spi.v $S/pe_core.v $S/pe_engine.v $S/pe_fifo.v $S/pe_dma.v $S/pe_mac.v $S/pe_line.v $S/pe_sram.v $S/RM_IHPSG13_1P_512x16_c2_bm_bist.v $S/RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
F=$PWD
B=build/lr
mkdir -p $B

# tt_r: the chip as formal/ni_pad.sh builds tt_x (the same cuts: the SPI
# slave's bus outputs, the memories' read data, the MAC's and the line
# decoders' outputs become free inputs), plus OUT's two pad registers.
# $1: source directory (the checks that must fail use a mutated copy).
build_chip() {
  src=$(echo "$SRC" | sed "s#\.\./src/#$1/#g")
  ESIGS="tick delay done trapped jump jump_addr annul pc page time_cnt to_cnt divcnt div_hit
         stalled clkdiv prog pinmap pincfg shiftcfg timeout trap smask wake armed edge_lvl edge_sel
         x y osr isr osr_cnt isr_cnt tx_count rx_count tx_head crc out_mask late_val oe_mask cop_ready pin_in"
  CSIGS="pin_out pin_oe pin_late pin_neg pin_pad pin_in ctrl ctrl2 flags restart step fetch0 fetch1 fetch2
         dma0 dma1 imem_sel bank freeze pad_if_low pad_if_high"
  C=u_core
  CUT="$C.instr0:in_instr0 $C.instr1:in_instr1 $C.instr2:in_instr2 $C.pram_rdata:in_pram_rdata
       $C.mac_q:in_mac_q $C.mac_busy:in_mac_busy $C.mac_owner:in_mac_owner
       $C.mac_en:in_mac_en $C.mac_acc:in_mac_acc $C.mac_req:in_mac_req
       $C.mac_we:in_mac_we $C.mac_addr:in_mac_addr $C.mac_wd:in_mac_wd
       $C.len0:in_len0 $C.len1:in_len1 $C.len2:in_len2
       $C.lrx0:in_lrx0 $C.lrx1:in_lrx1 $C.lrx2:in_lrx2
       $C.lrd0:in_lrd0 $C.lrd1:in_lrd1 $C.lrd2:in_lrd2"
  REN=""; EXP=""; CUTP=""; e=0
  for inst in u_e0 u_e1 u_e2; do for s in $ESIGS; do
    REN="$REN rename $C.$inst.$s e${e}_$s;"; EXP="$EXP e${e}_$s"
  done; e=$((e + 1)); done
  for s in $CSIGS; do REN="$REN rename $C.$s c_$s;"; EXP="$EXP c_$s"; done
  for c in $CUT; do REN="$REN rename ${c%%:*} ${c##*:};"; CUTP="$CUTP ${c##*:}"; done
  yosys -q -p "read_verilog -DPEMU_HOSTDEC_COMB $src
    hierarchy -top tt_um_jeddfadhley_protocol_emu; delete t:RM_IHPSG13_*; proc; flatten
    cd tt_um_jeddfadhley_protocol_emu; $REN
    expose -input bus_we bus_re bus_rc bus_pre bus_addr bus_wdata miso $CUTP
    expose $EXP; cd ..; opt_clean; memory; opt_clean; rename tt_um_jeddfadhley_protocol_emu tt_r
    write_verilog -noattr $2" 2>&1 | grep -v "Latch inferred" || true
}

# $1 name, $2 defines, $3 chip netlist, $4 directory holding lat_reflex.v
smt() {
  (cd $4 && yosys -q -p "read_verilog -formal $3; read_verilog -formal -I. -I$F -I$F/$B $2 $F/ni_pad_lib.v lat_reflex.v
    prep -top lat_reflex; async2sync; dffunmap; write_smt2 -wires $F/$B/$1.smt2") 2>&1 | grep -v parallel_case || true
}

status() { tr "\r" "\n" < "$1" | grep -o "##.*Status.*" | tail -1; }

prove() {
  name=$1; depth=$2; t0=$(date +%s)
  yosys-smtbmc -s "$SOLVER" -t "$depth" --presat $B/$name.smt2 > $B/$name.bmc.log 2>&1 || { tail -20 $B/$name.bmc.log; exit 1; }
  echo "== $name: BMC depth $depth: $(status $B/$name.bmc.log)"
  yosys-smtbmc -s "$SOLVER" -i -t "$depth" --presat $B/$name.smt2 > $B/$name.ind.log 2>&1 || { tail -20 $B/$name.ind.log; exit 1; }
  echo "== $name: k-induction depth $depth: $(status $B/$name.ind.log) ($(( $(date +%s) - t0 )) s)"
}

python3 prog/gen.py ../sw/programs/reflex.pasm $B/reflex.vh set_base=9 set_count=1 in_base=11 > /dev/null
build_chip ../src $PWD/$B/tt_r.v

for m in $ONLY; do case $m in
  A) smt lr_A "" $PWD/$B/tt_r.v .
     prove lr_A ${DEPTH_A:-24} ;;
  B) smt lr_B "-DLR_IMEM -DLR_HOLD" $PWD/$B/tt_r.v .
     prove lr_B ${DEPTH_B:-24} ;;
  D) smt lr_D "-DLR_DIV -DLR_HOLD" $PWD/$B/tt_r.v .
     prove lr_D ${DEPTH_D:-24} ;;
  cover)
     for v in "A:" "B:-DLR_IMEM -DLR_HOLD" "D:-DLR_DIV -DLR_HOLD"; do
       n=lr_cov_${v%%:*}; smt $n "${v#*:}" $PWD/$B/tt_r.v .
       t0=$(date +%s)
       yosys-smtbmc -s "$SOLVER" -c -t ${COVER_DEPTH:-30} --presat $B/$n.smt2 > $B/$n.log 2>&1 || { tail -20 $B/$n.log; exit 1; }
       echo "== $n: cover (OUT rises after host traffic): $(status $B/$n.log) ($(( $(date +%s) - t0 )) s)"
     done ;;
  neg)
     # name | defines | sed edit of lat_reflex.v ("" = none) | mutated RTL ("" = none)
     neg() {
       name=$1; defs=$2; edit=$3; rtl=$4; d=$B/neg_$name; rm -rf $d; mkdir -p $d
       cp lat_reflex.v $d/
       [ -n "$edit" ] && sed -i.bak "$edit" $d/lat_reflex.v
       if [ -n "$edit" ] && cmp -s lat_reflex.v $d/lat_reflex.v; then echo "!! $name: edit did not apply"; exit 1; fi
       chip=$PWD/$B/tt_r.v
       if [ -n "$rtl" ]; then
         mkdir -p $d/src; cp ../src/*.v $d/src/
         sed -i.bak "$rtl" $d/src/pe_core.v
         cmp -s ../src/pe_core.v $d/src/pe_core.v && { echo "!! $name: RTL edit did not apply"; exit 1; }
         build_chip $PWD/$d/src $PWD/$d/tt_r.v; chip=$PWD/$d/tt_r.v
       fi
       smt neg_$name "-DLR_NOINV $defs" $chip $d
       t0=$(date +%s)
       if yosys-smtbmc -s "$SOLVER" -t ${NEG_DEPTH:-30} --presat $B/neg_$name.smt2 > $d/bmc.log 2>&1; then
         echo "!! $name: no counterexample (the check must fail)"; exit 1
       elif grep -q "Assert failed" $d/bmc.log; then
         echo "ok $name: counterexample, as it must ($(tr '\r' '\n' < $d/bmc.log | grep -o 'Checking assertions in step [0-9]*' | tail -1), $(( $(date +%s) - t0 )) s)"
       else
         tail -20 $d/bmc.log; echo "!! $name: did not run"; exit 1
       fi
     }
     # an IMEM write to engine 0 is allowed in variant A (the edge moves +1)
     neg imem "" 's/if (!bus_addr_i\[6\]) assume (!a_imem_sel\[0\]);/;/' ""
     # a CTRL write may clear EN0 (with STEP0 set: single-stepping)
     neg step0 "" 's/assume (bus_wdata_i\[0\] \&\& !bus_wdata_i\[2\]/assume (bus_wdata_i[6] \&\& !bus_wdata_i[2]/' ""
     # a third synchroniser flip-flop in the RTL (the edge moves to k+4)
     neg sync3 "" "" 's/^  wire \[15:0\] pin_in = loopback ? {pin_out\[15:8\], lb_low} : sync2;/  reg [15:0] sync3; always @(posedge clk) sync3 <= sync2;\
  wire [15:0] pin_in = loopback ? {pin_out[15:8], lb_low} : sync3;/'
     # engine 1 may write OUT (the footprint assumption is needed)
     neg foot "" 's/assume (!a_fe1\[OUT\] \&\& /assume (/' ""
     ;;
esac; done
echo "Reflex theorem: $ONLY done."
