#!/bin/sh
# The shared MAC (src/pe_mac.v) against docs/isa.md section 8
# (formal/mac_check.v): BMC from reset (bounded), covers, and spec and RTL
# mutations that must fail.
# Usage: formal/mac.sh [solver]   MC_ONLY="prove cover neg" selects parts.
set -e
cd "$(dirname "$0")"
SOLVER=${1:-yices}
DEPTH=${MAC_DEPTH:-12}
NEGDEPTH=${MC_NEGDEPTH:-9}
ONLY=${MC_ONLY:-"prove cover neg"}
B=build/mac
mkdir -p $B
build() {  # $1 out, $2 pe_mac.v, $3 defines
  yosys -q -p "read_verilog $2; read_verilog -formal $3 mac_check.v
    prep -top mac_check; async2sync; dffunmap; write_smt2 -wires $1"
}
t0=$(date +%s)
if echo "$ONLY" | grep -q prove; then
  build $B/mac.smt2 ../src/pe_mac.v ""
  echo "== MAC: BMC depth $DEPTH from reset (bounded)"
  yosys-smtbmc -s "$SOLVER" -t "$DEPTH" $B/mac.smt2 > $B/bmc.log || { grep -v "Value for" $B/bmc.log | tail -20; exit 1; }
  tail -1 $B/bmc.log; echo "   ($(( $(date +%s) - t0 )) s)"
fi

if echo "$ONLY" | grep -q cover; then
  build $B/cover.smt2 ../src/pe_mac.v "-DMAC_COVER"
  echo "== covers (each must be reached)"
  yosys-smtbmc -s "$SOLVER" -c -t $((DEPTH + 1)) $B/cover.smt2 > $B/cover.log || { grep -v "Value for" $B/cover.log | tail -30; exit 1; }
  grep "Reached cover" $B/cover.log | sed "s/.*mac_check.v:/   reached mac_check.v:/"; tail -1 $B/cover.log
fi

if echo "$ONLY" | grep -q neg; then
  fail=0
  for m in BUSY INC GIVE; do
    build $B/neg_$m.smt2 ../src/pe_mac.v "-DSPEC_MUT_$m"
    if yosys-smtbmc -s "$SOLVER" -t "$NEGDEPTH" $B/neg_$m.smt2 > $B/neg_$m.log 2>&1; then
      echo "!! spec mutation $m was NOT caught"; fail=1
    else echo "ok spec mutation $m caught: $(grep -m1 'Assert failed' $B/neg_$m.log | sed 's/.*Assert failed in //')"; fi
  done
  while IFS='@' read -r name from to; do
    [ -z "$name" ] && continue
    d=$B/rtl_$name; mkdir -p $d
    sed "s/$from/$to/" ../src/pe_mac.v > $d/pe_mac.v
    if cmp -s $d/pe_mac.v ../src/pe_mac.v; then echo "!! RTL mutation $name did not apply"; fail=1; continue; fi
    build $d/m.smt2 $d/pe_mac.v ""
    if yosys-smtbmc -s "$SOLVER" -t "$NEGDEPTH" $d/m.smt2 > $d/m.log 2>&1; then
      echo "!! RTL mutation $name was NOT caught"; fail=1
    else echo "ok RTL mutation $name caught: $(grep -m1 'Assert failed' $d/m.log | sed 's/.*Assert failed in //')"; fi
  done <<'MUTS'
inc_wrap@T_INC: tmp <= (ram_rdata == 16'hFFFF) ? ram_rdata : ram_rdata + 16'd1;@T_INC: tmp <= ram_rdata + 16'd1;
give_ignored@C_GIVE: owner <= cmd_data\[1:0\];@C_GIVE: owner <= owner;
res_logical@t = \$signed(a) >>> s;@t = a >> s;
MUTS
  [ $fail = 0 ] || { echo "a check that must fail passed"; exit 1; }
fi
echo "MAC: done ($(( $(date +%s) - t0 )) s)"
