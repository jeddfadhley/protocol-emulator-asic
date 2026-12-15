#!/bin/sh
# Random and corner tests: sh sweep.sh FIRST_SEED LAST_SEED [extra gen.py options]
cd "$(dirname "$0")/../.."
A=$1; B=$2; shift 2
fail=0
for s in $(seq $A $B); do
  d=.tmp/sw$s
  python3 stranger/f11a/gen.py $d $s "$@" >/dev/null || { echo "gen $s failed"; fail=1; continue; }
  out=$(python3 stranger/kit/run_receive.py f11a $d/SIGNAL.txt $d/MSGS.json ${SLOW:+--slow $SLOW})
  if [ $? -ne 0 ]; then echo "seed $s FAIL $*"; echo "$out"; fail=1; else echo "seed $s ok $(echo "$out" | grep reads)"; fi
done
exit $fail
