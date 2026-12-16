#!/bin/sh
# Pad theorem P with an independently checked certificate (PRENOTE-P-2026-12-16.md).
#   1. inputs hash to expected-P.sha256
#   2. formal/ni_pad.sh builds the netlists (NI_PAD_ONLY=none); export_pad_aig.sh
#      exports theorem P (two chips, half clocks, ni_pad.v with NI_HALF) to AIGER
#   3. rIC3 (k-induction, untrusted) writes a witness circuit
#   4. check_cert.sh checks it against the export (all 67 properties):
#      Certifaiger, CaDiCaL LRAT proofs, cake_lpr (pass criterion), lrat_isa
#      and lrat-trim (information)
#   5. non-vacuity: the 7 covers of ni_pad.v reachable in the AIGER model,
#      each trace replayed by aigsim
#   6. controls: the theorem P controls of formal/ni_pad_sanity.sh (groups P,
#      H, P2, H2), each edit applied to theorem P's own configuration: rIC3
#      counterexample replayed by aigsim, and the P witness rejected (one of
#      the model-dependent queries Reset, Transition, Safety fails)
# Usage: formal/certificates/run_P.sh [OUT]       (default formal/certificates/build/P)
#   needs CERT_BIN CAKE_LPR RIC3 (tools.sh; rIC3 with ric3-full-trace.patch); LRAT_ISA optional
#   JOBS  parallel controls (default 3)
set -u
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
F=$root/formal
: "${CERT_BIN:?}" "${CAKE_LPR:?}" "${RIC3:?}"
export CERT_BIN CAKE_LPR RIC3 LRAT_ISA="${LRAT_ISA:-}"
B=$CERT_BIN
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
now() { python3 -c 'import time; print(f"{time.time():.2f}")'; }
secs() { python3 -c "print(round($2-$1,1))"; }

single() {  # dir: ASCII copy and the single-bad (OR) copy rIC3 takes
  "$B/aigtoaig" "$1/model.aig" "$1/model.aag" && python3 "$here/merge_bads.py" "$1/model.aag" "$1/model1.aag" > /dev/null \
    && "$B/aigtoaig" "$1/model1.aag" "$1/model1.aig"
}

if [ "${1:-}" = --ctl ]; then
  # one control, already edited by the parent into $O/ctl/$2/h: $2 name, $3 OUT, $4 P witness
  n=$2; O=$3; W=$4; d=$O/ctl/$n
  v=ERROR; why=""; r=""; rep=no; tc=""; t0=0; t1=0
  if ! "$here/export_pad_aig.sh" "$d" "$d/h" > /dev/null 2>&1 || ! single "$d"; then why="did not build"
  else
    t0=$(now)
    "$RIC3" check --ui false --cert "$d/trace.txt" "$d/model1.aig" kind --time-limit 1800 > "$d/ric3.log" 2>&1
    t1=$(now)
    r=$(grep -a -E '^(SAT|UNSAT|UNKNOWN)' "$d/ric3.log" | head -1)
    [ "$r" = "SAT(p0)" ] && "$B/aigsim" -c "$d/model1.aig" "$d/trace.txt" > "$d/aigsim.log" 2>&1 && rep=yes
    QUERIES="Reset Transition Safety" "$here/check_cert.sh" "$d/model.aig" "$W" "$d/transplant" > "$d/transplant.log" 2>&1; tc=$?
    rm -f "$d/transplant"/*.cnf "$d/transplant"/*.lrat "$d/transplant"/*.aig "$d"/*.aag
    if [ "$r" = "SAT(p0)" ] && [ $rep = yes ] && [ $tc != 0 ]; then v=COUNTEREXAMPLE
    elif [ "$r" = "UNSAT(p0)" ]; then v=FAILED-CONTROL; why="rIC3 proved it"
    else why="rIC3: ${r:-no verdict}; replay: $rep; transplant exit: $tc"; fi
  fi
  frames=$( [ -f "$d/trace.txt" ] && grep -c '^[01]*$' "$d/trace.txt" || echo 0)
  echo "{\"control\": \"$n\", \"verdict\": \"$v\", \"ric3\": \"$r\", \"trace_replayed\": \"$rep\", \"trace_lines\": $frames, \"transplant_accepted\": $([ "${tc:-1}" = 0 ] && echo true || echo false), \"transplant_failed_queries\": \"$(grep -o '^[A-Za-z]*: .*FAIL$' "$d/transplant.log" 2>/dev/null | cut -d: -f1 | tr '\n' ' ')\", \"ric3_seconds\": $(secs $t0 $t1), \"why\": \"$why\"}" > "$d/result.json"
  echo "$n: $v $why"
  [ $v = COUNTEREXAMPLE ]; exit $?
fi

OUT=${1:-$here/build/P}; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
JOBS=${JOBS:-3}
ok=1; note() { echo "== $*"; }

# 1. hashes
( cd "$root" && shasum -a 256 -c "$here/expected-P.sha256" ) > "$OUT/hashes.log" 2>&1 && hv=PASS || { hv=FAIL; ok=0; }
note "hashes of record: $hv"

# 2. netlists and export
t0=$(now)
( cd "$F" && NI_PAD_ONLY=none sh ni_pad.sh ) > "$OUT/netlists.log" 2>&1 || ok=0
"$here/export_pad_aig.sh" "$OUT/model" "$F" > /dev/null && single "$OUT/model" || ok=0
t1=$(now)
note "AIGER: $(head -1 "$OUT/model/model.aag" | cut -c1-60) ($(secs $t0 $t1) s)"

# 3. certificate producer
t0=$(now)
"$RIC3" check --ui false --cert "$OUT/witness.aig" "$OUT/model/model1.aig" kind --time-limit 3600 > "$OUT/ric3.log" 2>&1
t1=$(now); ric3s=$(secs $t0 $t1)
rv=$(grep -a -E '^(SAT|UNSAT|UNKNOWN)' "$OUT/ric3.log" | head -1)
k=$(grep -a 'Kind checking prop 0 at bound' "$OUT/ric3.log" | tail -1 | sed 's/.*bound //')
note "rIC3 kind: $rv at bound $k ($ric3s s)"
[ "$rv" = "UNSAT(p0)" ] || ok=0

# 4. independent check against the unmerged export
t0=$(now)
"$here/check_cert.sh" "$OUT/model/model.aig" "$OUT/witness.aig" "$OUT/check" > "$OUT/check.log" 2>&1 && cv="CERTIFICATE VALID" || { cv="CERTIFICATE NOT VALID"; ok=0; }
t1=$(now); chks=$(secs $t0 $t1)
note "check: $cv ($chks s)"; sed 's/^/   /' "$OUT/check.log"
rm -f "$OUT/check"/*.lrat   # hundreds of MB; sizes are in cert.json

# 5. covers
mkdir -p "$OUT/covers/h"; ncovs=$(python3 "$here/covers_pad.py" "$F" "$OUT/covers/h" | cut -d' ' -f1)
DEFINES=-DNI_COVERS "$here/export_pad_aig.sh" "$OUT/covers" "$OUT/covers/h" > /dev/null && "$B/aigtoaig" "$OUT/covers/model.aig" "$OUT/covers/model.aag"
ncov=0; i=0
while [ $i -lt "$ncovs" ]; do
  c=$OUT/covers/c$i; mkdir -p "$c"
  python3 "$here/merge_bads.py" "$OUT/covers/model.aag" "$c/model1.aag" --only $i > /dev/null && "$B/aigtoaig" "$c/model1.aag" "$c/model1.aig"
  "$RIC3" check --ui false --cert "$c/trace.txt" "$c/model1.aig" bmc --time-limit 1800 > "$c/ric3.log" 2>&1
  r=$(grep -a -E '^(SAT|UNSAT|UNKNOWN)' "$c/ric3.log" | head -1)
  if [ "$r" = "SAT(p0)" ] && "$B/aigsim" -c "$c/model1.aig" "$c/trace.txt" > /dev/null 2>&1; then ncov=$((ncov+1)); echo "   cover $i reached, trace replayed"; else echo "   cover $i NOT reached ($r)"; fi
  rm -f "$c"/*.aag; i=$((i+1))
done
note "covers reached in the AIGER model: $ncov of $ncovs"
[ $ncov = 7 ] && [ "$ncovs" = 7 ] || ok=0

# 6. controls: the edits of ni_pad_sanity.sh, groups P, H, P2, H2
: > "$OUT/controls.list"
expect_cex() {
  name=$1; mode=$2; file=$3; shift 3
  case " P H P2 H2 " in *" $mode "*) ;; *) return 0 ;; esac
  d=$OUT/ctl/$name; rm -rf "$d"; mkdir -p "$d/h"
  cp "$F/ni_pad.v" "$F/ni_pad_lib.v" "$F/ni_pad_chip.vh" "$d/h/"
  sed "$@" "$F/$file" > "$d/h/$file"
  if cmp -s "$F/$file" "$d/h/$file"; then
    echo "{\"control\": \"$name\", \"verdict\": \"ERROR\", \"why\": \"edit did not apply\"}" > "$d/result.json"; echo "   $name: edit did not apply"
  else
    diff "$F/$file" "$d/h/$file" > "$d/edit.diff"; echo "$name $mode" >> "$OUT/controls.list"
  fi
  NAMES="${NAMES:-} $name"
}
NAMES=""
eval "$(sed -n '/^# ---- theorem P/,/^wait$/p' "$F/ni_pad_sanity.sh" | sed '/^wait$/d')"
nctl=$(echo $NAMES | wc -w | tr -d ' ')
cut -d' ' -f1 "$OUT/controls.list" | xargs -P "$JOBS" -I{} sh "$0" --ctl {} "$OUT" "$OUT/witness.aig" | sed 's/^/   /'
python3 - "$OUT" $NAMES <<'EOF'
import json, sys
out, names = sys.argv[1], sys.argv[2:]
rows = []
for n in names:
    try: rows.append(json.load(open(f"{out}/ctl/{n}/result.json")))
    except Exception: rows.append({"control": n, "verdict": "MISSING"})
json.dump(rows, open(f"{out}/controls.json", "w"), indent=1)
EOF
nce=$(grep -c '"verdict": "COUNTEREXAMPLE"' "$OUT/controls.json")
note "controls: $nce of $nctl gave a replayed counterexample and rejected the P witness"
[ "$nce" = "$nctl" ] || ok=0

{
  echo "{"
  echo " \"claim\": \"Pad theorem P has a certificate accepted by Certifaiger, every query's LRAT proof verified by cake_lpr\","
  echo " \"verdict\": \"$([ $ok = 1 ] && echo PASS || echo FAIL)\","
  echo " \"hashes_of_record\": \"$hv\","
  echo " \"ric3\": {\"verdict\": \"$rv\", \"bound\": \"$k\", \"seconds\": $ric3s},"
  echo " \"check\": {\"verdict\": \"$cv\", \"seconds\": $chks, \"detail\": $(cat "$OUT/check/cert.json")},"
  echo " \"covers_reached\": $ncov, \"covers_total\": $ncovs,"
  echo " \"controls\": {\"total\": $nctl, \"counterexample\": $nce},"
  echo " \"sha256\": {\"model.aig\": \"$(sha "$OUT/model/model.aig")\", \"model1.aig\": \"$(sha "$OUT/model/model1.aig")\", \"witness.aig\": \"$(sha "$OUT/witness.aig")\", \"tt_xh.v\": \"$(sha "$F/build/tt_xh.v")\"},"
  echo " \"tools\": {\"yosys\": \"$(yosys -V)\", \"ric3\": \"$("$RIC3" --version)\", \"ric3_sha256\": \"$(sha "$RIC3")\", \"certifaiger\": \"$(grep -m1 '^[0-9]' "$OUT/check/certifaiger.log")\", \"cadical\": \"$("$B/cadical" --version)\", \"cake_lpr_sha256\": \"$(sha "$CAKE_LPR")\", \"lrat_isa_sha256\": \"$([ -n "$LRAT_ISA" ] && sha "$LRAT_ISA")\", \"host\": \"$(uname -sm)\"}"
  echo "}"
} > "$OUT/result.json"
python3 -m json.tool "$OUT/result.json" > /dev/null || echo "!! result.json is not valid JSON"
[ $ok = 1 ] && echo "Pad theorem P: certificate checked." || { echo "Pad theorem P: certificate NOT established."; exit 1; }
