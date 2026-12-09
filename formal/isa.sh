#!/bin/sh
# ISA conformance of one engine (formal/isa_check.v, spec formal/isa_spec.v):
# BMC from reset, then k-induction (unbounded), then the checks that must
# fail (each mutates the spec or a copy of the RTL; each must give a
# counterexample). Yosys + yosys-smtbmc, no SymbiYosys needed.
# Usage: formal/isa.sh [solver]   ISA_ONLY="prove cover neg" selects parts.
set -e
cd "$(dirname "$0")"
SOLVER=${1:-yices}
DEPTH=${ISA_DEPTH:-2}
NEGDEPTH=${ISA_NEGDEPTH:-10}
ONLY=${ISA_ONLY:-"prove cover neg doc"}
B=build/isa
mkdir -p $B

EXP="x y isr osr crc crc_x time_cnt to_cnt prog pinmap pincfg shiftcfg timeout crcpoly
     crcpoly_x clkdiv trap isr_cnt osr_cnt delay edge_sel pc page wake annul stalled
     timed_out rx_ovf armed edge_lvl tick rx_push tx_pop rx_data tx_head tx_count rx_count"

# $1 output, $2 RTL directory, $3 spec defines
build() {
  yosys -q -p "read_verilog -formal -DFORMAL $2/pe_fifo.v $2/pe_engine.v
    hierarchy -top pe_engine; proc; cd pe_engine; expose $(echo $EXP); cd ..
    read_verilog -formal $3 isa_spec.v isa_check.v
    prep -top isa_check; async2sync; dffunmap; write_smt2 -wires $1"
}

t0=$(date +%s)
if echo "$ONLY" | grep -q prove; then
  build $B/isa.smt2 ../src ""
  echo "== ISA conformance: BMC depth $DEPTH from reset"
  yosys-smtbmc -s "$SOLVER" -t "$DEPTH" --presat $B/isa.smt2 > $B/bmc.log || { tail -30 $B/bmc.log; exit 1; }
  tail -1 $B/bmc.log
  echo "== ISA conformance: k-induction depth $DEPTH"
  yosys-smtbmc -s "$SOLVER" -i -t "$DEPTH" --presat $B/isa.smt2 > $B/ind.log || { tail -30 $B/ind.log; exit 1; }
  tail -1 $B/ind.log
  echo "   ($(( $(date +%s) - t0 )) s)"
fi

if echo "$ONLY" | grep -q cover; then
  build $B/cover.smt2 ../src "-DISA_COVER"
  echo "== covers (each must be reached)"
  yosys-smtbmc -s "$SOLVER" -c -t 12 $B/cover.smt2 > $B/cover.log || { tail -30 $B/cover.log; exit 1; }
  grep "Reached cover" $B/cover.log | sed "s/.*isa_check.v:/   reached isa_check.v:/"; tail -1 $B/cover.log
fi

if echo "$ONLY" | grep -q neg; then
  fail=0
  # spec mutations: each is a wrong reading of docs/isa.md
  for m in XDEC WAKE IN WRAP PAGE DELAY SIDE DIFF CRC; do
    build $B/neg_$m.smt2 ../src "-DSPEC_MUT_$m"
    if yosys-smtbmc -s "$SOLVER" -t "$NEGDEPTH" $B/neg_$m.smt2 > $B/neg_$m.log 2>&1; then
      echo "!! spec mutation $m was NOT caught"; fail=1
    else echo "ok spec mutation $m caught: $(grep -m1 'Assert failed' $B/neg_$m.log | sed 's/.*Assert failed in //')"; fi
  done
  # RTL mutations, on a copy of src (src itself is never edited)
  i=0
  while IFS='|' read -r name from to; do
    [ -z "$name" ] && continue
    d=$B/rtl_$name; mkdir -p $d; cp ../src/pe_fifo.v $d/
    sed "s/$from/$to/" ../src/pe_engine.v > $d/pe_engine.v
    if cmp -s $d/pe_engine.v ../src/pe_engine.v; then echo "!! RTL mutation $name did not apply"; fail=1; continue; fi
    build $d/m.smt2 $d ""
    if yosys-smtbmc -s "$SOLVER" -t "$NEGDEPTH" $d/m.smt2 > $d/m.log 2>&1; then
      echo "!! RTL mutation $name was NOT caught"; fail=1
    else echo "ok RTL mutation $name caught"; fi
  done <<'MUTS'
jmp_ydec|if (instr\[7:5\] == 3'd4) y_n = y - 16'd1;|if (instr[7:5] == 3'd4 \&\& cond) y_n = y - 16'd1;
in_count|if (cnt_sum > 6'd16) cnt_sum = 6'd16;|if (cnt_sum > 6'd15) cnt_sum = 6'd15;
pull_x|osr_n = x;|osr_n = y;
skip_cond|3'd6: skip = cc_true;|3'd6: skip = cc_raw;
late_side|wire \[15:0\] late = mov_mask & ~side_out|wire [15:0] late = mov_mask
trap_page|          page_n = 4'd0;|          page_n = page;
MUTS
  [ $fail = 0 ] || { echo "a check that must fail passed"; exit 1; }
fi

# docs/isa.md 2.4 says OUT from an empty OSR (count 16) gives zeros. Checked
# here as "count 16 implies OSR = 0"; expected to FAIL (counterexample: a
# host flips SHIFT.OUT_RIGHT between two OUTs of one word).
if echo "$ONLY" | grep -q doc; then
  build $B/doc.smt2 ../src "-DISA_DOCCLAIM"
  if yosys-smtbmc -s "$SOLVER" -t 12 $B/doc.smt2 > $B/doc.log 2>&1; then
    echo "doc claim 2.4 (count 16 => OSR 0): holds to depth 12"
  else echo "doc claim 2.4 (count 16 => OSR 0): FALSE, counterexample in $B/doc.log"; fi
fi
echo "ISA conformance: done ($(( $(date +%s) - t0 )) s)"
