#!/bin/sh
# Program-level proofs: shipped firmware on the real engine RTL, checked
# against an independent spec of the protocol (see formal/prog/*_spec.v).
# Usage: formal/prog/run.sh [solver]    (about an hour in all)
set -e
cd "$(dirname "$0")/.."
SOLVER=${1:-yices}
mkdir -p build
python3 prog/gen.py uart_tx build/uart_tx.vh out_base=8 set_base=8 set_count=1 out_right=1 x=7
yosys -q -p "read_verilog -formal -I build ../src/pe_fifo.v ../src/pe_engine.v prog/uart_tx_spec.v; prep -top uart_tx_spec; async2sync; dffunmap; write_smt2 -wires build/uart_tx_spec.smt2"
echo "== uart_tx: every byte, every push time: BMC 110 clocks"
yosys-smtbmc -s "$SOLVER" -t 110 --presat build/uart_tx_spec.smt2 > build/uart_tx_spec.log || { tail -20 build/uart_tx_spec.log; exit 1; }
tail -1 build/uart_tx_spec.log
echo "== uart_tx: a whole frame is reachable (the proof is not vacuous)"
yosys-smtbmc -s "$SOLVER" -c -t 110 --presat build/uart_tx_spec.smt2 > build/uart_tx_cover.log || { tail -20 build/uart_tx_cover.log; exit 1; }
tail -1 build/uart_tx_cover.log

python3 prog/gen.py eth_tx build/eth_tx.vh out_base=0 set_base=0 side_base=0 out_count=1 \
    set_count=1 diff=1 out_right=1 autopull=1 timeout=0xffff crc_init=11 y=11
yosys -q -p "read_verilog -formal -I build ../src/pe_fifo.v ../src/pe_engine.v prog/eth_tx_spec.v; prep -top eth_tx_spec; async2sync; dffunmap; write_smt2 -wires build/eth_tx_spec.smt2"
echo "== eth_tx: any 18-bit frame, Manchester to 10 ns: BMC 135 clocks"
yosys-smtbmc -s "$SOLVER" -t 135 --presat build/eth_tx_spec.smt2 > build/eth_tx_spec.log || { tail -20 build/eth_tx_spec.log; exit 1; }
tail -1 build/eth_tx_spec.log
echo "== eth_tx: the whole frame and TP_IDL are reachable"
yosys-smtbmc -s "$SOLVER" -c -t 135 --presat build/eth_tx_spec.smt2 > build/eth_tx_cover.log || { tail -20 build/eth_tx_cover.log; exit 1; }
tail -1 build/eth_tx_cover.log
