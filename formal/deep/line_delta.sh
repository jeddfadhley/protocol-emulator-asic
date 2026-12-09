#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. ./counterexample.sh
D=build/line-delta
mkdir -p "$D"
git show 2cf4d4d044a9a4c3b351aa1dd250e974a0d56837:src/pe_line.v > "$D/gold.v"
yosys -qp "read_verilog $D/gold.v; proc; rename pe_line gold; read_verilog ../src/pe_line.v; proc; rename pe_line gate; miter -equiv -make_outputs -make_outcmp -make_assert -flatten gold gate m; prep -top m; async2sync; dffunmap; write_smt2 -wires $D/delta.smt2"
cat > "$D/legal.smtc" <<'SMTC'
initial
assume (not [in_rst_n])
state 1:*
assume [in_rst_n]
always
assume (=> (= [in_wr] #x1) (= [in_off] #b00))
assume (=> (= [in_wr] #x2) (= [in_off] #b01))
assume (=> (= [in_wr] #x4) (= [in_off] #b10))
assume (=> (= [in_wr] #x8) (= [in_off] #b11))
assume (or (= [in_wr] #x0) (= [in_wr] #x1) (= [in_wr] #x2) (= [in_wr] #x4) (= [in_wr] #x8))
assume (=> (and (= [in_wr] #x1) (= ((_ extract 4 4) [in_wdata]) #b1)) (= ((_ extract 6 5) [in_wdata]) #b10))
state 0
assume (= [in_wr] #x0)
state 1
assume (and (= [in_wr] #x1) (= [in_wdata] #x1050) (= [in_pin_in] #x0001))
state 2
assume (and (= [in_wr] #x2) (= [in_wdata] #x8000) (= [in_pin_in] #x0000))
state 3:*
assume (and (= [in_wr] #x0) (= [in_off] #b11) (= [in_pin_in] #x0002))
SMTC
# This comparison succeeds when the historical decoder difference is witnessed.
if yosys-smtbmc -s yices --presat --noprogress -t 1:16 --smtc "$D/legal.smtc" --dump-vcd "$D/delta.vcd" "$D/delta.smt2" > "$D/run.log"; then
    exit 1
else
    found_counterexample "$?" "$D/run.log"
fi
grep 'Status: FAILED' "$D/run.log"

# Repeat with more than 1,000 system clocks between the only two host writes.
cat > "$D/spaced.smtc" <<'SMTC'
initial
assume (not [in_rst_n])
state 1:*
assume [in_rst_n]
always
assume (bvule [in_pin_in] #x0003)
state 0 2:1022
assume (and (= [in_wr] #x0) (= [in_off] #b11) (= [in_pin_in] #x0001))
state 1
assume (and (= [in_wr] #x1) (= [in_off] #b00) (= [in_wdata] #x1050) (= [in_pin_in] #x0001))
state 1023:1024 1026:*
assume (and (= [in_wr] #x0) (= [in_off] #b11))
state 1025
assume (and (= [in_wr] #x2) (= [in_off] #b01) (= [in_wdata] #x8000))
SMTC
if yosys-smtbmc -s yices --presat --noprogress -t 1025:1035 --smtc "$D/spaced.smtc" --dump-vcd "$D/spaced.vcd" "$D/delta.smt2" > "$D/spaced.log"; then
    exit 1
else
    found_counterexample "$?" "$D/spaced.log"
fi
grep 'Status: FAILED' "$D/spaced.log"
