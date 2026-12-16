#!/bin/sh
# Theorem T with an independently checked certificate (PRENOTE-2026-12-16.md).
#   1. the harness and RTL hash to the table of record (expected-T.sha256)
#   2. Yosys exports the harness to AIGER (export_aig.sh)
#   3. rIC3 (k-induction) proves it and writes a witness circuit; rIC3 is
#      not trusted
#   4. check_cert.sh checks the witness against the exported model:
#      Certifaiger's queries, CaDiCaL LRAT proofs, cake_lpr (pass criterion),
#      lrat_isa and lrat-trim (information)
#   5. non-vacuity: the five covers are reachable in the AIGER model, and
#      aigsim replays each trace
#   6. controls: every control of formal/oblivious-all/controls.sh, exported
#      the same way, gets a counterexample from rIC3 that aigsim replays, and
#      the Theorem T witness is NOT a valid certificate for it
#   7. information only: Bitwuzla on run.sh's SMT-LIB2 model (BMC 6,
#      induction 6 and 1)
# Usage: formal/certificates/run_T.sh [OUT]       (default formal/certificates/build/T)
#   needs CERT_BIN CAKE_LPR RIC3 (tools.sh writes env.sh); LRAT_ISA optional
#   JOBS  parallel controls (default 3)
#   CTL_ONLY  development only: run just these controls
set -u
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
H=$root/formal/oblivious-all
: "${CERT_BIN:?}" "${CAKE_LPR:?}" "${RIC3:?}"
export CERT_BIN CAKE_LPR RIC3 LRAT_ISA="${LRAT_ISA:-}"
B=$CERT_BIN
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
now() { python3 -c 'import time; print(f"{time.time():.2f}")'; }

one_model() {  # dir harness_dir: export, ASCII copy, single-bad copy
  "$here/export_aig.sh" "$1" "$2" > /dev/null || return 1
  "$B/aigtoaig" "$1/model.aig" "$1/model.aag" && python3 "$here/merge_bads.py" "$1/model.aag" "$1/model1.aag" > /dev/null \
    && "$B/aigtoaig" "$1/model1.aag" "$1/model1.aig"
}
replay() {  # dir trace: widen rIC3's trace and replay it in aigsim against model1.aig
  python3 "$here/cex_fill.py" "$1/model1.aag" "$2" "$2.full" > /dev/null && "$B/aigsim" -c "$1/model1.aig" "$2.full" > /dev/null 2>&1
}

if [ "${1:-}" = --ctl ]; then
  # one control: $2 name, $3 file(s), $4 sed edit, $5 OUT, $6 T witness
  n=$2; f=$3; e=$4; O=$5; W=$6; d=$O/ctl/$n
  mkdir -p "$d/h"; cp "$H/ni_taint.v" "$H/rule.vh" "$d/h/"
  for x in $(echo "$f" | tr '+' ' '); do sed "$e" "$H/$x" > "$d/h/$x"; done
  changed=0; for x in ni_taint.v rule.vh; do cmp -s "$H/$x" "$d/h/$x" || changed=1; done
  v=ERROR; why=""
  if [ $changed = 0 ]; then why="edit did not apply"
  elif ! one_model "$d" "$d/h"; then why="did not build"
  else
    t0=$(now)
    "$RIC3" check --ui false --cert "$d/trace.txt" "$d/model1.aig" kind --time-limit 900 > "$d/ric3.log" 2>&1
    t1=$(now)
    r=$(grep -a -E '^(SAT|UNSAT|UNKNOWN)' "$d/ric3.log" | head -1)
    rep=no; [ "$r" = "SAT(p0)" ] && replay "$d" "$d/trace.txt" && rep=yes
    "$here/check_cert.sh" "$d/model.aig" "$W" "$d/transplant" > "$d/transplant.log" 2>&1; tc=$?
    rm -f "$d/transplant"/*.cnf "$d/transplant"/*.lrat "$d/transplant"/*.aig  # space: logs and cert.json stay
    if [ "$r" = "SAT(p0)" ] && [ $rep = yes ] && [ $tc != 0 ]; then v=COUNTEREXAMPLE
    elif [ "$r" = "UNSAT(p0)" ]; then v=FAILED-CONTROL; why="rIC3 proved it"
    else why="rIC3: ${r:-no verdict}; replay: $rep; transplant exit: $tc"; fi
  fi
  frames=$( [ -f "$d/trace.txt" ] && grep -c '^[01x]*$' "$d/trace.txt" || echo 0)
  echo "{\"control\": \"$n\", \"verdict\": \"$v\", \"ric3\": \"${r:-}\", \"trace_replayed\": \"${rep:-no}\", \"transplant_accepted\": $([ "${tc:-1}" = 0 ] && echo true || echo false), \"ric3_seconds\": $(python3 -c "print(round(${t1:-0}-${t0:-0},1))"), \"why\": \"$why\"}" > "$d/result.json"
  echo "$n: $v $why"
  [ $v = COUNTEREXAMPLE ]; exit $?
fi

OUT=${1:-$here/build/T}; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
JOBS=${JOBS:-3}
ok=1; note() { echo "== $*"; }

# 1. hashes
( cd "$root" && shasum -a 256 -c "$here/expected-T.sha256" ) > "$OUT/hashes.log" 2>&1 && hv=PASS || { hv=FAIL; ok=0; }
note "hashes of record: $hv"

# 2. export
t0=$(now); one_model "$OUT/model" "$H" || ok=0; t1=$(now)
note "AIGER: $(head -1 "$OUT/model/model.aag" | cut -c1-60) ($(python3 -c "print(round($t1-$t0,1))") s)"

# 3. certificate producer
t0=$(now)
"$RIC3" check --ui false --cert "$OUT/witness.aig" "$OUT/model/model1.aig" kind --time-limit 3600 > "$OUT/ric3.log" 2>&1
t1=$(now); ric3s=$(python3 -c "print(round($t1-$t0,1))")
rv=$(grep -a -E '^(SAT|UNSAT|UNKNOWN)' "$OUT/ric3.log" | head -1)
k=$(grep -a 'Kind checking prop 0 at bound' "$OUT/ric3.log" | tail -1 | sed 's/.*bound //')
note "rIC3 kind: $rv at bound $k ($ric3s s)"
[ "$rv" = "UNSAT(p0)" ] || ok=0

# 4. independent check (against the model as exported, all 21 properties)
t0=$(now)
"$here/check_cert.sh" "$OUT/model/model.aig" "$OUT/witness.aig" "$OUT/check" > "$OUT/check.log" 2>&1 && cv="CERTIFICATE VALID" || { cv="CERTIFICATE NOT VALID"; ok=0; }
t1=$(now); chks=$(python3 -c "print(round($t1-$t0,1))")
note "check: $cv ($chks s)"; sed 's/^/   /' "$OUT/check.log"

# 5. covers
mkdir -p "$OUT/covers/h"; python3 "$here/covers_aig.py" "$H" "$OUT/covers/h" > /dev/null
DEFINES=-DCOVERS "$here/export_aig.sh" "$OUT/covers" "$OUT/covers/h" > /dev/null && "$B/aigtoaig" "$OUT/covers/model.aig" "$OUT/covers/model.aag"
ncov=0
for i in 0 1 2 3 4; do
  c=$OUT/covers/c$i; mkdir -p "$c"
  python3 "$here/merge_bads.py" "$OUT/covers/model.aag" "$c/model1.aag" --only $i > /dev/null && "$B/aigtoaig" "$c/model1.aag" "$c/model1.aig"
  "$RIC3" check --ui false --cert "$c/trace.txt" "$c/model1.aig" bmc --time-limit 900 > "$c/ric3.log" 2>&1
  r=$(grep -a -E '^(SAT|UNSAT|UNKNOWN)' "$c/ric3.log" | head -1)
  if [ "$r" = "SAT(p0)" ] && replay "$c" "$c/trace.txt"; then ncov=$((ncov+1)); echo "   cover $i reached, trace replayed"; else echo "   cover $i NOT reached ($r)"; fi
done
note "covers reached in the AIGER model: $ncov of 5"
[ $ncov = 5 ] || ok=0

# 6. controls (the list in formal/oblivious-all/controls.sh)
awk "/^CONTROLS='/{f=1;next} f&&/^'\$/{exit} f&&NF" "$H/controls.sh" | sed "s/'\"'\"'/'/g" > "$OUT/controls.list"
: > "$OUT/controls.jobs"
while IFS='|' read -r name file edit; do
  name=$(echo "$name" | tr -d ' ')
  printf '%s\t%s\t%s\n' "$name" "$file" "$edit" >> "$OUT/controls.jobs"
done < "$OUT/controls.list"
# development only: CTL_ONLY="a b" runs just those controls (a counted run runs all)
if [ -n "${CTL_ONLY:-}" ]; then
  for c in $CTL_ONLY; do grep "^$c	" "$OUT/controls.jobs"; done > "$OUT/controls.jobs.sel"; mv "$OUT/controls.jobs.sel" "$OUT/controls.jobs"
fi
nctl=$(wc -l < "$OUT/controls.jobs" | tr -d ' ')
python3 - "$OUT" "$JOBS" "$0" "$OUT/witness.aig" <<'EOF'
import subprocess, sys
from concurrent.futures import ThreadPoolExecutor
out, jobs, me, wit = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
rows = [l.rstrip("\n").split("\t") for l in open(f"{out}/controls.jobs")]
def run(r):
    p = subprocess.run(["sh", me, "--ctl", r[0], r[1], r[2], out, wit], capture_output=True, text=True)
    print("  ", p.stdout.strip(), flush=True)
with ThreadPoolExecutor(jobs) as ex:
    list(ex.map(run, rows))
EOF
python3 - "$OUT" <<'EOF'
import json, sys
out = sys.argv[1]
names = [l.split("\t")[0] for l in open(f"{out}/controls.jobs")]
rows = []
for n in names:
    try: rows.append(json.load(open(f"{out}/ctl/{n}/result.json")))
    except Exception: rows.append({"control": n, "verdict": "MISSING"})
json.dump(rows, open(f"{out}/controls.json", "w"), indent=1)
EOF
nce=$(grep -c '"verdict": "COUNTEREXAMPLE"' "$OUT/controls.json")
note "controls: $nce of $nctl gave a replayed counterexample and rejected the T witness"
[ "$nce" = "$nctl" ] || ok=0

# 7. information only: a second SMT solver on run.sh's model
( cd "$H" && yosys -q -p "read_verilog $OUT/model/pe_engine_x.v; read_verilog -formal -I. ni_taint.v; prep -top ni_taint; async2sync; dffunmap; write_smt2 -wires $OUT/theorem.smt2" 2>&1 | grep -v parallel_case )
bz=""
for a in "-t 6" "-i -t 6" "-i -t 1"; do
  t0=$(now); yosys-smtbmc -s bitwuzla --presat --noprogress $a "$OUT/theorem.smt2" > "$OUT/bitwuzla$(echo $a | tr -d ' -').log" 2>&1; rc=$?; t1=$(now)
  s=$( [ $rc = 0 ] && echo PASS || echo FAIL )
  echo "   bitwuzla $a: $s ($(python3 -c "print(round($t1-$t0,1))") s)"
  bz="$bz{\"args\": \"$a\", \"verdict\": \"$s\", \"seconds\": $(python3 -c "print(round($t1-$t0,1))")},"
done

{
  echo "{"
  echo " \"claim\": \"Theorem T (engine level) has a certificate accepted by Certifaiger, every query's LRAT proof verified by cake_lpr\","
  echo " \"verdict\": \"$([ $ok = 1 ] && echo PASS || echo FAIL)\","
  echo " \"hashes_of_record\": \"$hv\","
  echo " \"ric3\": {\"verdict\": \"$rv\", \"bound\": \"$k\", \"seconds\": $ric3s},"
  echo " \"check\": {\"verdict\": \"$cv\", \"seconds\": $chks, \"detail\": $(cat "$OUT/check/cert.json")},"
  echo " \"covers_reached\": $ncov,"
  echo " \"controls\": {\"total\": $nctl, \"counterexample\": $nce},"
  echo " \"bitwuzla_information\": [${bz%,}],"
  echo " \"sha256\": {\"model.aig\": \"$(sha "$OUT/model/model.aig")\", \"model1.aig\": \"$(sha "$OUT/model/model1.aig")\", \"witness.aig\": \"$(sha "$OUT/witness.aig")\", \"pe_engine_x.v\": \"$(sha "$OUT/model/pe_engine_x.v")\"},"
  echo " \"tools\": {\"yosys\": \"$(yosys -V)\", \"ric3\": \"$("$RIC3" --version)\", \"certifaiger\": \"$(grep -m1 '^[0-9]' "$OUT/check/certifaiger.log")\", \"cadical\": \"$("$B/cadical" --version)\", \"cake_lpr_sha256\": \"$(sha "$CAKE_LPR")\", \"lrat_isa_sha256\": \"$([ -n "$LRAT_ISA" ] && sha "$LRAT_ISA")\", \"bitwuzla\": \"$(bitwuzla --version 2>/dev/null)\", \"host\": \"$(uname -sm)\"}"
  echo "}"
} > "$OUT/result.json"
python3 -m json.tool "$OUT/result.json" > /dev/null || echo "!! result.json is not valid JSON"
[ $ok = 1 ] && echo "Theorem T: certificate checked." || { echo "Theorem T: certificate NOT established."; exit 1; }
