#!/bin/sh
# batch.sh OUTDIR FIRST LAST [mksig options...] : generate and run seeds FIRST..LAST
cd "$(dirname "$0")/../.." || exit 1
out=$1; a=$2; b=$3; shift 3
pass=0; fail=0
s=$a
while [ "$s" -le "$b" ]; do
  python3 stranger/f02a/mksig.py "$out" "$s" "$@" > "$out/gen_$s.log" || { echo "gen $s failed"; cat "$out/gen_$s.log"; s=$((s+1)); continue; }
  if python3 stranger/kit/run_receive.py f02a "$out/sig_$s.txt" "$out/msgs_$s.json" $SLOW > "$out/run_$s.log" 2>&1; then
    pass=$((pass+1))
  else
    fail=$((fail+1)); echo "FAIL seed $s"; cat "$out/gen_$s.log"; tail -5 "$out/run_$s.log"
  fi
  s=$((s+1))
done
echo "pass $pass fail $fail"
