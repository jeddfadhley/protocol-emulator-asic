# TLC5620 receiver

**Claimed grade — pass.** Engine 0 runs `receiver.pasm`, **10 instructions**
(assembled length 10, wrap bottom 1, top 9). The host collects one RX word
per LOAD and splits bits 10–9, 8 and 7–0 into dac, rng and value. There are
no pin writes, side-set outputs or other engines involved.

## Timing argument

One tick is 20 ns. I use the synchronized inputs throughout. The two-clock
delay in ISA §1 applies equally to CLK, LOAD and DATA. All times below are
relative to when the engine sees a transition.

* With LOAD high, `wait 1 gpio 8` sees CLK rise. One tick later `jmp pin`
  tests LOAD. The low wait starts at rise + 2, before even a 3-tick high
  ends. It completes on the fall. `in pins, 1` samples DATA at fall + 1,
  inside the 3-tick hold time. This corresponds to the pad value one
  clock after the pad fall.
* Free wrap puts `wake !pin` at fall + 2 and the next high wait at
  fall + 3. This catches both the earliest CLK rise and the earliest
  LOAD assertion, including a level already present on the first wait
  tick. No timeout is needed for a pause between bytes.
* On a LOAD fall, the branch sees LOAD low at +1. The ISR has shifted
  left once per falling CLK. Copying it to OSR and shifting 11 bits out
  to ISR with OUT_RIGHT removes any five leading bits. PUSH at +4 clears
  the ISR. The engine waits for LOAD high at +6, well within the 13-tick
  minimum pulse. The next CLK wait starts at release + 2, before the
  minimum 3-tick gap expires. LDAC is fixed low, so LOAD alone defines
  the update.

## Host budget

Consecutive LOAD falls are separated by at least 522 clocks. This counts
13 low, 3 to CLK rise, 3 high, 10 more cycles of at least 50 and 3 to
LOAD. A delayed LOAD on the previous word makes this bound attainable.

The host reads STATUS, drains the reported RX level, and waits 800 clocks
only on empty. At 223 clocks per access, a push just missed by an empty
poll waits at most 800 + 3 × 223 = 1469 clocks through the first pop.
At most three words have arrived in that time, within the four slots.
While data remains queued, a pop takes at most two accesses (446 clocks)
including a possible status check. This keeps up even at minimum spacing.

For N words, allow 2,000 lead clocks, 2,000 initial idle, and at most
16 × 600 + 500 + 500 + 100 + 1,000 = 11,700 clocks per word including
framing and gaps. Allow another 10 clocks for the last push. Empty polls
are at least 800 clocks apart, so even 7 + 15N empty polls plus at most
2N successful status and FIFO reads fit the 64 + 24N budget. Receive
makes zero writes and returns after collecting the expected count.

## Checks

I generated the waveforms from TASK.md, checked their edge spacings,
DATA setup and hold, framing and payloads separately, and used
`stranger/kit/run_receive.py` at both host speeds. All lists matched
exactly in order and every run reported rules OK. These are model tests,
including simulated SPI delay. I did not run RTL or the hidden test.

| Generator mode | Words | Normal reads | Reads with --slow 220 | Read limit |
| --- | ---: | ---: | ---: | ---: |
| example | 1 | 7 | 6 | 88 |
| fast | 2048 | 4877 | 3993 | 49216 |
| narrow | 64 | 178 | 133 | 1600 |
| slow | 16 | 263 | 207 | 448 |
| mixed | 128 | 1054 | 827 | 3136 |

* `example` sends DAC 2, range 1, value 200. `fast` sends every possible
  payload in 11 clocks of the serial interface at 1 MHz, one word per
  550 chip clocks.
* `narrow` alternates 11 and 16 pulses at 1 MHz, covers all 32 prefixes,
  60 ns high and low extremes, and LOAD falls as close as 522 clocks.
* `slow` uses 16 pulses, 12 µs cycles, an extra 10 µs between bytes,
  10 µs to LOAD, 2 µs LOAD low, 20 µs between release and first rise,
  and 40 µs initial idle. The fast runs use the corresponding minima
  including 20 µs initial idle.
* `mixed` varies period, duty, cycle stretching, DATA placement, byte
  pause and LOAD timing with a fixed seed. The tests include DATA changes
  at the 60 ns setup and hold limits. Timing coverage samples the range
  and its endpoints. Only the payload sweep is exhaustive.

To repeat from the repository root, replace `narrow` with any table entry.

```sh
d=stranger/tlc5620
python3 -B "$d/generate.py" narrow
python3 -B stranger/kit/run_receive.py tlc5620 "$d/signal.txt" "$d/msgs.json"
python3 -B stranger/kit/run_receive.py tlc5620 "$d/signal.txt" "$d/msgs.json" --slow 220
```

## Manual feedback and decisions

* The trickiest part was choosing a wait. Programming, “Tips” suggests
  re-locking with an edge wait. ISA §3 “WAIT sources” requires seeing
  both levels during that wait, and the edge index only reaches offsets
  0–7. CLK is offset 15 from DATA. I chose paired absolute GPIO level
  waits so the earliest rise can coincide with the first evaluation.
  ISA §2.5 explains why the armed LOAD test survives the stall.
* Programming, “Host side” shows register writes. I found the async
  setup, start, status and pop methods and the distinction between
  engine number and enable mask in `sw/pemu/hostapi.py`. An async RX
  example with a bounded status poll rate would have helped.
* I assumed valid frames per TASK.md and used LOAD as the sole frame
  delimiter. I interpreted the extra byte pause as added low time for
  testing. The firmware depends only on the minimum pulse widths and
  DATA stability, so it also handles a stretched high.
