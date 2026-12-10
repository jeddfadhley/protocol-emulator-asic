#!/bin/sh
# Program-level proofs: shipped firmware on the real engine RTL, checked
# against an independent spec of the protocol (see formal/prog/*_spec.v).
# Usage: formal/prog/run.sh [solver] [names...]   (about 3 hours in all,
# serially; name one or more of uart_tx eth_tx ws2812 spi_master uart_rx
# i2c_master irda_tx sent_rx to run only those). formal/prog/sanity.sh
# checks that each proof fails on a mutated program.
set -e
cd "$(dirname "$0")/.."
SOLVER=${1:-yices}
[ $# -gt 0 ] && shift
ONLY="$*"
want() { [ -z "$ONLY" ] || case " $ONLY " in *" $1 "*) true;; *) false;; esac; }
mkdir -p build
# Equivalent netlist encoding for long unrolls. In particular, firmware ROM
# data becomes combinational logic and is fixed even at an induction start.
flat= map=
if [ "${FORMAL_MAP:-0}" = 1 ]; then
    flat=-flatten
    map="memory_map; opt -full;"
fi

# smt <name> <spec> [yosys defines]: build/<name>.smt2 from prog/<spec>_spec.v
smt() {
    n=$1 s=$2; shift 2
    yosys -q -p "read_verilog -formal $* -I build ../src/pe_fifo.v ../src/pe_engine.v prog/${s}_spec.v; prep -top ${s}_spec $flat; $map async2sync; dffunmap; write_smt2 -wires build/$n.smt2"
}
# bmc <name> <depth> / cover <name> <skip:depth>: run, print the last line
bmc() {
    yosys-smtbmc -s "$SOLVER" -t "$2" --presat build/$1.smt2 > build/$1.log || { tail -20 build/$1.log; exit 1; }
    tail -1 build/$1.log
}
cover() {
    yosys-smtbmc -s "$SOLVER" -c -t "$2" --presat build/$1.smt2 > build/$1.log || { tail -20 build/$1.log; exit 1; }
    grep -a "Reached" build/$1.log | tail -1; tail -1 build/$1.log
}

if want uart_tx; then
python3 prog/gen.py uart_tx build/uart_tx.vh out_base=8 set_base=8 set_count=1 out_right=1 x=7
yosys -q -p "read_verilog -formal -I build ../src/pe_fifo.v ../src/pe_engine.v prog/uart_tx_spec.v; prep -top uart_tx_spec $flat; $map async2sync; dffunmap; write_smt2 -wires build/uart_tx_spec.smt2"
echo "== uart_tx: every byte, every push time: BMC 110 clocks"
yosys-smtbmc -s "$SOLVER" -t 110 --presat build/uart_tx_spec.smt2 > build/uart_tx_spec.log || { tail -20 build/uart_tx_spec.log; exit 1; }
tail -1 build/uart_tx_spec.log
echo "== uart_tx: a whole frame is reachable (the proof is not vacuous)"
yosys-smtbmc -s "$SOLVER" -c -t 110 --presat build/uart_tx_spec.smt2 > build/uart_tx_cover.log || { tail -20 build/uart_tx_cover.log; exit 1; }
tail -1 build/uart_tx_cover.log
fi

if want eth_tx; then
python3 prog/gen.py eth_tx build/eth_tx.vh out_base=0 set_base=0 side_base=0 out_count=1 \
    set_count=1 diff=1 out_right=1 autopull=1 timeout=0xffff crc_init=11 y=11
yosys -q -p "read_verilog -formal -I build ../src/pe_fifo.v ../src/pe_engine.v prog/eth_tx_spec.v; prep -top eth_tx_spec $flat; $map async2sync; dffunmap; write_smt2 -wires build/eth_tx_spec.smt2"
echo "== eth_tx: any 18-bit frame, Manchester to 10 ns: BMC 135 clocks"
yosys-smtbmc -s "$SOLVER" -t 135 --presat build/eth_tx_spec.smt2 > build/eth_tx_spec.log || { tail -20 build/eth_tx_spec.log; exit 1; }
tail -1 build/eth_tx_spec.log
echo "== eth_tx: the whole frame and TP_IDL are reachable"
yosys-smtbmc -s "$SOLVER" -c -t 135 --presat build/eth_tx_spec.smt2 > build/eth_tx_cover.log || { tail -20 build/eth_tx_cover.log; exit 1; }
tail -1 build/eth_tx_cover.log
fi

# The cover runs below pin the inputs to one concrete case (an `ifdef COVER
# in each spec) and start near the step where the case completes: a cover
# over free inputs from step 0 takes far longer at these depths.

if want ws2812; then
python3 prog/gen.py ws2812 build/ws2812.vh side_base=13 autopull=1 pull_thresh=8
smt ws2812_spec ws2812; smt ws2812_cover ws2812 -DCOVER
echo "== ws2812: any 24-bit colour, T0H/T1H/bit exact, then low: BMC 310 clocks"
bmc ws2812_spec 310
echo "== ws2812: all 24 bits are reached (24 bits of up to 11 clocks)"
cover ws2812_cover 255:310
fi

if want spi_master; then
python3 prog/gen.py spi_master build/spi_master.vh out_base=1 in_base=2 side_base=0 \
    autopull=1 autopush=1 push_thresh=8 pull_thresh=8
for d in 0 1 2 3; do
    fix=; [ $d != 0 ] && fix=-DFIXPUSH
    smt spi_master_spec$d spi_master -DDIV=$d $fix; smt spi_master_cover$d spi_master -DDIV=$d $fix -DCOVER
done
echo "== spi_master, CLKDIV 0: any 2 bytes pushed at any clocks, any device bytes and delays: BMC 90 clocks"
bmc spi_master_spec0 90
echo "== spi_master, CLKDIV 1, 2, 3: two bytes back to back: BMC 150, 215, 285 clocks"
bmc spi_master_spec1 150; bmc spi_master_spec2 215; bmc spi_master_spec3 285
echo "== spi_master: both bytes are exchanged (steps 79, 142, 206, 270)"
cover spi_master_cover0 70:90; cover spi_master_cover1 135:150
cover spi_master_cover2 200:215; cover spi_master_cover3 265:285
fi

if want uart_rx; then
python3 prog/gen.py uart_rx build/uart_rx.vh clkdiv=3 in_base=11 jmp_pin=11 in_right=1
smt uart_rx_spec uart_rx; smt uart_rx_cover1 uart_rx -DCOVER_STOP=1; smt uart_rx_cover0 uart_rx -DCOVER_STOP=0
echo "== uart_rx: any byte, any stop bit, every edge +-12 clocks of 32: BMC 365 clocks"
bmc uart_rx_spec 365
echo "== uart_rx: a good frame and a framing error are both reached (step 343)"
cover uart_rx_cover1 343:365; cover uart_rx_cover0 343:365
fi

if want i2c_master; then
python3 prog/gen.py i2c_master build/i2c_master.vh clkdiv=0 out_base=4 set_base=4 set_count=1 \
    side_base=5 in_base=4 timeout=400
smt i2c_master_spec i2c_master -DMAXHOLD=3 -DDONE=180
smt i2c_master_cover i2c_master -DMAXHOLD=3 -DDONE=180 -DCOVER
smt i2c_master_once i2c_master -DHOLDONCE -DMAXHOLD=8 -DDONE=230
echo "== i2c_master: START, any byte, ACK or NAK, any stretch up to 3 after each SCL fall, STOP: BMC 185 clocks"
bmc i2c_master_spec 185
echo "== i2c_master: the same with one stretch of up to 8 after every fall: BMC 235 clocks"
bmc i2c_master_once 235
echo "== i2c_master: the whole transfer is reached (step 146)"
cover i2c_master_cover 140:150
fi

if want irda_tx; then
python3 prog/gen.py irda_tx build/irda_tx.vh out_base=8 set_base=8 set_count=1 out_right=1
smt irda_tx_spec irda_tx; smt irda_tx_cover irda_tx -DCOVER
echo "== irda_tx: two bytes of any value, back to back, 3/16 pulses: BMC 345 clocks"
bmc irda_tx_spec 345
echo "== irda_tx: both frames are reached (step 339)"
cover irda_tx_cover 339:345
fi

if want sent_rx; then
python3 prog/gen.py sent_rx build/sent_rx.vh in_base=9 autopush=1 push_thresh=16
smt sent_rx_spec sent_rx
echo "== sent_rx: any edges (>= 6 clocks apart), every interval exact: BMC 80 clocks"
bmc sent_rx_spec 80
echo "== sent_rx: four intervals are measured (step 50 or before)"
cover sent_rx_spec 30:80
fi
