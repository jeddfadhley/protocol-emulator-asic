#!/usr/bin/env bash
# Check that the pad-level proofs are not vacuous (see formal/ni_pad.v):
# weaken one assumption, or break one piece of the harness, and the solver
# must find a counterexample (a failed assertion, by BMC from reset).
# Each line: name, mode, file, sed edit(s).
# Usage: formal/ni_pad_sanity.sh [solver]   (run formal/ni_pad.sh first)
#   NI_PAD_ONLY="P H C foot pins uart" selects groups (default: all).
#   NI_JOBS=n runs n checks at once (default 8).
# Modes: P and C, the two-chip miter one step per clock (the timing state
# and Opp are compared); H, the two-chip miter with both clock edges (the
# pads themselves are compared); foot and pins, the one-chip lemmas; uart.
# P, C and H add NI_FOCUS (engines 1 and 2 off, no host reads) to keep the
# search short: a counterexample found under more assumptions is still one.
# v5 stage 4: P2 and H2 are P and H with NI_FOCUS2 (engine 2 alone, engines
# 0 and 1 off), for the mutations that need the third engine to run.
cd "$(dirname "$0")"
SOLVER=${1:-yices}
ONLY=${NI_PAD_ONLY:-"P H C P2 H2 foot pins uart"}
JOBS=${NI_JOBS:-8}
NAMES=""
mkdir -p build/mut

expect_cex() {
  name=$1; mode=$2; file=$3; shift 3
  case " $ONLY " in *" $mode "*) ;; *) return ;; esac
  NAMES="$NAMES $name"
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do sleep 1; done
  check "$name" "$mode" "$file" "$@" > build/mut/$name.res 2>&1 &
}

check() {
  name=$1; mode=$2; file=$3; shift 3
  m=build/mut/$name; rm -rf $m; mkdir -p $m
  sed "$@" "$file" > "$m/$file"
  if cmp -s "$file" "$m/$file"; then echo "!! $name: edit did not apply"; return; fi
  for f in ni_pad_lib.v ni_pad_chip.vh ni_pad.v ni_uart.v ni_pins.v; do [ -f $m/$f ] || cp $f $m/$f; done
  cp build/uart_tx.vh $m/ 2>/dev/null
  # Yosys looks for an `include in the working directory first: run it in
  # $m, so the mutated copy is the one read
  d=tt_x; sync="async2sync; dffunmap"
  # Keep the original witness horizon after the three reset fetch fills.
  # A half-clock model needs two solver steps for each added clock.
  case $mode in
    foot) defs="-DNI_FOOT";                   top=ni_pad;  h=ni_pad.v;  flow=$sync; t=1 ;;
    pins) defs="-DNI_HALF";                   top=ni_pins; h=ni_pins.v; flow="clk2fflogic"; t=12; d=tt_pins ;;
    P)    defs="-DNI_FOCUS";                  top=ni_pad;  h=ni_pad.v;  flow=$sync; t=13 ;;
    H)    defs="-DNI_FOCUS -DNI_HALF -DNI_XH"; top=ni_pad; h=ni_pad.v;  flow=$sync; t=20; d=tt_xh ;;
    P2)   defs="-DNI_FOCUS2";                 top=ni_pad;  h=ni_pad.v;  flow=$sync; t=13 ;;
    H2)   defs="-DNI_FOCUS2 -DNI_HALF -DNI_XH"; top=ni_pad; h=ni_pad.v; flow=$sync; t=20; d=tt_xh ;;
    C)    defs="-DNI_FOCUS -DNI_CT";          top=ni_pad;  h=ni_pad.v;  flow=$sync; t=13 ;;
    uart) defs="";                            top=ni_uart; h=ni_uart.v; flow=$sync; t=20 ;;
  esac
  (cd $m && yosys -q -p "read_verilog -formal ../../$d.v; read_verilog -formal $defs ni_pad_lib.v $h; prep -top $top; $flow; write_smt2 -wires check.smt2" > yosys.log 2>&1)
  [ -s $m/check.smt2 ] || { echo "!! $name: yosys failed (see $m/yosys.log)"; return; }
  t0=$(date +%s)
  if yosys-smtbmc -s "$SOLVER" -t $t --presat $m/check.smt2 > $m/bmc.log 2>&1; then
    echo "!! $name: no counterexample in $t steps (the proof would be vacuous)"
  elif grep -q "Assert failed" $m/bmc.log; then
    echo "ok $name: counterexample found, as it should be ($(tr '\r' '\n' < $m/bmc.log | grep -o 'Assert failed in [a-z_]*' | head -1 | cut -d' ' -f4), step $(tr '\r' '\n' < $m/bmc.log | grep -o 'Checking assertions in step [0-9]*' | tail -1 | grep -o '[0-9]*$'), $(( $(date +%s) - t0 )) s)"
  else
    echo "!! $name: the check did not run (see $m/)"
  fi
}

# ---- theorem P: each decision input is needed, and each is read exactly
# when the ISA reads it (a gate that is one tick too narrow fails)
expect_cex p_no_cfg      P ni_pad.v     -e 's/if (cfg_w) assume (wdata_a == wdata_b);/;/'
expect_cex p_no_cancel   P ni_pad_lib.v -e 's/dec\[31\] = cancel;/;/' -e 's/if (!cancel) begin/begin/'
expect_cex p_no_jmp      P ni_pad_lib.v -e 's/if (is_jmp) dec\[0\] = jc;/;/'
expect_cex p_no_wait     P ni_pad_lib.v -e 's/dec\[1\] = own;/;/'
expect_cex p_no_wake     P ni_pad_lib.v -e 's/if (wake\[5\] \&\& !own_done) dec\[2\] = cond5(wake\[3:0\]);/;/'
expect_cex p_wake_gate   P ni_pad_lib.v -e 's/if (wake\[5\] \&\& !own_done) dec\[2\]/if (wake[5] \&\& own_done) dec[2]/'
expect_cex p_no_rxfull   P ni_pad_lib.v -e 's/if (reads_rx) dec\[3\] = rx_full;/;/'
expect_cex p_no_txempty  P ni_pad_lib.v -e 's/if (reads_tx) dec\[4\] = tx_empty;/;/'
expect_cex p_rx_gate     P ni_pad_lib.v -e 's/|| (is_ain \&\& push_th_ok);/|| (is_ain \&\& !push_th_ok);/'
expect_cex p_no_target   P ni_pad_lib.v -e 's/dec\[12:7\] = tgt;/;/'
# the ISA cancellation the harness keeps is checked against the RTL: a
# shadow that forgets "a cancelled SKIP cancels nothing" must fail
expect_cex p_bad_shadow  P ni_pad_chip.vh -e 's/<= C``_skip``E \&\& !C``_cn``E \&\& C``_sc``E;/<= C``_skip``E \&\& C``_sc``E;/'
expect_cex p_false       P ni_pad.v     -e "s/assert (a_opp_pos == b_opp_pos);/assert (a_opp_pos == 16'h0);/"

# ---- at the pads (both edges): each piece of Opp is needed
expect_cex h_no_late     H ni_pad_lib.v -e 's/if (instr\[4:3\] == 2.d3) il = iv;/;/'
expect_cex h_no_diff     H ni_pad_lib.v -e 's/if (diff \&\& (fe \& mb) != 16.h0) fe = fe | mm;/;/'
expect_cex h_no_side     H ni_pad_lib.v -e "s/sm = rotl(nmask({3'd0, side_count}), side_base);/sm = 16'h0;/"
expect_cex h_no_sidedir  H ni_pad_lib.v -e 's/fo = io | sm;/fo = io;/'
expect_cex h_no_host     H ni_pad_chip.vh -e 's/| {16{C``_hval || !rst_n}};/| {16{!rst_n}};/'
# a DIFF mirror does NOT always replace the early write to OUT_BASE + 1:
# a SKIP that cancels the mirrored write leaves the side-set write early
expect_cex h_diff_replaces H ni_pad_lib.v -e "s/if (diff \&\& (fl \& mb) != 16.h0) fl = fl | mm;/if (diff \&\& (fl \& mb) != 16'h0) begin fl = fl | mm; fe = fe \& ~mm; end/"
# late is really late: a claim that no pad moves after a falling edge fails
expect_cex h_never_late  H ni_pad_chip.vh -e "s/assert (((chg_a | chg_b) \& ~opp_neg_q\[14:0\]) == 15'h0);/assert ((chg_a | chg_b) == 15'h0);/"
# and it is the pads that are compared: chip b's pads count too
# and both chips' pads are compared: give chip b its own PINMAP (and drop
# the engine-level assertions that would see that) and its pads must leave
# Opp
expect_cex h_b_pads      H ni_pad.v -e 's/if (cfg_w) assume (wdata_a == wdata_b);/if (cfg_w \&\& bus_addr != 7'"'"'h42) assume (wdata_a == wdata_b);/' \
                                    -e 's/assert (a_e``E``_pinmap == b_e``E``_pinmap \&\& a_e``E``_pincfg == b_e``E``_pincfg);/;/' \
                                    -e 's/assert (a_opp_pos == b_opp_pos);/;/' -e 's/assert (a_opp_neg == b_opp_neg);/;/' \
                                    -e 's/assert (a_opp_oe == b_opp_oe);/;/'

# ---- theorem C: each rule of the program class is needed
expect_cex c_condjmp     C ni_pad.v -e 's/assume (!a_cj0 \&\& !a_pcw0);/assume (!a_pcw0);/'
expect_cex c_pcwrite     C ni_pad.v -e 's/assume (!a_cj0 \&\& !a_pcw0);/assume (!a_cj0);/'
expect_cex c_skip_ctl    C ni_pad.v -e 's/if (a_ctl0) assume (!ps0);/;/' -e 's/if (a_cn0 || b_cn0) assert (ps0);/;/'
expect_cex c_skip_shift  C ni_pad.v -e 's/if (a_shop0) assume (!ps0);/;/'
expect_cex c_reg_wake    C ni_pad.v -e 's/assume (a_envw0);/;/' \
                                    -e 's/if (a_e0_wake\[5\]) assert (a_e0_wake.*$/;/'
expect_cex c_no_env      C ni_pad.v -e 's/assume (a_env0 == b_env0);/;/'

# ---- the one-chip lemmas: the footprint is not loose ...
expect_cex f_no_late     foot ni_pad_lib.v -e 's/if (instr\[4:3\] == 2.d3) il = iv;/;/'
expect_cex f_no_diff     foot ni_pad_lib.v -e 's/if (diff \&\& (fe \& mb) != 16.h0) fe = fe | mm;/;/'
expect_cex f_no_side     foot ni_pad_lib.v -e "s/sm = rotl(nmask({3'd0, side_count}), side_base);/sm = 16'h0;/"
expect_cex f_no_sidedir  foot ni_pad_lib.v -e 's/fo = io | sm;/fo = io;/'
# ... and the pin path: each kind of write is needed (engine 1 too)
expect_cex n_no_e1       pins ni_pins.v -e 's/(om0 \& ~lv0) | (om1 \& ~lv1)/(om0 \& ~lv0)/'
expect_cex n_no_host     pins ni_pins.v -e 's/{16{hval || !rst_n}}/{16{!rst_n}}/'
expect_cex n_no_oe1      pins ni_pins.v -e 's/w_oe    = em0 | em1/w_oe    = em0/'
expect_cex n_late_early  pins ni_pins.v -e 's/(om0 \& ~lv0) | (om1 \& ~lv1) | (om2 \& ~lv2)/om0 | om1 | om2/' \
                                       -e "s/? ((om0 \& lv0) | (om1 \& lv1) | (om2 \& lv2)) : 16'h0/? 16'h0 : 16'h0/"
# v5 stage 4: engine 2's writes reach the pads too, early, late and enables
expect_cex n_no_e2       pins ni_pins.v -e 's/ | (om2 \& ~lv2) | {16{hval/ | {16{hval/'
expect_cex n_no_e2_late  pins ni_pins.v -e 's/ | (om2 \& lv2)) : 16.h0/) : 16'"'"'h0/'
expect_cex n_no_oe2      pins ni_pins.v -e 's/w_oe    = em0 | em1 | em2/w_oe    = em0 | em1/'

# ---- v5: the configuration that moves timing, and the third engine
# IMEM_SEL decides which engines a program write freezes for a clock
expect_cex p_no_imem_sel P ni_pad.v -e 's/ || bus_addr == 7.h78 ||$/ || bus_addr == 7'"'"'h78 || 1'"'"'b0 ||/' \
                                    -e 's/^                          bus_addr == 7.h70 ||$/                          1'"'"'b0 ||/'
# BANK decides whether a block write configures engine 0 or engine 2
expect_cex p_no_bank     P ni_pad.v -e 's/ || bus_addr == 7.h78 ||$/ ||/'
# CTRL2 holds engine 2's enable and pulses
expect_cex p_no_ctrl2    P2 ni_pad.v -e 's/bus_addr == 7.h60 || bus_addr == 7.h79 ||/bus_addr == 7'"'"'h60 ||/'
# PAGE is a control decision: a SKIP that cancels it in one chip only
# moves the next jump
expect_cex p_no_page     P ni_pad_lib.v -e 's/is_wake ||$/is_wake;/' -e 's/^               is_page;$//'
# engine 2's decisions are needed (P), and its footprint is in Opp (H)
expect_cex p2_no_dec     P2 ni_pad.v -e 's/assume (a_dec2 == b_dec2);/;/'
expect_cex h2_no_e2      H2 ni_pad_chip.vh -e 's/C``_fe1 | C``_fe2 |/C``_fe1 |/'

# v5 stage 3: an mput/mget's wait on the MAC is a decision (P), and
# theorem C's programs need the rule that leaves them out
expect_cex p_no_mac      P ni_pad_lib.v -e 's/if (is_mac) dec\[5\] = cop_ready;/;/'
expect_cex c_mac         C ni_pad.v -e 's/if (a_e0_iq\[15:13\] == 3.d4) assume (!a_e0_iq\[4\]);/;/'

# v5 stage 5: an engine decides on its own view of the pins (pins 12-14
# from its line decoder), not the chip's
expect_cex p_line_view   P ni_pad_chip.vh -e 's/.pin_in(C``_e``E``_pin_in), \\$/.pin_in(C``_pin_in), \\/'
# v5 stage 2: with SHIFT.CRC_FCS, MOV PC from CRC jumps by bitrev16(~CRC)
expect_cex p_crc_fcs     P ni_pad_lib.v -e 's/v = shiftcfg\[15\] ? bitrev(~crc) : crc;/v = crc;/'

# ---- uart_tx: the claim really compares timing: a start bit seven ticks
# shorter in chip b must be caught. (That the byte itself changes the line
# is proven bit by bit in formal/prog/uart_tx_spec.v.)
expect_cex u_short_start uart ni_uart.v -e "s/rom(fq_b), 16'h0000, 16'h0000, xf_b)/(rom(fq_b) == 16'he700 ? 16'he000 : rom(fq_b)), 16'h0000, 16'h0000, xf_b)/"

wait
res=$(for n in $NAMES; do cat build/mut/$n.res; done)
echo "$res"
if echo "$res" | grep -q '^!!'; then exit 1; fi
echo "Pad sanity: every assumption and every piece of the opportunity is needed."
