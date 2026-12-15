#!/bin/sh
# Sweep the receiver over the spec's timing range (run from the repository root).
# Usage: sh stranger/f13a/sweep.sh [extra run_receive args, e.g. --slow 220]
D=.tmp/sweep
pass=0; fail=0
run() {
  name=$1; shift
  python3 stranger/f13a/gen.py $D/$name "$@" > /dev/null || { echo "GEN FAIL $name"; fail=$((fail+1)); return; }
  if python3 stranger/kit/run_receive.py f13a $D/$name/SIGNAL.txt $D/$name/MSGS.json $EXTRA > $D/$name.out 2>&1; then
    pass=$((pass+1))
  else
    fail=$((fail+1)); echo "FAIL $name $*"; tail -4 $D/$name.out
  fi
}
EXTRA="$*"
for s in 1 2 3 4 5 6 7 8; do run rand$s --seed $s; done
for r in 0.97 1.03; do
  for j in short long rand; do
    run c_${r}_$j --seed 11 --rate $r --jitter $j --gap min --lens max --msgs 16
  done
done
for s in 21 22 23 24; do run err$s --seed $s --errors 1.0; done
run err_slow --seed 31 --errors 1.0 --rate 0.97 --jitter short --lens max --msgs 16 --gap min
run err_fast --seed 32 --errors 1.0 --rate 1.03 --jitter long --lens max --msgs 16 --gap min
run zero_slow --seed 41 --lens zero --msgs 16 --rate 0.97 --jitter short --gap min
run zero_fast --seed 42 --lens zero --msgs 16 --rate 1.03 --jitter long --gap min
run zero_err --seed 43 --lens zero --msgs 16 --rate 0.97 --jitter rand --gap min --errors 1.0
for s in 51 52 53 54 55 56; do run mix$s --seed $s --errors 0.3; done
echo "pass $pass fail $fail"
