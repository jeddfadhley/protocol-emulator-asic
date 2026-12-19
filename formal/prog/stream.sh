#!/bin/sh
# Bounded proof of the added program uart_rx_stream against the 8N1 receive
# spec, for NF frames back to back (formal/prog/uart_rx_stream_spec.v).
# Pre-registration and results: test/uart-rx-stream-formal/.
#
# Usage: formal/prog/stream.sh <job> [solver]
#   jobs (each prints a PASS/FAIL line; see PREREG.md for which must pass):
#     prove   NF FAST10 SLOW10 GAP [prog]  BMC to the stream's deadline
#     cover   NF FAST10 SLOW10 GAP STOP    the end of one concrete stream is reached
#     control NF FAST10 SLOW10 GAP prog    must FAIL with a protocol assertion
# prog: `stream` (sw/programs/added/uart_rx_stream.pasm, TIMEOUT 15),
# `shipped` (sw/programs/uart_rx.pasm) or a path to a .pasm file
# (TIMEOUT 15). DL (default 400): the deadline, clocks after the last start edge.
set -e
cd "$(dirname "$0")/.."
. ./counterexample.sh
job=$1 NF=$2 F=$3 S=$4 G=$5 X=${6:-stream}
SOLVER=${7:-${SOLVER:-yices}}
DL=${DL:-400}
mkdir -p build/stream
# depth: config + start window + the latest last start + the deadline + 2
depth=$(python3 -c "
import math
hi=lambda k: math.ceil(32*k*1000/(1000-$S))
print(12 + 1 + 8 + ($NF-1)*(hi(10)+$G) + $DL + 2)")
# the cover's pinned stream (uart_rx_stream_spec.v, COVER_STOP): frame f's
# edge 10 is at the late end of its window for odd f, the early end for even
# f; it reaches its deadline at step 13 + its last start + DL. The cover is
# checked from 10 steps before that (fixed 18 Dec: it was depth - 40, which
# is after that step for 4 frames; see RESULTS.md).
cskip=$(python3 -c "
import math
lo=(32*10*1000)//(1000+$F); hi=math.ceil(32*10*1000/(1000-$S))
print(13 + sum((hi if f % 2 else lo) + $G for f in range($NF-1)) + $DL - 10)")
case "$job" in
    cover) prog=stream; stop=$X ;;
    *) prog=$X; stop= ;;
esac
case "$prog" in
    stream) src=../sw/programs/added/uart_rx_stream.pasm; gen="timeout=15" ;;
    shipped) src=uart_rx; gen= ;;
    # the controls' planted bugs (each must make the proof FAIL)
    rearm79) # the start wait re-armed at tick 79 (as in uart_rx), not 77
        src=build/stream/rearm79.pasm; gen="timeout=15"
        sed 's/^    jmp pin, good  /    jmp pin, good [2]/' ../sw/programs/added/uart_rx_stream.pasm > $src ;;
    early) # frame 0's data sampled 4 ticks early (start of each bit)
        src=build/stream/early.pasm; gen="timeout=15"
        sed 's/^    set x, 6         \[10\]/    set x, 6         [6]/' ../sw/programs/added/uart_rx_stream.pasm > $src ;;
    *) src=$prog; gen="timeout=15" ;;
esac
case "$prog" in rearm79|early)
    cmp -s ../sw/programs/added/uart_rx_stream.pasm $src && { echo "mutation $prog did not apply"; exit 1; }
    diff ../sw/programs/added/uart_rx_stream.pasm $src || true ;;
esac
tag=$(basename "$prog" .pasm)
name=${job}_${tag}_n${NF}_f${F}_s${S}_g${G}${stop:+_stop$stop}
python3 prog/gen.py "$src" build/stream/$name.vh clkdiv=3 in_base=11 jmp_pin=11 in_right=1 $gen > /dev/null
defs="-DNF=$NF -DFAST10=$F -DSLOW10=$S -DGAP=$G -DDL=$DL -DPROG_VH=\"$name.vh\""
[ -n "$stop" ] && defs="$defs -DCOVER_STOP=$stop"
# The encoding of formal/deep/terminal.sh: the engine and FIFO are read as
# plain RTL (their own internal assertions are separate theorems in
# formal/run.sh), flattened, memories mapped (the ROM becomes logic). This
# is what makes depths past 400 clocks practical.
yosys -q -p "read_verilog ../src/pe_fifo.v ../src/pe_engine.v; read_verilog -formal $defs -I build/stream prog/uart_rx_stream_spec.v; prep -top uart_rx_stream_spec -flatten; memory_map; opt -full; async2sync; dffunmap; write_smt2 -wires build/stream/$name.smt2"
log=build/stream/$name.log
t0=$(date +%s)
echo "== $name: depth $depth, solver $SOLVER, start $(date -u +%FT%TZ)"
set +e
case "$job" in
    prove|control)
        yosys-smtbmc -s "$SOLVER" --noprogress -t "$depth" --presat --dump-vcd build/stream/$name.vcd build/stream/$name.smt2 > $log 2>&1 ;;
    cover)
        # the concrete stream ends at a known step: skip the early steps
        yosys-smtbmc -s "$SOLVER" --noprogress -c -t "$cskip:$depth" --presat build/stream/$name.smt2 > $log 2>&1 ;;
esac
rc=$?
set -e
secs=$(( $(date +%s) - t0 ))
tail -3 $log
case "$job" in
    prove)
        if [ $rc -eq 0 ] && grep -aq 'Status: PASSED' $log; then echo "PASS $name (${secs} s)"
        else echo "FAIL $name (${secs} s, rc $rc)"; exit 1; fi ;;
    cover)
        if [ $rc -eq 0 ] && grep -aq 'Status: PASSED' $log && grep -aq 'Reached cover' $log; then echo "PASS $name (${secs} s)"
        else echo "FAIL $name (${secs} s, rc $rc)"; exit 1; fi ;;
    control)
        if [ $rc -eq 0 ]; then echo "FAIL $name: NOT CAUGHT (${secs} s)"; exit 1
        elif found_counterexample "$rc" "$log" && grep -aq 'Assert failed in uart_rx_stream_spec:' $log; then
            grep -a 'Assert failed in' $log | head -1
            echo "PASS $name: caught (${secs} s)"
        else echo "FAIL $name: no protocol counterexample (${secs} s, rc $rc)"; exit 1; fi ;;
esac
