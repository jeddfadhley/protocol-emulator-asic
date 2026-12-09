#!/bin/sh
# v5 stage 3: the MAC's constant-time theorem (formal/mac_ct.v), unbounded
# by k-induction, and its sanity mutations (each must give a counterexample).
# Usage: formal/mac_run.sh [solver]
set -e
cd "$(dirname "$0")"
. ./counterexample.sh
SOLVER=${1:-yices}
DEPTH=${DEPTH:-12}
SRC=../src
mkdir -p build

# the sequencer's state, lifted to ports without touching the RTL
SIGS="cmd ph tl cnt slot ab bb rv rtag mv pv pa pb pw cfg"
SEL=$(for s in $SIGS; do printf ' pe_mac/%s' "$s"; done)
lift() {  # $1: source file -> build/pe_mac_x.v
  yosys -q -p "read_verilog $1; hierarchy -top pe_mac; proc; flatten; expose$SEL; rename pe_mac pe_mac_x; write_verilog -noattr build/pe_mac_x.v"
}
prove() {  # $1 name, $2 miter source; returns the solver's status
  yosys -q -p "read_verilog build/pe_mac_x.v; read_verilog -formal $2; prep -top mac_ct; async2sync; dffunmap; write_smt2 -wires build/$1.smt2" || return 2
  yosys-smtbmc -s "$SOLVER" -t "$DEPTH" --presat build/$1.smt2 > build/$1.bmc.log || return 1
  yosys-smtbmc -s "$SOLVER" -i -t "$DEPTH" --presat build/$1.smt2 > build/$1.ind.log || return 1
}

lift $SRC/pe_mac.v
echo "== mac_ct: BMC + k-induction depth $DEPTH"
prove mac_ct mac_ct.v || { tail -20 build/mac_ct.bmc.log build/mac_ct.ind.log; exit 1; }
tail -1 build/mac_ct.ind.log

# Sanity: the theorem is not vacuous. Each mutation lets data reach the
# sequencer or drops an assumption; the solver must find a counterexample.
fail=0
expect_cex() {  # name, file (rtl|miter), sed edit
  name=$1; which=$2; edit=$3
  if [ "$which" = rtl ]; then
    sed "$edit" $SRC/pe_mac.v > build/mac_$name.v
    cmp -s $SRC/pe_mac.v build/mac_$name.v && { echo "!! $name: edit did not apply"; fail=1; return; }
    lift build/mac_$name.v; miter=mac_ct.v
  else
    sed "$edit" mac_ct.v > build/mac_$name.v
    cmp -s mac_ct.v build/mac_$name.v && { echo "!! $name: edit did not apply"; fail=1; return; }
    lift $SRC/pe_mac.v; miter=build/mac_$name.v
  fi
  yosys -q -p "read_verilog build/pe_mac_x.v; read_verilog -formal $miter; prep -top mac_ct; async2sync; dffunmap; write_smt2 -wires build/mac_$name.smt2"
  if yosys-smtbmc -s "$SOLVER" -t 12 --presat build/mac_$name.smt2 > build/mac_$name.log; then
    echo "!! $name: no counterexample (the proof would be vacuous)"; fail=1
  elif found_counterexample "$?" "build/mac_$name.log" && grep -aq 'Assert failed in mac_ct:' build/mac_$name.log; then
    echo "ok $name: counterexample found, as it should be"
  else
    tail -20 build/mac_$name.log
    echo "!! $name: solver exited without a MAC assertion failure (see build/mac_$name.log)"; fail=1
  fi
}
# a RUN whose length is data
expect_cex run_len_data miter 's/ || cmd_idx == 4.d5 || / || /'
# INC that skips the write when the word is saturated (a data-dependent access)
expect_cex inc_skip rtl 's/P_GAP: ph <= P_REQ;/P_GAP: ph <= (ram_rdata == 16'"'"'hFFFF) ? P_IDLE : P_REQ;/'
# a multiply that finishes early on a zero operand
expect_cex mul_zero rtl 's/tl   <= 2.d2;/tl   <= (cmd_data == 16'"'"'d0) ? 2'"'"'d1 : 2'"'"'d2;/'
# A8 packing that skips the redundant read (reads only when a new word is needed)
expect_cex skip_read rtl 's/assign ram_req   = ph == P_REQ;/assign ram_req   = ph == P_REQ \&\& !(cmd == C_RUN \&\& !slot \&\& ab \&\& tmp[0]);/'
# a GIVE whose target engine is data
expect_cex give_data miter 's/ || cmd_idx == 4.d13;/;/'
# a command accepted while busy
expect_cex busy_cmd miter 's/if (busy_a) assume (!cmd_we);/;/'
lift $SRC/pe_mac.v
[ $fail = 0 ] && echo "MAC constant time: proved, and every sanity mutation is caught."
exit $fail
