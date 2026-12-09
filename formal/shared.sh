#!/bin/sh
# The shared units of pe_core (formal/shared_check.v, spec formal/shared_spec.v):
# pin and flag arbitration, engine control, the host port and register map,
# packet RAM + DMA, and the MAC's port gating, with the engines', the MAC's
# and the line decoders' outputs cut free. BMC from reset, k-induction,
# covers, then spec and RTL mutations that must fail.
# Usage: formal/shared.sh [solver]   SH_ONLY="prove cover neg" selects parts.
set -e
cd "$(dirname "$0")"
SOLVER=${1:-yices}
DEPTH=${SH_DEPTH:-3}
NEGDEPTH=${SH_NEGDEPTH:-8}
ONLY=${SH_ONLY:-"prove cover neg"}
B=build/shared
mkdir -p $B

# cut: pe_core nets whose drivers (engines, MAC, line decoders) are removed
CUT="om0 ov0 lv0 em0 ev0 om1 ov1 lv1 em1 ev1 om2 ov2 lv2 em2 ev2 fs0 fc0 fs1 fc1 fs2 fc2
     txl0 txl1 txl2 rxl0 rxl1 rxl2 rxw0 rxw1 rxw2 rdata0 rdata1 rdata2 pc0 pc1 pc2
     fetch0 fetch1 fetch2 cwe0 cwe1 cwe2 cidx0 cidx1 cidx2 cwd0 cwd1 cwd2
     mac_owner mac_en mac_busy mac_q mac_acc mac_req mac_we mac_addr mac_wd
     lrd0 lrd1 lrd2 len0 len1 len2 lrx0 lrx1 lrx2"
# observed: net:port
OBS="pin_late:c_pin_late flags:c_flags ram_addr:c_ram_addr sync2:c_sync2 sync1:c_sync1 ctrl:c_ctrl ctrl2:c_ctrl2 bank:c_bank imem_sel:c_imem_sel imem_page:c_imem_page
     iwe0:c_iwe0 iwe1:c_iwe1 iwe2:c_iwe2 dpush0:c_dpush0 dpush1:c_dpush1 dpush2:c_dpush2
     dpop0:c_dpop0 dpop1:c_dpop1 dpop2:c_dpop2 u_pram.f_addr:p_fa u_pram.f_word:p_fw iwa:c_iwa
     dmaa0:dmaa0 dmaa1:dmaa1 dmaa2:dmaa2 dmac0:dmac0 dmac1:dmac1 dmac2:dmac2 dma_chs:c_chs
     mac_gnt:c_mac_gnt u_mac.cmd_we:m_cwe u_mac.ctrl_we:m_ctrl_we u_mac.cmd_idx:m_cidx
     u_mac.q_idx:m_qidx u_mac.cmd_data:m_cwd u_mac.ram_rdata:m_rdata"
for e in 0 1 2; do
  for s in en restart step flush freeze sel ext we re rc; do OBS="$OBS u_e$e.$s:e${e}_$s"; done
  OBS="$OBS u_e$e.off:eoff$e u_e$e.hw:ehw$e u_e$e.hwx:ehwx$e u_e$e.hfsel:ehf$e u_e$e.wdata:ewd$e
       u_e$e.pin_in:epin$e u_e$e.dma_wdata:edw$e u_e$e.cop_ready:ecr$e u_e$e.cop_q:ecq$e
       u_e$e.flags:efl$e u_imem$e.addr:ia$e u_imem$e.we:imwe$e u_imem$e.wdata:imwd$e
       u_l$e.wr:lwr$e u_l$e.pin_in:lpin$e"
done
REN=""; EXP=""
for o in $OBS; do [ "${o%%:*}" = "${o##*:}" ] || REN="$REN rename ${o%%:*} ${o##*:};"; EXP="$EXP ${o##*:}"; done

# $1 RTL dir, $2 output, $3 defines for the spec/check. Only pe_sram is read
# with FORMAL (its model: one tracked word per memory, free elsewhere). The
# RTL's own formal blocks are left out, so every check and every assumption
# is in shared_check.v (the cut units' blocks would also constrain the free
# cut nets through state that no longer drives them).
build() {
  yosys -q -p "read_verilog $1/pe_core.v $1/pe_engine.v $1/pe_fifo.v $1/pe_dma.v $1/pe_mac.v $1/pe_line.v
    read_verilog -DFORMAL $1/pe_sram.v
    hierarchy -top pe_core; proc; flatten; cd pe_core
    $REN
    expose -input $(echo $CUT)
    expose $(echo $EXP)
    cd ..; opt_clean; rename pe_core pe_core_x
    read_verilog $1/pe_core.v
    read_verilog -formal $3 shared_spec.v shared_check.v
    hierarchy -top shared_check; proc; flatten; prep -top shared_check; async2sync; dffunmap; write_smt2 -wires $2"
}

t0=$(date +%s)
if echo "$ONLY" | grep -q prove; then
  build ../src $B/sh.smt2 ""
  echo "== shared units: BMC depth $DEPTH from reset"
  yosys-smtbmc -s "$SOLVER" -t "$DEPTH" --presat $B/sh.smt2 > $B/bmc.log || { tail -30 $B/bmc.log; exit 1; }
  tail -1 $B/bmc.log
  echo "== shared units: k-induction depth $DEPTH"
  yosys-smtbmc -s "$SOLVER" -i -t "$DEPTH" --presat $B/sh.smt2 > $B/ind.log || { tail -30 $B/ind.log; exit 1; }
  tail -1 $B/ind.log
  echo "   ($(( $(date +%s) - t0 )) s)"
fi

if echo "$ONLY" | grep -q cover; then
  build ../src $B/cover.smt2 "-DSHARED_COVER"
  echo "== covers (each must be reached)"
  yosys-smtbmc -s "$SOLVER" -c -t 12 $B/cover.smt2 > $B/cover.log || { tail -30 $B/cover.log; exit 1; }
  grep "Reached cover" $B/cover.log | sed "s/.*shared_check.v:/   reached shared_check.v:/"; tail -1 $B/cover.log
fi

if echo "$ONLY" | grep -q neg; then
  fail=0
  for m in PINPRIO FLAGHOST DMAPRIO PRE LAND WIN RAMRD; do
    build ../src $B/neg_$m.smt2 "-DSPEC_MUT_$m"
    if yosys-smtbmc -s "$SOLVER" -t "$NEGDEPTH" $B/neg_$m.smt2 > $B/neg_$m.log 2>&1; then
      echo "!! spec mutation $m was NOT caught"; fail=1
    else echo "ok spec mutation $m caught: $(grep -m1 'Assert failed' $B/neg_$m.log | sed 's/.*Assert failed in //')"; fi
  done
  # RTL mutations, on a copy of src (src itself is never edited)
  while IFS='@' read -r name file from to; do
    [ -z "$name" ] && continue
    d=$B/rtl_$name; mkdir -p $d; cp ../src/*.v $d/
    sed "s/$from/$to/" ../src/$file > $d/$file
    if cmp -s $d/$file ../src/$file; then echo "!! RTL mutation $name did not apply"; fail=1; continue; fi
    build $d $d/m.smt2 ""
    if yosys-smtbmc -s "$SOLVER" -t "$NEGDEPTH" $d/m.smt2 > $d/m.log 2>&1; then
      echo "!! RTL mutation $name was NOT caught"; fail=1
    else echo "ok RTL mutation $name caught: $(grep -m1 'Assert failed' $d/m.log | sed 's/.*Assert failed in //')"; fi
  done <<'MUTS'
pin_prio@pe_core.v@allow1 = host_keep & om1 & ~om2;@allow1 = host_keep \& om1;
flag_order@pe_core.v@fs01 = (fs0 & ~fc1) | fs1;@fs01 = fs0 | fs1;
mac_gnt_pre@pe_core.v@assign mac_gnt = mac_req && !host_ram_we && !host_ram_pre@assign mac_gnt = mac_req \&\& !host_ram_we
ramaddr_load@pe_core.v@(bus_rc && a69)) ram_addr@(bus_re \&\& a69)) ram_addr
sync_one@pe_core.v@sync2   <= sync1;@sync2   <= pins_ext;
loop_float@pe_core.v@lb_low = (pin_out\[7:0\] & pin_oe\[7:0\]) | ~pin_oe\[7:0\];@lb_low = pin_out[7:0];
push2_bank@pe_core.v@host_push2   = hfifo2 && wlo\[15\];@host_push2   = hfifo \&\& wlo[15];
freeze_swap@pe_core.v@freeze <= {iwe2, iwe1, iwe0};@freeze <= {iwe2, iwe0, iwe1};
own_ready@pe_core.v@crdy = ~(own & {3{mac_busy}});@crdy = ~{3{mac_busy}};
dma_room@pe_dma.v@room = push\[g\] ? txl < 3'd3 : txl != 3'd4;@room = txl != 3'd4;
dma_legacy@pe_dma.v@c\[22\] ? {c\[9:7\], c\[6:0\] + 7'd1} : c\[9:0\] + 10'd1@c[9:0] + 10'd1
host_ram_addr@pe_core.v@pram_a  = ram_addr;@pram_a  = ram_addr + 10'd1;
strap_low@pe_core.v@pad_reset = {1'b0, {7{pins_ext\[15\]}}, 8'h00};@pad_reset = 16'h0000;
dma_rxdata@pe_core.v@pram_wd = dma_sel == 2'd0 ? rxw0 : dma_sel == 2'd1 ? rxw1 : rxw2;@pram_wd = dma_sel == 2'd0 ? rxw0 : rxw1;
MUTS
  [ $fail = 0 ] || { echo "a check that must fail passed"; exit 1; }
fi
echo "shared units: done ($(( $(date +%s) - t0 )) s)"
