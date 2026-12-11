#!/bin/sh
# Sanity checks for the program proofs (formal/prog/run.sh): each runs a
# proof with one realistic bug planted in the shipped program (or with the
# protocol's limit stretched by one clock), and the solver must find a
# counterexample. A proof that still passed would be checking nothing.
# Usage: formal/prog/sanity.sh [solver]    (about 15 minutes)
set -e
cd "$(dirname "$0")/.."
. ./counterexample.sh
SOLVER=${1:-yices}
mkdir -p build/mut
P=../sw/programs
fails=0

# must_fail <name> <program .pasm> <spec> <depth> <gen args> [-- yosys defines]
must_fail() {
    name=$1 prog=$2 spec=$3 depth=$4; shift 4
    gen="" defs=""
    while [ $# -gt 0 ]; do
        if [ "$1" = "--" ]; then shift; defs="$*"; break; fi
        gen="$gen $1"; shift
    done
    python3 prog/gen.py "$prog" build/mut/$spec.vh $gen > /dev/null
    yosys -q -p "read_verilog -formal $defs -I build/mut ../src/pe_fifo.v ../src/pe_engine.v prog/${spec}_spec.v; prep -top ${spec}_spec; async2sync; dffunmap; write_smt2 -wires build/mut/$name.smt2"
    if yosys-smtbmc -s "$SOLVER" -t "$depth" --presat build/mut/$name.smt2 > build/mut/$name.log 2>&1; then
        echo "NOT CAUGHT: $name"; fails=$((fails + 1))
    elif found_counterexample "$?" "build/mut/$name.log" && grep -aq "Assert failed in ${spec}_spec:" build/mut/$name.log; then
        echo "caught: $name"
    else
        tail -20 build/mut/$name.log
        echo "ERROR: $name exited without a protocol assertion failure (see build/mut/$name.log)"
        fails=$((fails + 1))
    fi
}

# a mutated copy of a shipped program: mutate <name> <program> <sed expression>
mutate() {
    sed "$3" $P/$2.pasm > build/mut/$1.pasm
    cmp -s $P/$2.pasm build/mut/$1.pasm && { echo "mutation $1 did not apply"; exit 1; }
    true
}

# ws2812: the fixed high write one tick short, so a 0 is high 2 ticks
# instead of 3 (T0H) and a 1 high 5 instead of 6 (T1H)
mutate ws2812_high ws2812 's/mov pins, ~null     \[2\]/mov pins, ~null     [1]/'
must_fail ws2812_high build/mut/ws2812_high.pasm ws2812 60 out_base=13 autopull=1 pull_thresh=8

# spi_master: the v4 program, which sampled MISO on the rising edge
cat > build/mut/spi_master_v4.pasm <<'EOF'
.program spi_master_v4
.side_set 1
.wrap_target
    out pins, 1     side 0 [1]
    in pins, 1      side 1 [1]
.wrap
EOF
must_fail spi_master_v4 build/mut/spi_master_v4.pasm spi_master 60 out_base=1 in_base=2 \
    side_base=0 autopull=1 autopush=1 push_thresh=8 pull_thresh=8 -- -DDIV=0
# spi_master: the shipped program, but a device one clock slower than the
# documented 4 * (CLKDIV + 1) - 2 clocks (the limit is exact)
must_fail spi_master_slowdev spi_master spi_master 60 out_base=1 in_base=2 \
    side_base=0 autopull=1 autopush=1 push_thresh=8 pull_thresh=8 -- -DDIV=0 -DSLOWDEV

# uart_rx: samples 4 ticks early (at the start of each bit, not the middle)
mutate uart_rx_early uart_rx 's/set x, 7         \[10\]/set x, 7         [6]/'
must_fail uart_rx_early build/mut/uart_rx_early.pasm uart_rx 365 clkdiv=3 in_base=11 jmp_pin=11 in_right=1
# uart_rx: the shipped program, but edges one clock further off (E = 13)
must_fail uart_rx_e13 uart_rx uart_rx 365 clkdiv=3 in_base=11 jmp_pin=11 in_right=1 -- -DE=13

# i2c_master: 8 clock pulses instead of 9 (the ACK bit forgotten)
mutate i2c_noack i2c_master 's/set y, 8             side 1 /set y, 7             side 1 /'
must_fail i2c_noack build/mut/i2c_noack.pasm i2c_master 140 clkdiv=0 out_base=4 set_base=4 \
    set_count=1 side_base=5 in_base=4 timeout=400 -- -DMAXHOLD=3 -DDONE=180

# irda_tx: a pulse of 4/16 instead of 3/16
mutate irda_tx_wide irda_tx 's/mov pins, ~x     \[2\]/mov pins, ~x     [3]/'
must_fail irda_tx_wide build/mut/irda_tx_wide.pasm irda_tx 60 out_base=8 set_base=8 set_count=1 out_right=1

# sent_rx: waits for a low level instead of a falling edge
mutate sent_rx_level sent_rx 's/wait 0 edge 0/wait 0 pin 0 /'
must_fail sent_rx_level build/mut/sent_rx_level.pasm sent_rx 60 in_base=9 autopush=1 push_thresh=16

[ $fails -eq 0 ] && echo "all mutants caught" || { echo "$fails mutants NOT caught"; exit 1; }
