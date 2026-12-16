#!/bin/sh
# Theorem T, engine level (formal/oblivious-all/ni_taint.v): BMC from reset,
# then k-induction, then the covers. yosys-smtbmc and Yices, as ni_run.sh.
# Usage: formal/oblivious-all/run.sh [solver]
#   DEPTH  BMC and induction depth (default 6, the pre-registered value)
#   EXTRA_BMC  an extra, deeper BMC depth, information only (default none; the counted run uses 12)
#   EXTRA_MIN  its time limit in minutes (default 90; needs `timeout`)
#   OUT    directory for logs and result.json (default build/)
set -e
cd "$(dirname "$0")"
SOLVER=${1:-yices}
DEPTH=${DEPTH:-6}
OUT=${OUT:-build}
SRC=../../src
mkdir -p build "$OUT"

# Lift the engine's internal state to ports without touching the RTL: a Yosys
# write/read round trip of the taped-out source (as formal/ni_run.sh).
SIGS="tick delay done trapped jump jump_addr annul pc page time_cnt to_cnt divcnt div_hit
      stalled clkdiv prog pinmap pincfg shiftcfg timeout trap smask
      x y isr osr crc crc_x crcpoly crcpoly_x isr_cnt osr_cnt wake armed edge_lvl edge_sel
      tx_count rx_count pop_armed"
SEL=$(for s in $SIGS; do printf ' pe_engine/%s' "$s"; done)
yosys -q -p "read_verilog $SRC/pe_fifo.v $SRC/pe_engine.v; hierarchy -top pe_engine; proc; flatten; expose$SEL; rename pe_engine pe_engine_x; write_verilog -noattr build/pe_engine_x.v"

smt() {  # name, defines, harness file
  yosys -q -p "read_verilog build/pe_engine_x.v; read_verilog -formal -I. $2 ${3:-ni_taint.v}; prep -top ni_taint; async2sync; dffunmap; write_smt2 -wires build/$1.smt2" 2>&1 | grep -v parallel_case || true
  test -s build/$1.smt2
}

now() { python3 -c 'import time; print(f"{time.time():.3f}")'; }
step() {  # label, smtbmc args, log, optional command prefix (timeout)
  t0=$(now)
  rc=0; $4 yosys-smtbmc -s "$SOLVER" --presat --noprogress $2 > "$OUT/$3" 2>&1 || rc=$?
  if [ $rc = 0 ]; then r=PASS; elif [ $rc = 124 ]; then r=STOPPED; else r=FAIL; fi
  t1=$(now)
  secs=$(python3 -c "print(round($t1 - $t0, 1))")
  echo "== $1: $r ($secs s) $(grep -a 'Status' "$OUT/$3" | tail -1)"
  echo "{\"check\": \"$1\", \"verdict\": \"$r\", \"seconds\": $secs, \"log\": \"$3\"}," >> "$OUT/steps.jsonl"
  [ $r = PASS ]
}

: > "$OUT/steps.jsonl"
rm -f build/theorem.smt2 build/covers.smt2
smt theorem ""
smt covers "-DCOVERS"
ok=1
step "bmc_depth_$DEPTH" "-t $DEPTH build/theorem.smt2" bmc.log || ok=0
step "induction_k_$DEPTH" "-i -t $DEPTH build/theorem.smt2" ind.log || ok=0
for k in 1 2; do
  step "induction_k_$k (information)" "-i -t $k build/theorem.smt2" ind_k$k.log || true
done
step "covers_depth_8" "-c -t 8 build/covers.smt2" covers.log || ok=0
ncov=$(grep -ac 'Reached cover statement' "$OUT/covers.log" || true)
echo "== covers reached: $ncov of 5"
[ "$ncov" = 5 ] || ok=0
if [ -n "$EXTRA_BMC" ]; then
  # information only, not a pass criterion: a deeper bounded check, stopped
  # after EXTRA_MIN minutes where `timeout` exists (recorded as STOPPED)
  TO=""; command -v timeout > /dev/null && TO="timeout ${EXTRA_MIN:-90}m"
  step "bmc_depth_$EXTRA_BMC (information)" "-t $EXTRA_BMC build/theorem.smt2" bmc_extra.log "$TO" || true
fi

sha() { python3 -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$1"; }
{
  echo "{"
  echo "  \"theorem\": \"T (engine level)\","
  echo "  \"verdict\": \"$([ $ok = 1 ] && echo PASS || echo FAIL)\","
  echo "  \"covers_reached\": $ncov,"
  echo "  \"yosys\": \"$(yosys -V)\","
  echo "  \"sha256\": {\"ni_taint.v\": \"$(sha ni_taint.v)\", \"rule.vh\": \"$(sha rule.vh)\", \"src/pe_engine.v\": \"$(sha $SRC/pe_engine.v)\", \"src/pe_fifo.v\": \"$(sha $SRC/pe_fifo.v)\"},"
  echo "  \"steps\": ["
  sed '$ s/,$//' "$OUT/steps.jsonl"
  echo "  ]"
  echo "}"
} > "$OUT/result.json"
[ $ok = 1 ] && echo "Theorem T (engine level): proved." || { echo "Theorem T (engine level): NOT proved."; exit 1; }
