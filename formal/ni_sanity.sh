#!/bin/sh
# Check that the non-interference proofs are not vacuous: drop each
# assumption that matters, and the solver must find a counterexample.
# Each line is: name, defines, sed edit applied to ni_timing.v.
# Usage: formal/ni_sanity.sh [solver]   (run formal/ni_run.sh first)
cd "$(dirname "$0")"
SOLVER=${1:-yices}
fail=0

expect_cex() {
  name=$1; defs=$2; edit=$3
  sed "$edit" ni_timing.v > build/ni_$name.v
  if cmp -s ni_timing.v build/ni_$name.v; then echo "!! $name: edit did not apply"; fail=1; return; fi
  yosys -q -p "read_verilog build/pe_engine_x.v; read_verilog -formal $defs build/ni_$name.v; prep -top ni_timing; async2sync; dffunmap; write_smt2 -wires build/ni_$name.smt2" || { fail=1; return; }
  if yosys-smtbmc -s "$SOLVER" -t 12 --presat build/ni_$name.smt2 > build/ni_$name.log; then
    echo "!! $name: no counterexample (the proof would be vacuous)"; fail=1
  elif grep -q "Assert failed" build/ni_$name.log; then
    echo "ok $name: counterexample found, as it should be"
  else
    echo "!! $name: solver did not produce an assertion counterexample"; fail=1
  fi
}

# Theorem 1 without "the same decision to wait": a WAIT on a pin that
# differs moves everything after it
expect_cex t1_no_done   ""              's/assume (done_a == done_b);/;/'
# ...without "the same decision to jump"
expect_cex t1_no_jump   ""              's/assume (jump_a == jump_b);/;/'
# Theorem 2 with WAIT allowed
expect_cex t2_wait      "-DNI_STRAIGHT" 's/assume (op != 3.d1);/;/'
# ...with a conditional JMP allowed (jmp x--, jmp pin, ...)
expect_cex t2_condjmp   "-DNI_STRAIGHT" 's/assume (iq_a\[7:5\] == 3.d0 \&\& !prev_skip)/assume (!prev_skip)/'
# ...with a JMP straight after a SKIP allowed
expect_cex t2_skipjmp   "-DNI_STRAIGHT" 's/assume (iq_a\[7:5\] == 3.d0 \&\& !prev_skip)/assume (iq_a[7:5] == 3'"'"'d0)/'
# ...with blocking PULL allowed (it waits on the FIFO level)
expect_cex t2_block     "-DNI_STRAIGHT" 's/if (op == 3.d4) assume (!iq_a\[5\]);/;/'
# ...with autopull allowed
expect_cex t2_autopull  "-DNI_STRAIGHT" 's/assume (!sc_a\[2\] \&\& !sc_a\[3\]);/assume (!sc_a[2]);/'
# ...with MOV PC allowed (a computed jump)
expect_cex t2_movpc     "-DNI_STRAIGHT" 's/if (op == 3.d5) assume (iq_a\[7:5\] != 3.d5);/;/'
# v5: freezes (host writes to the instruction SRAM) that differ between the
# two runs move the timing
expect_cex v5_freeze    ""              's/assume (freeze_a == freeze_b);/;/'
# v5 1b: jump targets (which carry the armed page) that differ
expect_cex v5_page_tgt  ""              's/if (jump_a) assume (ja_a == ja_b);/;/'
# ...with a PAGE straight after a SKIP allowed (the skip decides the page)
expect_cex v5_skippage  "-DNI_STRAIGHT" 's/if (op == 3.d7 \&\& iq_a\[7:5\] == 3.d7) assume (!prev_skip);/;/'
# v5 stage 3: ...with mput/mget allowed (the MAC's busy time differs)
expect_cex v5_mac       "-DNI_STRAIGHT" 's/if (op == 3.d4) assume (!iq_a\[4\]);/;/'
# A claim that is false must fail: TIME does not stay 0
expect_cex false_claim  ""              's/assert (tm_a == tm_b);/assert (tm_a == 16'"'"'h0);/'

# v5: one mutation per stage, planted in the engine RTL, that the engine's
# own properties (formal/run.sh) must catch
expect_rtl_cex() {
  name=$1; edit=$2; mod=${3:-pe_engine}; extra=${4:-../src/pe_fifo.v}
  sed "$edit" ../src/$mod.v > build/${mod}_$name.v
  if cmp -s ../src/$mod.v build/${mod}_$name.v; then echo "!! $name: edit did not apply"; fail=1; return; fi
  rm -f build/${mod}_$name.smt2
  yosys -q -p "read_verilog -formal -DFORMAL $extra build/${mod}_$name.v; prep -top $mod; async2sync; dffunmap; write_smt2 -wires build/${mod}_$name.smt2" 2>/dev/null
  # v5-speed: a mutant that does not build proves nothing
  if [ ! -s build/${mod}_$name.smt2 ]; then echo "!! $name: mutant did not build"; fail=1; return; fi
  depth=6
  # Retain the old six-clock search after the engine's reset vector/execute fills.
  [ "$mod" = pe_engine ] && depth=9
  if yosys-smtbmc -s "$SOLVER" -t "$depth" --presat build/${mod}_$name.smt2 > build/${mod}_$name.log; then
    echo "!! $name: no counterexample (the property would be vacuous)"; fail=1
  elif grep -q "Assert failed" build/${mod}_$name.log; then
    echo "ok $name: counterexample found, as it should be"
  else
    echo "!! $name: solver did not produce an assertion counterexample"; fail=1
  fi
}
# Stage 2: the write-1 clear wins over a new event again (the v4 race)
expect_rtl_cex s2_race    's/) | ev_timed_out;/) | (ev_timed_out \&\& !(hw[R_STATUS] \&\& wdata[12]));/'
# ...and the hidden half H leaks into V with CRC32 = 0 (not v4's CRC)
expect_rtl_cex s2_crc16   's/{c\[14:0\], w32 \& h\[15\]}/{c[14:0], h[15]}/'
# Stage 5 (pe_line): the write-1 clear of LINESTAT beats a new event
expect_rtl_cex s5_race 's/stat <= (stat \& ~/stat <= ((stat | {ev_se0, ev_viol, ev_serr}) \& ~/; s/^              | {ev_se0, ev_viol, ev_serr};/;/' pe_line ""
# ...and RX_CLK toggles on an edge, not only on a sample
expect_rtl_cex s5_clk  's/wire deliver = en \&\& sample/wire deliver = en \&\& (sample || edg)/' pe_line ""

[ $fail = 0 ] && echo "Sanity: every assumption is needed and the proofs are not vacuous."
exit $fail
