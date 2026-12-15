#!/bin/sh
# run.sh SEED CORNER [run_receive args]: generate a signal (GAP env honoured) and play it
cd "$(dirname "$0")/../.."
b=$(python3 stranger/ir_rc5/gen_signal.py .tmp/sig "$1" "$2")
shift 2
python3 stranger/kit/run_receive.py ir_rc5 $b.txt $b.json "$@" > $b.out 2>&1
echo "== $b $*"; cat $b.out
