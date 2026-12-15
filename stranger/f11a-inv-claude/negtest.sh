#!/bin/sh
# Invalid captures: the receiver must return exactly the messages before the
# error (what gen.py's spec decoder returns). U = 80 (S = 1280: window +-20),
# no jitter; message 1 (0-based) is the one that is broken.
cd "$(dirname "$0")/../.."
M='[[1,2,3],[18,197],[255,0,7,9]]'
run() {
  python3 stranger/f11a/gen.py .tmp/neg 7 --msgs "$M" --rate 1 --jitter 0 --invalid-ok "$@" | head -1 | tr '\n' ' '
  python3 stranger/kit/run_receive.py f11a .tmp/neg/SIGNAL.txt .tmp/neg/MSGS.json | grep -E "right|BROKEN" | tr '\n' ' '
  echo "  <- $*"
}
run --unit 80                              # valid
run --unit 80 --move 1 1 20                # run 1 = 8U + U/4: valid
run --unit 80 --move 1 1 21                # run 1 too long: staircase error
run --unit 80 --move 1 1 -21               # run 1 too short
run --unit 80 --move 1 2 21                # run 2 (4U) too long, run 3 short
run --unit 80 --move 1 3 -21               # run 3 short
run --unit 80 --move 1 4 21                # run 4 long, S changes
run --unit 37.5                            # S = 600: valid
run --unit 37.4                            # S = 598: error
run --unit 168.75                          # S = 2700: valid
run --unit 168.8                           # S = 2701: error
run --unit 80 --move 1 6 80                # a digit moves one unit: CRC error
run --unit 80 --move 1 6 40                # digit edge at a half unit
run --unit 80 --move 1 6 25                # digit outside its window (ours: nearest)
run --unit 80 --move 1 -1 -150             # end pulse too short
run --unit 80 --move 1 -1 45               # end pulse 6.5U+
run --unit 80 --move 1 0 -1000             # message starts too soon (gap)
