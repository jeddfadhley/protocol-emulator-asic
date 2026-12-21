#!/bin/sh
set -eu
export PYTHONDONTWRITEBYTECODE=1
d=stranger/f04a
if [ "$#" = 0 ]; then
    set -- example tiny short dense stuff lo hi windows fast slow random sweep
fi
for name in "$@"; do
    echo "$name"
    python3 "$d/sender.py" "$name"
    python3 stranger/kit/ablation_check.py stranger/kit/run_receive.py f04a "$d/test.txt" "$d/test.json" --slow "${SLOW:-0}"
done
