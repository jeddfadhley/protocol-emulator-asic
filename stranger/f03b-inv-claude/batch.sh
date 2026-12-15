#!/bin/sh
# batch.sh FIRSTSEED LASTSEED [gen options...]: generate and run each seed
# (run from the repository root; SLOW="--slow 220" to slow the host port)
a=$1; b=$2; shift 2
fail=0
for s in $(seq $a $b); do
  d=.tmp/b$s
  mkdir -p .tmp
  python3 stranger/f03b/gen.py $d --seed $s "$@" > $d.gen 2>&1 || { echo "seed $s gen failed"; cat $d.gen; fail=1; continue; }
  if python3 stranger/kit/run_receive.py f03b $d/sig.txt $d/msgs.json $SLOW > $d.out 2>&1; then
    echo "seed $s OK $(cat $d.gen) $(grep 'host reads' $d.out)"
  else
    echo "seed $s FAIL $(cat $d.gen)"; cat $d.out; fail=1
  fi
done
exit $fail
