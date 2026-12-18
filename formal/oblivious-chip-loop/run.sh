#!/bin/sh
# Theorem T at chip level with the pad loop (step B3,
# formal/oblivious-chip-loop/ni_chip.v): two checks of the same harness, each
# BMC from reset, then k-induction, then the covers. As step B2's run.sh.
#   clock  one solver step per clock (build/tt_c.v, no rewrite): everything
#          but the pad claim ([S:CORE], [S:SYNC], [S:LB], [S:LOOP], [S:LINE],
#          [S:E0..2])
#   half   one solver step per half clock (build/tt_ch.v, NI_HALF): all of
#          the above plus the claim at the pads ([S:PINS], [S:PAD])
# yosys-smtbmc and Yices, as formal/oblivious-all/run.sh.
# Usage: formal/oblivious-chip-loop/run.sh [solver]
#   DEPTH_CLK   BMC and induction depth, clock check (default 4)
#   DEPTH_HALF  BMC and induction depth in half clocks, half check (default 8)
#   EXTRA_BMC   an extra, deeper clock BMC, information only (default none; the
#          counted run uses 6), stopped after EXTRA_MIN minutes (default 120)
#   COVER_CLK, COVER_HALF  cover depths (default 10 and 16)
#   STEP_MIN  time limit per solver step in minutes (default 240; needs
#          `timeout`); a step stopped at the limit is STOPPED, and the verdict is
#          then UNKNOWN unless another step FAILED
#   OUT    directory for logs and result.json (default build/)
set -e
cd "$(dirname "$0")"
SOLVER=${1:-yices}
DEPTH_CLK=${DEPTH_CLK:-4}
DEPTH_HALF=${DEPTH_HALF:-8}
COVER_CLK=${COVER_CLK:-10}
COVER_HALF=${COVER_HALF:-16}
OUT=${OUT:-build}
SRC=../../src
mkdir -p build "$OUT"
./build.sh

smt() {  # name, netlist, defines
  yosys -q -p "read_verilog -formal build/$2.v; read_verilog -formal -I../oblivious-all $3 ni_rule.v ni_chip.v; prep -top ni_chip; async2sync; dffunmap; write_smt2 -wires build/$1.smt2" 2>&1 | grep -v parallel_case || true
  test -s build/$1.smt2
}

now() { python3 -c 'import time; print(f"{time.time():.3f}")'; }
TO=""; command -v timeout > /dev/null && TO="timeout ${STEP_MIN:-240}m"
stopped=0
step() {  # label, smtbmc args, log, optional time limit command
  t0=$(now)
  rc=0; ${4:-$TO} yosys-smtbmc -s "$SOLVER" --presat --noprogress $2 > "$OUT/$3" 2>&1 || rc=$?
  if [ $rc = 0 ]; then r=PASS; elif [ $rc = 124 ]; then r=STOPPED; stopped=1; else r=FAIL; fi
  t1=$(now)
  secs=$(python3 -c "print(round($t1 - $t0, 1))")
  echo "== $1: $r ($secs s) $(grep -a 'Status' "$OUT/$3" | tail -1)"
  echo "{\"check\": \"$1\", \"verdict\": \"$r\", \"seconds\": $secs, \"log\": \"$3\"}," >> "$OUT/steps.jsonl"
  case "$1" in *information*) ;; *) [ $r = FAIL ] && failed=1 ;; esac
  [ $r = PASS ]
}

: > "$OUT/steps.jsonl"
rm -f build/clock.smt2 build/half.smt2 build/clock_cov.smt2 build/half_cov.smt2
smt clock tt_c ""
smt half tt_ch "-DNI_HALF"
smt clock_cov tt_c "-DCOVERS"
smt half_cov tt_ch "-DNI_HALF -DCOVERS"
ok=1
failed=0
step "clock: bmc_depth_$DEPTH_CLK" "-t $DEPTH_CLK build/clock.smt2" clock_bmc.log || ok=0
step "clock: induction_k_$DEPTH_CLK" "-i -t $DEPTH_CLK build/clock.smt2" clock_ind.log || ok=0
step "half: bmc_depth_$DEPTH_HALF" "-t $DEPTH_HALF build/half.smt2" half_bmc.log || ok=0
step "half: induction_k_$DEPTH_HALF" "-i -t $DEPTH_HALF build/half.smt2" half_ind.log || ok=0
# information only: the smallest k that closed in development (clock 2, half 8
# half clocks), and one step either side
for k in 1 2; do
  step "clock: induction_k_$k (information)" "-i -t $k build/clock.smt2" clock_ind_k$k.log || true
done
step "half: induction_k_6 (information)" "-i -t 6 build/half.smt2" half_ind_k6.log || true
step "clock: covers_depth_$COVER_CLK" "-c -t $COVER_CLK build/clock_cov.smt2" clock_cov.log || ok=0
ncc=$(grep -ac 'Reached cover statement' "$OUT/clock_cov.log" || true)
echo "== clock covers reached: $ncc of 10"
[ "$ncc" = 10 ] || ok=0
step "half: covers_depth_$COVER_HALF" "-c -t $COVER_HALF build/half_cov.smt2" half_cov.log || ok=0
nch=$(grep -ac 'Reached cover statement' "$OUT/half_cov.log" || true)
echo "== half covers reached: $nch of 12"
[ "$nch" = 12 ] || ok=0

if [ -n "$EXTRA_BMC" ]; then
  XT=""; command -v timeout > /dev/null && XT="timeout ${EXTRA_MIN:-120}m"
  step "clock: bmc_depth_$EXTRA_BMC (information)" "-t $EXTRA_BMC build/clock.smt2" clock_bmc_extra.log "$XT" || true
fi
if [ $ok = 1 ]; then verdict=PASS; elif [ $failed = 0 ] && [ $stopped = 1 ]; then verdict=UNKNOWN; else verdict=FAIL; fi
sha() { python3 -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$1"; }
{
  echo "{"
  echo "  \"theorem\": \"T (chip level, pad loop)\","
  echo "  \"verdict\": \"$verdict\","
  echo "  \"covers_reached\": {\"clock\": $ncc, \"half\": $nch},"
  echo "  \"yosys\": \"$(yosys -V)\","
  printf '  "sha256": {'
  first=1
  for f in ni_chip.v ni_rule.v ../oblivious-all/rule.vh build.sh run.sh $SRC/project.v $SRC/pe_spi.v $SRC/pe_core.v $SRC/pe_engine.v $SRC/pe_fifo.v $SRC/pe_dma.v $SRC/pe_mac.v $SRC/pe_line.v $SRC/pe_sram.v; do
    [ $first = 1 ] || printf ', '; first=0
    printf '"%s": "%s"' "$f" "$(sha $f)"
  done
  echo "},"
  echo "  \"steps\": ["
  sed '$ s/,$//' "$OUT/steps.jsonl"
  echo "  ]"
  echo "}"
} > "$OUT/result.json"
echo "Theorem T (chip level, pad loop): $verdict"
[ $verdict = PASS ]
