#!/bin/sh
# Check a witness circuit (certificate) for an AIGER model, independently of
# the model checker that produced it.
#   1. Certifaiger turns "WITNESS is a valid certificate for MODEL" into
#      combinational SAT queries (Reset, Transition, Safety, Base, Inductive,
#      and the liveness ones, trivial for a safety property), each of which
#      must be UNSAT.
#   2. Each query goes to CNF (aigtocnf); CaDiCaL proves it UNSAT and writes
#      an LRAT proof (binary, no extension variables: --no-factor).
#   3. Each LRAT proof is checked by cake_lpr (CakeML, verified down to
#      machine code) and, where present, by lrat_isa (Isabelle/LLVM) and
#      lrat-trim. Only cake_lpr's verdict is the pass criterion.
#   lrat-trim exits 20 when it checks a proof of UNSAT; lrat_isa_verified is 1
#   when lrat_isa printed "s VERIFIED UNSAT" (null when it was not run).
#   QUERIES="Reset Transition Safety" checks only those queries (used to show
#   a witness is rejected for another model: the witness-only queries Base and
#   Inductive do not depend on the model). Unset: all queries, as a full check.
# Usage: check_cert.sh MODEL.aig WITNESS.aig OUTDIR
# Tools: CERT_BIN (certifaiger, aigsplit, aigtocnf, cadical, lrat-trim),
#        CAKE_LPR, LRAT_ISA (optional). Writes OUTDIR/cert.json.
set -u
MODEL=$1; WIT=$2; OUT=$3
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
B=${CERT_BIN:?set CERT_BIN to the Certifaiger bin directory}
CAKE=${CAKE_LPR:?set CAKE_LPR to the cake_lpr binary}
ISA=${LRAT_ISA:-}
sha() { if command -v sha256sum > /dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
now() { python3 -c 'import time; print(f"{time.time():.2f}")'; }
ok=1
"$B/certifaiger" "$MODEL" "$WIT" "$OUT/check.aig" > "$OUT/certifaiger.log" 2>&1 || { echo "certifaiger refused the witness (see certifaiger.log)"; ok=0; }
rows=""
if [ $ok = 1 ]; then
  ( cd "$OUT" && "$B/aigsplit" -n check.aig q_ ) || ok=0
  for a in "$OUT"/q_*.aig "$OUT"/[A-Z]*.aig; do
    [ -f "$a" ] || continue
    n=$(basename "$a" .aig); n=${n#q_}
    if [ -n "${QUERIES:-}" ]; then case " $QUERIES " in *" $n "*) ;; *) continue ;; esac; fi
    "$B/aigtocnf" "$a" "$OUT/$n.cnf"
    t0=$(now)
    "$B/cadical" --quiet --unsat --lrat --no-factor "$OUT/$n.cnf" "$OUT/$n.lrat" > "$OUT/$n.sat.log" 2>&1; src=$?
    t1=$(now)
    "$CAKE" "$OUT/$n.cnf" "$OUT/$n.lrat" > "$OUT/$n.cake.log" 2>&1
    cake=$(grep -c '^s VERIFIED UNSAT' "$OUT/$n.cake.log")
    t2=$(now)
    "$B/lrat-trim" --quiet "$OUT/$n.cnf" "$OUT/$n.lrat" > "$OUT/$n.trim.log" 2>&1; trim=$?
    isa=null
    if [ -n "$ISA" ]; then "$ISA" "$OUT/$n.cnf" "$OUT/$n.lrat" > "$OUT/$n.isa.log" 2>&1; isa=$(grep -c '^s VERIFIED UNSAT' "$OUT/$n.isa.log"); fi
    v=FAIL; [ $src = 20 ] && [ $cake = 1 ] && v=PASS
    [ $v = PASS ] || ok=0
    echo "$n: cadical=$src cake_lpr=$([ $cake = 1 ] && echo VERIFIED || echo NO) lrat-trim=$trim lrat_isa_verified=$isa -> $v"
    rows="$rows{\"query\": \"$n\", \"cadical_exit\": $src, \"cake_lpr\": \"$([ $cake = 1 ] && echo 'VERIFIED UNSAT' || echo 'NOT VERIFIED')\", \"lrat_trim_exit\": $trim, \"lrat_isa_verified\": $isa, \"verdict\": \"$v\", \"cnf_sha256\": \"$(sha "$OUT/$n.cnf")\", \"lrat_bytes\": $(wc -c < "$OUT/$n.lrat" | tr -d ' '), \"sat_seconds\": $(python3 -c "print(round($t1-$t0,2))"), \"cake_seconds\": $(python3 -c "print(round($t2-$t1,2))")},
"
  done
  [ -n "$rows" ] || ok=0
fi
{
  echo "{\"model\": \"$(basename "$MODEL")\", \"model_sha256\": \"$(sha "$MODEL")\","
  echo " \"witness\": \"$(basename "$WIT")\", \"witness_sha256\": \"$(sha "$WIT")\","
  echo " \"verdict\": \"$([ $ok = 1 ] && echo 'CERTIFICATE VALID' || echo 'CERTIFICATE NOT VALID')\","
  echo " \"queries\": ["; printf '%s' "$rows" | sed '$ s/,$//'; echo " ]}"
} > "$OUT/cert.json"
[ $ok = 1 ] && echo "certificate valid" || { echo "certificate NOT valid"; exit 1; }
