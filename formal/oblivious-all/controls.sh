#!/bin/sh
# Negative controls for Theorem T (pre-registered in PRENOTE-2026-12-16.md).
# Each control breaks one thing on purpose: it deletes one tagged rule line
# (rule.vh, [R:...]), one tagged assumption (ni_taint.v, [A:...]), or makes
# one named wrong edit. Every control MUST produce a counterexample from reset
# (BMC, depth CTL_DEPTH, default 12). A control that does not is reported as
# FAILED-CONTROL: the proof would not need what was removed.
# Usage: formal/oblivious-all/controls.sh [-j N] [name ...]   (run.sh first)
#   OUT  directory for logs and controls.json (default build/)
cd "$(dirname "$0")"
. ../counterexample.sh
SOLVER=${SOLVER:-yices}
DEPTH=${CTL_DEPTH:-12}
OUT=${OUT:-build}
JOBS=1
if [ "$1" = -j ]; then JOBS=$2; shift 2; fi
mkdir -p build/ctl "$OUT/ctl"
[ -s build/pe_engine_x.v ] || { echo "run run.sh first (build/pe_engine_x.v missing)"; exit 2; }

# name | file | sed edit (applied to that file in a copy)
CONTROLS='
rule_off      |ni_taint.v|/\[A:RULE\]/d
env_off       |ni_taint.v|/\[A:ENV\]/d
host_cfg      |ni_taint.v|/\[A:HOST-CFG\]/d
host_crc      |ni_taint.v|/\[A:HOST-CRC\]/d
host_x        |ni_taint.v|/\[A:HOST-X\]/d
host_y        |ni_taint.v|/\[A:HOST-Y\]/d
flags         |ni_taint.v|/\[A:FLAGS\]/d
dma           |ni_taint.v|/\[A:DMA\]/d
jmp_x         |rule.vh|/\[R:JMP-X\]/d
jmp_y         |rule.vh|/\[R:JMP-Y\]/d
jmp_xy        |rule.vh|/\[R:JMP-XY\]/d
jmp_pin       |rule.vh|/\[R:JMP-PIN\]/d
skip          |rule.vh|/\[R:SKIP\]/d
wake          |rule.vh|/\[R:WAKE\]/d
out_pc        |rule.vh|/\[R:OUT-PC\]/d
mov_pc        |rule.vh|/\[R:MOV-PC\]/d
wait_gpio     |rule.vh|/\[R:WAIT-GPIO\]/d
wait_pin      |rule.vh|/\[R:WAIT-PIN\]/d
wait_edge     |rule.vh|/\[R:WAIT-EDGE\]/d
fb_out        |rule.vh|/\[R:FB-OUT\]/d
fb_mov        |rule.vh|/\[R:FB-MOV\]/d
fb_diff       |rule.vh|/\[R:FB-DIFF\]/d
mac           |rule.vh|/\[R:MAC\]/d
in_isr        |rule.vh|/\[R:IN-ISR\]/d
in_crc        |rule.vh|/\[R:IN-CRC\]/d
out_x         |rule.vh|/\[R:OUT-X\]/d
out_y         |rule.vh|/\[R:OUT-Y\]/d
out_isr       |rule.vh|/\[R:OUT-ISR\]/d
out_crc       |rule.vh|/\[R:OUT-CRC\]/d
mov_x         |rule.vh|/\[R:MOV-X\]/d
mov_y         |rule.vh|/\[R:MOV-Y\]/d
mov_crc       |rule.vh|/\[R:MOV-CRC\]/d
mov_isr       |rule.vh|/\[R:MOV-ISR\]/d
in_src_2_0    |rule.vh|/\[R:IN-/s/tsrc(r_f)/tsrc(r_s)/
wait_pin_abs  |rule.vh|/\[R:WAIT-PIN\]/s/!r_env_in\[r_idx\]/!envmask[r_idx]/
wait_edge_4b  |rule.vh|/\[R:WAIT-EDGE\]/s/r_env_in\[{1.b0, r_idx\[2:0\]}\]/r_env_in[r_idx]/
mov_pins_n    |rule.vh|/^  wire \[15:0\] r_dmov/s/r_nmask(r_out_cnt)/r_nmask(r_out_n)/
false_claim   |ni_taint.v|/\[C:X\]/s/if (!tx)   assert/assert/
prog_fb       |ni_taint.v|/\[A:RULE\]/s/assume (rule_ok);/assume (instr == (pc_a == 9'"'"'d0 ? 16'"'"'h4001 : pc_a == 9'"'"'d1 ? 16'"'"'hA006 : pc_a == 9'"'"'d2 ? 16'"'"'h2080 : 16'"'"'h0000)); assume (envmask[0] \&\& fbmask[0]);/; /\[H:REG\]/d; /\[H:PAD\]/d
prog_fb_old   |ni_taint.v+rule.vh|/\[A:RULE\]/s/assume (rule_ok);/assume (rule_ok \&\& instr == (pc_a == 9'"'"'d0 ? 16'"'"'h4001 : pc_a == 9'"'"'d1 ? 16'"'"'hA006 : pc_a == 9'"'"'d2 ? 16'"'"'h2080 : 16'"'"'h0000)); assume (envmask[0] \&\& fbmask[0]);/; /\[R:IN-/s/tsrc(r_f)/tsrc(r_s)/; /\[H:REG\]/d; /\[H:PAD\]/d
'

list() { echo "$CONTROLS" | sed '/^$/d' | awk -F'|' '{gsub(/ /,"",$1); print $1}'; }

one() {
  name=$1
  line=$(echo "$CONTROLS" | awk -F'|' -v n="$name" '{k=$1; gsub(/ /,"",k)} k==n {print; exit}')
  [ -n "$line" ] || { echo "!! $name: unknown control"; return 1; }
  file=$(echo "$line" | cut -d'|' -f2); edit=$(echo "$line" | cut -d'|' -f3-)
  d=build/ctl/$name; mkdir -p $d
  cp ni_taint.v rule.vh $d/
  changed=0
  for f in $(echo "$file" | tr '+' ' '); do
    sed "$edit" $f > $d/$f
    cmp -s $f $d/$f || changed=1
  done
  log=$OUT/ctl/$name.log
  if [ $changed = 0 ]; then echo "!! $name: edit did not apply"; echo "{\"control\": \"$name\", \"verdict\": \"ERROR\", \"why\": \"edit did not apply\"}" > $OUT/ctl/$name.json; return 1; fi
  for f in $(echo "$file" | tr '+' ' '); do diff $f $d/$f; done > $OUT/ctl/$name.diff
  rm -f $d/c.smt2
  # build inside the copy, so that `include "rule.vh"` finds the edited rule, not the original
  ( cd $d && yosys -q -p "read_verilog ../../pe_engine_x.v; read_verilog -formal ni_taint.v; prep -top ni_taint; async2sync; dffunmap; write_smt2 -wires c.smt2" ) > $d/yosys.log 2>&1
  if [ ! -s $d/c.smt2 ]; then echo "!! $name: did not build"; echo "{\"control\": \"$name\", \"verdict\": \"ERROR\", \"why\": \"did not build\"}" > $OUT/ctl/$name.json; return 1; fi
  t0=$(python3 -c 'import time; print(time.time())')
  yosys-smtbmc -s "$SOLVER" -t "$DEPTH" --presat --noprogress $d/c.smt2 > $log 2>&1
  rc=$?
  secs=$(python3 -c "import time; print(round(time.time() - $t0, 1))")
  step=$(grep -a 'Assert failed' $log | head -1 | sed 's/.*step \([0-9]*\).*/\1/; s/^##.*//' )
  if [ $rc = 0 ]; then
    v=FAILED-CONTROL; echo "!! $name: no counterexample to depth $DEPTH ($secs s): the proof would not need it"
  elif found_counterexample "$rc" "$log"; then
    v=COUNTEREXAMPLE; echo "ok $name: counterexample ($secs s)"
  else
    v=ERROR; echo "!! $name: solver error rc=$rc (see $log)"
  fi
  echo "{\"control\": \"$name\", \"file\": \"$file\", \"verdict\": \"$v\", \"seconds\": $secs, \"depth\": $DEPTH}" > $OUT/ctl/$name.json
  rm -f $d/c.smt2
  [ $v = COUNTEREXAMPLE ]
}

if [ "$1" = --one ]; then one "$2"; exit $?; fi
names=${*:-$(list)}
export OUT DEPTH SOLVER
printf '%s\n' $names | xargs -P "$JOBS" -I{} sh ./controls.sh --one {}
fail=0; n=0
for nm in $names; do
  n=$((n+1))
  grep -q '"COUNTEREXAMPLE"' $OUT/ctl/$nm.json 2>/dev/null || fail=$((fail+1))
done
python3 - "$OUT" $names <<'EOF'
import json, sys
out, names = sys.argv[1], sys.argv[2:]
rows = []
for n in names:
    try: rows.append(json.load(open(f"{out}/ctl/{n}.json")))
    except Exception: rows.append({"control": n, "verdict": "MISSING"})
json.dump(rows, open(f"{out}/controls.json", "w"), indent=1)
EOF
echo "Controls: $((n-fail)) of $n gave a counterexample."
[ $fail = 0 ]
