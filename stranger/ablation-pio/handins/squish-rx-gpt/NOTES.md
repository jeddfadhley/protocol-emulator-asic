# SQUISH receive

**Claimed grade — pass** for the valid-message judging task. The engines
recover timing, validate the signal, decode bits, assemble bytes and
delimit messages. The host collects whole bytes between delimiters from
engine 0 and reports firmware errors. It never reads DATA.

| Engine | Program | Words |
| --- | --- | ---: |
| 0 | `decode.pasm` | 32 |
| 1 | `validate.pasm` | 32 |
| 2 | `edges.pasm` | 29 |
| Total | | 93 |

These would **not** fit one shared 32-word memory. Each starts at origin 0
in its own memory and runs every clock. Only input pin 8 is used.

## Timing and decoding

I would have used `wait any edge`, TIME and subtraction to measure spacings,
and a wait timeout to find the end. Instead, engine 2 chooses the opposite
level from the initial idle level and alternates level waits. It checks
persistence and sets flags 0 and 1 at +18 and +19 clocks from each
synchronized flip. Separate flags let both consumers auto-clear their own
waits, which complete at +19 and +20. The synchronizer latency cancels
between flips. Realigning at every flip prevents jitter from accumulating.

Engine 0 tests for the opposite level at +41, +46, ..., +81. Both polarities
take five clocks per miss. X starts at 8, so the first hit leaves X = 16 − n.
Even the longest path after a hit returns to the flag wait before the next
strobe, assuming FIFO space.

Y holds (16 − p) modulo 8. Zero expects a reference or snap, including at
startup. Both walls map to zero with `out y, 3`. Otherwise X = Y − 1 gives
a one, and X − 2 = Y − 1 gives a zero. Decrements and equality tests suffice.
Left-shifting IN with autopush at eight produces MSB-first bytes. If no
flip arrives by +81, engine 0 requires Y nonzero and pushes 0xffff as a
delimiter. A missing snap or lone flip fails this test.

Engine 1 requires the old level at 5n − 2 and tests for the new level at
5n + 1 for each candidate n. This admits all three legal positions and
rejects the two intervening positions. After a miss at +81 it checks for
continued idle through +249. Both paths clear flag 4 at +256. Engine 2
sets that flag at +23 after each flip, including the next start even at
minimum gap.

There is one snap per wall. Thus the non-wall count equals the payload
bit count plus one reference. Engine 1 counts down from 129 for each
non-wall symbol and flags underflow. At the end it compares the low
three bits with the count shifted right seven places. After a reference
the count is 0..128. Equality holds only for 0, 8, ..., 120, exactly the
allowed complete byte lengths. Flags 5, 6 and 7 latch errors in engines
2, 1 and 0 respectively.

## Host and interpretation

* The host drains the FIFO by STATUS level. The 640-clock normal poll
  period includes bus time. Between messages it waits at least 800 clocks
  after an empty poll and spreads idle polls across long captures. One
  write clears the error flags during the lead. Of 16k + 64 fixed reads,
  it reserves k delimiters, one calibration read, two flag reads and a
  final status. Each payload byte pays for its pop and three extra polls.
* The last level persists after capture. To collect the firmware's tail
  indication at the boundary I used `info["clocks"]` as passed by
  `rxcommon.run`, including the 2,000-clock lead. A sample at i reaches
  the instructions at i + 3 in the model, including one clock for the
  bench drive update. The +256 clear is visible at i + 260. Thus the
  host samples flag 4 at end + 10, counting the flip itself toward 250.
  It reads sticky errors again after the pipeline drains.
* TASK gives no invalid-capture return format. I chose `ValueError` for a
  firmware error. The runner treats exceptions as failures, so I checked
  malformed captures separately from valid-message scoring.

## Verification

From the repository root I used these commands and repeated the receive
runner without `--slow 220`.

```sh
d=stranger/squish-rx
python3 "$d/sender.py" examples
python3 stranger/kit/pio_check.py stranger/kit/run_receive.py squish-rx "$d/SIGNAL.txt" "$d/MSGS.json" --slow 220
python3 "$d/reject.py"
```

The sender walks lengths from 12, includes a snap even after a final wall,
and flips bit 16 at each boundary. All 11 cases matched exactly at both
speeds. Both rule checks passed in all 22 runs.

| Sender arguments | Coverage |
| --- | --- |
| `examples` | Both timing examples, mixed bytes, repeated walls and long alternating patterns |
| `-1 3`, `0`, `1 5` | All 256 byte values in order in 16-byte messages, every spacing early, nominal or late respectively |
| `short 7`, `dense` | Sixteen one-byte or sixteen 16-byte messages with short symbols, early jitter and 250-clock gaps |
| `random 231`, `random 512`, `random 27` | Every message size 1..16 shuffled, independent jitter from −1 to +1 and gaps drawn from 250..5000 |
| `long 1` | Sixteen mixed short and long messages with 10,000-clock gaps |
| `still` | All high, zero messages. The runner rejects an all-zero file before setup. |

This covers both idle levels, all nine lengths, the 39 and 81 clock
extremes and the minimum tail. The dense slow run used 426 of 1,344 reads
and one of 336 writes. The long-gap slow run used 310 of 564 reads and
one of 141 writes.

`reject.py` checked for the specific exception and a clean plain-PIO
report on 100 malformed captures. All were rejected. Cases include ±2
clocks on each symbol of the 0xf0 example, illegal gaps through 249,
wrong reference, transition and snap, missing final snap, length errors
and short tails. It exercises both initial levels and includes slow reads
on short tails.

## Manual feedback and limits

* ISA §2.1 and §3 “Event flags” specify the timing I needed. The hard
  part was budgeting the flag delay and both branch paths while keeping
  the sample grids identical. Programming “Autobaud” relies on TIME. A
  worked example of polling with another engine rearming the loop would
  have helped here.
* Programming “Test bench” gives total access durations. I could not find
  the exact clock within an RTL bench call when FLAGS is sampled. For the
  model I used the pre-read, load and commit order in `sw/pemu/bench.py`
  and measured access times in the lead. For equal-cost SPI reads and
  writes I start the flag read at the boundary, so a short tail within
  the SPI snapshot latency can escape detection. I did not run RTL.
  The slowed model adds delay before the transaction.
* Gaps have no upper bound. With finite polls, a four-word FIFO and no
  host interrupt, there is no guarantee for an arbitrarily long quiet
  capture containing a burst at an unknown time. The host caps its polls.
  Very long gaps can force polls too far apart to drain a subsequent burst.
* The persistence checks sample at selected ticks. Multiple malformed
  flips close enough to cancel between checks can escape detection.
  I did not establish exhaustive rejection of arbitrary glitch trains.
