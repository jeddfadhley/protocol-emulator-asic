#!/bin/sh
# Negative controls for Theorem T at chip level with the pad loop (step B3,
# pre-registered in the PRENOTE-*.md beside this file). As step B2's
# (formal/oblivious-chip/controls.sh), with the loop's own controls added. Each control breaks one thing on purpose: it
# deletes tagged assumption lines ([A:...], ni_chip.v), one tagged rule line
# ([R:...], formal/oblivious-all/rule.vh, in a copy), narrows the claim to
# one chip-level path, or makes one named wrong edit. Every control MUST give
# a counterexample from reset (BMC to its depth). A control that does not is
# FAILED-CONTROL: the proof would not need what was removed.
# Usage: formal/oblivious-chip/controls.sh [-j N] [name ...]   (run.sh or build.sh first)
#   OUT  directory for logs and controls.json (default build/)
#   CTL_DEPTH_CLK, CTL_DEPTH_HALF  BMC depths (default 12 clocks, 24 half clocks)
cd "$(dirname "$0")"
. ../counterexample.sh
SOLVER=${SOLVER:-yices}
DC=${CTL_DEPTH_CLK:-12}
DH=${CTL_DEPTH_HALF:-24}
OUT=${OUT:-build}
JOBS=1
if [ "$1" = -j ]; then JOBS=$2; shift 2; fi
mkdir -p build/ctl "$OUT/ctl"
[ -s build/tt_c.v ] && [ -s build/tt_cr.v ] && [ -s build/tt_ch.v ] || { echo "run build.sh first"; exit 2; }

# name | model (clk, half) | defines | file | sed edit (on a copy of that file)
# Assumptions: every tagged assumption of ni_chip.v. Where the assumption's
# own state is asserted directly ([S:FLAGS], [S:DMA], LOOPBACK), the control
# deletes that assertion too, so the counterexample must come through an
# engine's timing or the pins, not from the bookkeeping.
# Paths: xflag (engine 0 off the rule, the DMA never set up, only engine 1's
# state asserted: data must reach engine 1 through the shared flags), xdma
# (engine 0 off the rule and never touching a flag, only engine 1's state
# asserted: data must reach engine 1 through the DMA's channel priority and
# the packet RAM port), host_adaptive (a host that has read different data
# may then send different CTRL-type writes), pad_only (the rule off and only
# the pad claim asserted: a leak must be caught at the pads), pad_fall_early
# (wrong semantics: a late pad edge checked against the early writes).
# The loop (B3): every new assumption (strap, fb_pad, fb_board, fb_lb,
# host_pin, line_src), two weaker versions of [A:LINE-SRC] (line_se0: RX_PIN
# + 1 not required with SE0 on; line_src_en: RX_PIN required only while the
# decoder is enabled), line_view (each engine's waits judged by envmask, as if
# no decoder replaced pins 12-14), the rule's three pin-feedback lines
# (fb_out, fb_mov, fb_diff) and fb_dirs (the rule forgets that a direction
# write reads back). All of these build with NC_NOLOOPHELP, which deletes the
# loop helpers [S:SYNC], [S:LB], [S:LOOP], [S:LINE]: the counterexample must
# reach an engine's timing, the flags, the DMA or the claim.
CONTROLS='
rule_off       |clk |                  |ni_chip.v|/\[A:RULE-E/d
rule_off_e0    |clk |                  |ni_chip.v|/\[A:RULE-E0\]/d
rule_off_e1    |clk |                  |ni_chip.v|/\[A:RULE-E1\]/d
rule_off_e2    |clk |                  |ni_chip.v|/\[A:RULE-E2\]/d
env_off        |clk |                  |ni_chip.v|/\[A:ENV\]/d
host_ctrl      |clk |                  |ni_chip.v|/\[A:HOST-CTRL\]/d
host_flags     |clk |                  |ni_chip.v|/\[A:HOST-FLAGS\]/d; /\[S:FLAGS\]/d
host_dma       |clk |                  |ni_chip.v|/\[A:HOST-DMA\]/d; /\[S:DMA\]/d
host_cfg       |clk |                  |ni_chip.v|/\[A:HOST-CFG\]/d
host_crc       |clk |                  |ni_chip.v|/\[A:HOST-CRC\]/d
host_x         |clk |                  |ni_chip.v|/\[A:HOST-X\]/d
host_y         |clk |                  |ni_chip.v|/\[A:HOST-Y\]/d
strap          |clk |-DNC_NOLOOPHELP   |ni_chip.v|/\[A:STRAP\]/d
fb_pad         |clk |-DNC_NOLOOPHELP   |ni_chip.v|/\[A:FB-PAD\]/d
fb_board       |clk |-DNC_NOLOOPHELP   |ni_chip.v|/\[A:FB-BOARD\]/d
fb_lb          |clk |-DNC_NOLOOPHELP   |ni_chip.v|/\[A:FB-LB\]/d
host_pin       |clk |-DNC_NOLOOPHELP   |ni_chip.v|/\[A:HOST-PIN\]/d
line_src       |clk |-DNC_NOLOOPHELP   |ni_chip.v|/\[A:LINE-SRC\]/d
line_se0       |clk |-DNC_NOLOOPHELP   |ni_chip.v|/\[A:LINE-SRC\]/s/ && (!a_l``E``_cfg\[12\] || envmask\[a_l``E``_cfg\[3:0\] + 4.d1\])//
line_src_en    |clk |-DNC_NOLOOPHELP   |ni_chip.v|/\[A:LINE-SRC\]/s/if (lenv\[E\])/if (lenv[E] \&\& a_l``E``_cfg[4])/
line_view      |clk |-DNC_NOLOOPHELP   |ni_chip.v|/wire \[15:0\] env``E = /s/lenv\[E\] ? envmask : (envmask & 16.h8FFF)/envmask/
xflag          |clk |-DNC_NODMA        |ni_chip.v|/\[A:RULE-E0\]/d; /\[S:CORE\]/d; /\[S:SYNC\]/d; /\[S:LB\]/d; /\[S:LOOP\]/d; /\[S:LINE\]/d; /\[S:E0\]/d; /\[S:E2\]/d
xdma           |clk |-DNC_NOFLAG0      |ni_chip.v|/\[A:RULE-E0\]/d; /\[S:CORE\]/d; /\[S:SYNC\]/d; /\[S:LB\]/d; /\[S:LOOP\]/d; /\[S:LINE\]/d; /\[S:E0\]/d; /\[S:E2\]/d
host_adaptive  |clk |-DNC_RDATA -DNC_ADAPT|ni_chip.v|/\[S:CORE\]/d; /\[S:SYNC\]/d; /\[S:LB\]/d; /\[S:LOOP\]/d; /\[S:LINE\]/d
pad_only       |half|                  |ni_chip.v|/\[A:RULE-E/d; /\[S:CORE\]/d; /\[S:SYNC\]/d; /\[S:LB\]/d; /\[S:LOOP\]/d; /\[S:LINE\]/d; /\[S:E[012]\]/d; /\[S:W\]/d
pad_fall_early |half|                  |ni_chip.v|/\[C:PAD-FALL\]/s/late_q/early_q/
false_claim    |clk |                  |ni_chip.v|/\[C:X\]/s/if (!tx\[E\])   assert/assert/
fb_out         |clk |-DNC_NOLOOPHELP   |rule.vh|/\[R:FB-OUT\]/d
fb_mov         |clk |-DNC_NOLOOPHELP   |rule.vh|/\[R:FB-MOV\]/d
fb_diff        |clk |-DNC_NOLOOPHELP   |rule.vh|/\[R:FB-DIFF\]/d
fb_dirs        |clk |-DNC_NOLOOPHELP   |rule.vh|s/ || r_f == 3.d4)/)/g
jmp_x          |clk |                  |rule.vh|/\[R:JMP-X\]/d
jmp_y          |clk |                  |rule.vh|/\[R:JMP-Y\]/d
jmp_xy         |clk |                  |rule.vh|/\[R:JMP-XY\]/d
jmp_pin        |clk |                  |rule.vh|/\[R:JMP-PIN\]/d
skip           |clk |                  |rule.vh|/\[R:SKIP\]/d
wake           |clk |                  |rule.vh|/\[R:WAKE\]/d
out_pc         |clk |                  |rule.vh|/\[R:OUT-PC\]/d
mov_pc         |clk |                  |rule.vh|/\[R:MOV-PC\]/d
wait_gpio      |clk |                  |rule.vh|/\[R:WAIT-GPIO\]/d
wait_pin       |clk |                  |rule.vh|/\[R:WAIT-PIN\]/d
wait_edge      |clk |                  |rule.vh|/\[R:WAIT-EDGE\]/d
mac            |clk |                  |rule.vh|/\[R:MAC\]/d
in_isr         |clk |                  |rule.vh|/\[R:IN-ISR\]/d
in_crc         |clk |                  |rule.vh|/\[R:IN-CRC\]/d
out_x          |clk |                  |rule.vh|/\[R:OUT-X\]/d
out_y          |clk |                  |rule.vh|/\[R:OUT-Y\]/d
out_isr        |clk |                  |rule.vh|/\[R:OUT-ISR\]/d
out_crc        |clk |                  |rule.vh|/\[R:OUT-CRC\]/d
mov_x          |clk |                  |rule.vh|/\[R:MOV-X\]/d
mov_y          |clk |                  |rule.vh|/\[R:MOV-Y\]/d
mov_crc        |clk |                  |rule.vh|/\[R:MOV-CRC\]/d
mov_isr        |clk |                  |rule.vh|/\[R:MOV-ISR\]/d
'

list() { echo "$CONTROLS" | sed '/^$/d' | awk -F'|' '{gsub(/ /,"",$1); print $1}'; }

one() {
  name=$1
  line=$(echo "$CONTROLS" | awk -F'|' -v n="$name" '{k=$1; gsub(/ /,"",k)} k==n {print; exit}')
  [ -n "$line" ] || { echo "!! $name: unknown control"; return 1; }
  model=$(echo "$line" | cut -d'|' -f2 | tr -d ' ')
  defs=$(echo "$line" | cut -d'|' -f3 | sed 's/ *$//')
  file=$(echo "$line" | cut -d'|' -f4); edit=$(echo "$line" | cut -d'|' -f5-)
  d=build/ctl/$name; mkdir -p $d
  cp ni_chip.v ni_rule.v ../oblivious-all/rule.vh $d/
  if [ "$file" = rule.vh ]; then src=../oblivious-all/rule.vh; else src=$file; fi
  sed "$edit" $src > $d/$file
  # a control must change something: an edit, or (host_adaptive) a define
  if cmp -s $src $d/$file && [ -z "$defs" ]; then
    echo "!! $name: edit did not apply"; echo "{\"control\": \"$name\", \"verdict\": \"ERROR\", \"why\": \"edit did not apply\"}" > $OUT/ctl/$name.json; return 1
  fi
  diff $src $d/$file > $OUT/ctl/$name.diff
  case $model in
    clk)  net=tt_c; depth=$DC; case " $defs " in *NC_RDATA*) net=tt_cr ;; esac ;;
    half) net=tt_ch; depth=$DH; defs="$defs -DNI_HALF" ;;
  esac
  rm -f $d/c.smt2
  # build inside the copy, so `include "rule.vh"` finds the copy's rule
  ( cd $d && yosys -q -p "read_verilog -formal ../../$net.v; read_verilog -formal -I. $defs ni_rule.v ni_chip.v; prep -top ni_chip; async2sync; dffunmap; write_smt2 -wires c.smt2" ) > $d/yosys.log 2>&1
  if [ ! -s $d/c.smt2 ]; then echo "!! $name: did not build"; echo "{\"control\": \"$name\", \"verdict\": \"ERROR\", \"why\": \"did not build\"}" > $OUT/ctl/$name.json; return 1; fi
  log=$OUT/ctl/$name.log
  t0=$(python3 -c 'import time; print(time.time())')
  yosys-smtbmc -s "$SOLVER" -t "$depth" --presat --noprogress $d/c.smt2 > $log 2>&1
  rc=$?
  secs=$(python3 -c "import time; print(round(time.time() - $t0, 1))")
  if [ $rc = 0 ]; then
    v=FAILED-CONTROL; echo "!! $name: no counterexample to depth $depth ($secs s): the proof would not need it"
  elif found_counterexample "$rc" "$log"; then
    v=COUNTEREXAMPLE
    at=$(grep -a 'Assert failed in' $log | head -1 | sed 's/.*ni_chip.v:\([0-9]*\).*/\1/')
    echo "ok $name: counterexample ($secs s, ni_chip.v line $at)"
  else
    v=ERROR; echo "!! $name: solver error rc=$rc (see $log)"
  fi
  echo "{\"control\": \"$name\", \"model\": \"$model\", \"defines\": \"$defs\", \"file\": \"$file\", \"verdict\": \"$v\", \"seconds\": $secs, \"depth\": $depth}" > $OUT/ctl/$name.json
  rm -f $d/c.smt2
  [ $v = COUNTEREXAMPLE ]
}

if [ "$1" = --one ]; then one "$2"; exit $?; fi
names=${*:-$(list)}
export OUT DC DH SOLVER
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
