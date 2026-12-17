#!/bin/sh
# Step B4: bind sw/pemu/oblivious.py to the proved rule (formal/oblivious-all/rule.vh).
# Run from anywhere. Environment: OUT (results folder, default build/out), JOBS
# (enumerate.py workers, default all cores), WORDS (exploratory only: an index range, default 0:65536), NRANDOM (progcheck.py random programs,
# default 200000), PY (python with numpy, default python3).
# Exit 0 only if every step passes. Steps, in order:
#   1 aig.ys + aig.py + aig_eq.ys  the graphs the Python evaluates equal the Verilog (SAT)
#   2 sat.ys                       rule.vh == f(obl_word.v), every input (yosys SAT)
#   3 abc.ys + ABC dsat            the same miter, a second engine (ABC)
#   4 indep.ys                     each obl_word.v output reads only the inputs enumerated for it (SAT)
#   5 enumerate.py                 obl_word.v == oblivious.py on every point of its domain
#   6 progcheck.py                 whole programs (a test, not part of the proof)
set -u
cd "$(dirname "$0")"
PY=${PY:-python3}
OUT=${OUT:-build/out}
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}
NRANDOM=${NRANDOM:-200000}
mkdir -p build "$OUT"
fail=0
step() { printf '== %s: %s\n' "$1" "$2"; }
$PY - "$OUT/hashes.txt" <<'PYEOF'
import hashlib, sys
files = ["../oblivious-all/rule.vh", "../oblivious-chip/ni_rule.v", "../../sw/pemu/oblivious.py",
         "../../sw/pemu/asm.py", "../../sw/pemu/timing.py", "obl_word.v", "miter.v", "abc_top.v", "indep.v",
         "sat.ys", "abc.ys", "aig.ys", "aig_eq.ys", "indep.ys", "aig.py", "enumerate.py", "progcheck.py",
         "controls.py", "run.sh"]
with open(sys.argv[1], "w") as f:
    for p in files:
        f.write(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {p}\n")
print(open(sys.argv[1]).read(), end="")
PYEOF

t0=$(date +%s)
yosys -s aig.ys > "$OUT/aig.log" 2>&1 && $PY aig.py --verilog && yosys -s aig_eq.ys > "$OUT/aig_eq.log" 2>&1
n=$(grep -c "no model found: SUCCESS" "$OUT/aig_eq.log")
if [ "$n" = 2 ]; then step 1 "PASS graphs equal their Verilog (2 of 2 SAT proofs)"; else step 1 "FAIL ($n of 2)"; fail=1; fi

yosys -s sat.ys > "$OUT/sat.log" 2>&1
if grep -q "no model found: SUCCESS" "$OUT/sat.log"; then step 2 "PASS rule.vh == f(oblivious transcription), yosys SAT"; else step 2 "FAIL"; fail=1; fi

yosys -s abc.ys > "$OUT/abc.log" 2>&1 && yosys-abc -c "read_aiger build/abc_top.aig; print_stats; strash; dsat" > "$OUT/abc_dsat.log" 2>&1
if grep -q "^UNSATISFIABLE" "$OUT/abc_dsat.log" && grep -q "i/o =  100/    1" "$OUT/abc_dsat.log"; then
  step 3 "PASS the same miter, ABC dsat UNSATISFIABLE (100 inputs)"; else step 3 "FAIL"; fail=1; fi

yosys -s indep.ys > "$OUT/indep.log" 2>&1
if grep -q "no model found: SUCCESS" "$OUT/indep.log"; then step 4 "PASS transcription input independence"; else step 4 "FAIL"; fail=1; fi

$PY enumerate.py --jobs "$JOBS" --words "${WORDS:-0:65536}" --json "$OUT/enumerate.json" > "$OUT/enumerate.log" 2>&1
if [ $? = 0 ]; then step 5 "PASS oblivious.py == transcription on every point"; else step 5 "FAIL"; fail=1; fi
tail -22 "$OUT/enumerate.log"

$PY progcheck.py --random "$NRANDOM" --json "$OUT/progcheck.json" > "$OUT/progcheck.log" 2>&1
if [ $? = 0 ]; then step 6 "PASS whole programs"; else step 6 "FAIL"; fail=1; fi
cat "$OUT/progcheck.log"

echo "== wall $(( $(date +%s) - t0 )) s"
if [ $fail = 0 ]; then echo "== B4 run.sh: PASS"; else echo "== B4 run.sh: FAIL"; fi
exit $fail
