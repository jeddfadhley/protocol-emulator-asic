#!/bin/sh
# Gap calibration: 3 messages, no jitter, gap G between them.
cd "$(dirname "$0")/../.."
for G in "$@"; do
  for U in 40 160; do
    python3 stranger/f11a/gen.py .tmp/gap 5 --count 3 --unit $U --rate 1 --jitter 0 --gap $G --invalid-ok | tr '\n' ' '
    python3 stranger/kit/run_receive.py f11a .tmp/gap/SIGNAL.txt .tmp/gap/MSGS.json | grep -E "right|rules" | tr '\n' ' '
    echo " G=$G U=$U"
  done
done
