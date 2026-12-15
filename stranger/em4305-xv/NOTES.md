# EM4305 downlink receiver

I claim **pass** for all five commands on valid signals as specified in TASK.md.
The host reads complete fields from engine 1, names the command, and joins
two 16-bit halves for data. It never samples the pin or times a bit.

| Program | Engine | Assembled instructions | Job |
| --- | --- | ---: | --- |
| `carrier.pasm` | 0 | 18 | Count carrier cycles, classify stops, deliver bits |
| `fields.pasm` | 1 | 48 | Track frame length, consume check bits, assemble fields |

Both counts are from `len(assemble_file(...))`. Both programs fit in their
own first page. The engines start together at CLKDIV 7, or 8 clocks per tick.
Neither program writes any pin or direction.

## Timing argument

Engine 0 waits for the first high on absolute pin 8 (ui_in[0]). From a rise
it waits for low, then high, 32 times. Reaching the 32nd subsequent rise
completes a one. The same rise starts the next bit. A zero has only 17–21
cycles before a stop, so the wait for high will time out first. The return
of the carrier after that stop starts a fresh count. Counting actual cycles
avoids accumulating frequency error during runs of ones.

* A cycle takes 396.04–404.05 clocks approximately. Even allowing 4 clocks
  of relative edge jitter and one clock of rounding, each high and ordinary
  low lasts over 153 clocks. The longest path from observing high to waiting
  for low takes 10 ticks (80 clocks, after a zero). Divider phase adds at
  most 7 clocks. The input synchronizer delays both edges alike.
* Ordinary lows last under 248 clocks. TIMEOUT 124 traps on the 125th
  unsuccessful evaluation, 1,000 clocks after observing low. A zero's
  field stop alone lasts over 7,100 clocks. The sticky timeout indicator
  is expected on engine 0 and does not inhibit subsequent traps.
* After trapping, X measures the remaining wait in ticks with
  `mov x, ~time` and `mov x, x + time`. The comparison with Y = 1,500 puts
  the total low threshold near 13,000 clocks. Including the last carrier
  low, a zero stays low for less than 10,000 clocks. Even 50 FC of first
  field stop (FFS) exceeds 19,790 clocks. Both intervals fit easily in
  16-bit tick arithmetic, including when TIME wraps. At final power-off
  the wait for the return of the field simply stays stalled.

An FFS sets flag 2, enabling bit delivery. Engine 0 writes the value to
flag 1 before setting flag 0. Engine 1 consumes flag 0 with a clearing WAIT
and tests flag 1 without clearing it. The next bit is at least about 12,600
clocks away. Engine 1 takes fewer than 20 ticks between waits with FIFO
space available. It clears flag 2 after the last bit. This lets a read end
on parity one, with the 32nd rise provided by the following steady field.

## Field and host decisions

I took the command strings literally in transmission order. With C0 in bit
0 the codes are read 1, write 2, protect 3, login 4 and disable 5. Engine 1
shifts right, padding command and address with high zeros. It skips each
row parity and pushes a data word after every two rows. I assumed valid
frames because TASK.md defines no corrupt input or rejection behavior.
The parser consumes the start, reserved, parity and final bits by position
without validating them. It receives the actual disable data too.

The largest frame emits four words, equal to the RX FIFO capacity. The host
polls after at most 100,000 clocks of waiting, then pops exactly the reported
level. Even a status read plus four pops at about 220 clocks each takes
only about 1,100 more clocks. The shortest steady field between frames is
over 130,000 clocks. This leaves room to drain one frame before the next,
including words arriving just after a status snapshot. All payload words
are available before the final steady field ends.

For k frames, budget at most (600 + 3,225 k) carrier cycles, since
3,225 = 60 + 57 × 45 + 600. I allowed 405 clocks per cycle and 10,000
clocks for the lead and initial delay. The host polls until the recording
ends or this upper bound is reached, whichever comes first. TASK.md does
not specify the length of any low tail after field shutoff. The bound
limits polling to 3 + 14 k status reads, plus at most 4 k FIFO reads.
Even a read-only stream allows 64 + 20 k reads. There are no receive-time
writes.

## Manual feedback

* In docs/programming.md, “Host side” shows register writes and the raw
  Core. I needed sw/pemu/hostapi.py for the async bench methods, especially
  the distinction between `setup` and `start` and how to poll a level
  without a tight drain loop. A short asynchronous RX example would help.
* In docs/isa.md §2.4 and §3 “PUSH / PULL”, the sentence about clearing
  the ISR after PUSH took some care to interpret. I read “does nothing”
  for a below-threshold `push iffull` as preserving both bits and count.
  Receiving nonuniform pairs of bytes tested this interpretation.
* The important details for timing were spread across §2.2, §2.5 and §3
  “Event flags”. TIMEOUT counts stalled evaluations, a positive flag WAIT
  clears its flag, and SKIP only tests it. I used separate value and ready
  flags so sampling the value twice is safe.

## Checks

I used `sender.py` to construct carrier edges on bit 16 of the runner's
signal. It encodes the command strings in the order printed in TASK.md,
adds even parity by group and by column, and rounds the edges of an
accumulated carrier phase to clock indices. It jitters each edge after the
first by a random integer from −2 to +2 clocks (seed 4305).

To repeat a run from the repository root, substitute the case name below
and omit `--slow 220` for normal host speed.

```sh
python3 stranger/em4305/sender.py fast
python3 stranger/kit/run_receive.py em4305 stranger/em4305/SIGNAL.txt stranger/em4305/MSGS.json --slow 220
```

* `fast` uses 126.25 kHz, 40% duty, 24 µs startup, 330 FC steady,
  50 FC FFS, and zeros of 17 FC on and 18 FC off.
* `slow` uses 123.75 kHz, 60% duty, 80 µs startup, 600 FC steady,
  60 FC FFS, and zeros of 21 FC on and 24 FC off.
* `mixed`, `reads` and `smoke` use 125 kHz, 50% duty and randomized
  intervals. For each zero I varied each duration by up to one FC from
  its frame's setting, within the specified bounds.
* The seven-message cases cover all commands, both read endings,
  all-zero and all-one data, and asymmetric byte patterns. The read sweep
  uses addresses 0 through 15. The smoke pair includes the example write.

| Case | Host delay added | Exact messages | Reads / limit |
| --- | ---: | ---: | ---: |
| smoke | 0 | 2/2 | 23 / 120 |
| smoke | 220 | 2/2 | 23 / 120 |
| fast | 220 | 7/7 | 72 / 284 |
| slow | 220 | 7/7 | 89 / 284 |
| mixed | 0 | 7/7 | 81 / 284 |
| reads | 220 | 16/16 | 97 / 384 |

All six runs reported rules OK and zero receive-time writes. These were
reference model runs. I had no RTL run or hidden signals. I added the
low-tail polling bound during testing, checked that all five signals end
before it, and reran smoke with the slow host after that change. Separately
I tested the host with a synthetic FIFO in 60 cases with a long idle tail,
varying polling phase, access latency and frame count. All returned the
expected fields within the read bound.

The generated signal and message pairs used here are in `cases/`, named
by case with extensions `.txt` and `.json` respectively.
