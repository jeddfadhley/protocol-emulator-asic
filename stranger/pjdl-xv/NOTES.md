# PJDL mode 1 receiver

**Claimed grade — pass.** Engine 0 runs `receive.pasm` (15 instructions,
one page). It reads only logical input 8, which is ui_in[0]. It finds
the pads, recovers bytes and marks frame ends. The host takes bits 7–0
as the byte, checks bit 8 for a valid FIFO word and closes the list when
bit 9 is set. It uses the requested message count only to stop collecting.

## Timing and decisions

I assumed the valid frames and initial idle specified in TASK.md. There
is no noise rejection or recovery from a malformed initializer. Three
high/low pairs consume the initializer. The next high belongs to the
first byte. From then on, the falling edge of each byte's pad is the
timing reference. A rising edge would be unreliable because bit 7 can
merge with the next pad.

With CLKDIV 49, each tick is 1 µs. From the tick that sees the fall,
the WAIT and two SETs take 32 + 32 + 2 ticks. IN and JMP take 22 ticks
each. Sample k is at 66 + 44k µs for k = 0 through 7. IN_RIGHT places
the first bit at bit 8 after eight samples. Shifting in eight flag bits
moves it to bit 0 and triggers a 16-bit autopush.

For duration scale s in [0.985, 1.015], the ideal sample center is
(66 + 44k)s µs after the ideal fall. Drift is at most 374 × 0.015 =
5.61 µs. Allow 2 µs relative edge jitter, up to 1 µs waiting for a tick
and 0.02 µs for clock rounding. The two input synchronizer clocks apply
to both the fall and the samples. Even the shortest ideal half-bit is
21.67 µs, leaving over 13 µs of margin. Timing starts fresh each byte.

At 418 µs the firmware tests for the next pad. Even the latest end of
bit 7 is within 396 × 1.015 + 2 = 403.94 µs of the observed wire fall.
The earliest next pad fall is at 512 × 0.985 − 2 = 502.32 µs. There is
ample time to push and return to WAIT by tick 420. If the byte was last,
the line is low at the test and stays low for hundreds more ticks before
the next initializer. This also works for the last frame with very little
recorded idle because playback continues holding the final low level.

## FIFO and host budget

I chose a valid flag because an empty FIFO returns zero (ISA §4) and
zero is legal data. Reading an empty FIFO cannot consume a concurrent
arrival. Reads are spaced by 20,000 clocks plus one access, about 20,223
clocks with slow SPI. Consecutive pushes are over 25,000 clocks apart
even allowing for jitter, tick phase and the different last-byte path.
One read per interval keeps up with the stream in a four-word FIFO.

For B bytes in F frames, through the last bit the maximum time in clocks
is approximately 2,000 + 25,984 B + 75,344 F including lead, initializers
and maximum idle. The final push takes under 2,000 more clocks. Allowing
for rounding and polling, reads are below 1.31 B + 3.8 F + 3, within
4 B + 16 F + 64. There are no receive-time writes.

## Manual feedback

The key details were in ISA §1 (pin mapping and synchronizer), §2.1
(delay starts on completion), §2.4 (shift direction and autopush) and
§3 (JMP tests the old counter). The distinction between waiting for a
level and waiting for an edge mattered here. The programming guide's
“Re-lock on every edge” tip would benefit from mentioning that a
transition already visible at the first WAIT evaluation can be missed.
I used level waits in a known phase, following ISA §3 “WAIT sources”.

The programming guide's “Host side” example uses raw writes. I looked
up the async setup, start and FIFO helpers in `sw/pemu/hostapi.py`.
An example showing a timed receive loop and the empty-read behavior
would have saved that lookup. No instruction behavior had to be guessed.

## Checks

I generated each wire trace from TASK.md, accumulating scaled durations
before rounding to 50 MHz clocks and moving only actual transitions. The
sender merges equal levels, including a high bit 7 followed by a pad.
The trace ends 100 clocks after the nominal scaled frame end.

- `basic` includes the task example at nominal timing and one-byte
  frames at both rate limits.
- `limits` pairs each of 0.985 and 1.015 with both signs of maximum
  jitter on pad falls and the opposite sign on data edges. It includes
  alternating bits, consecutive zeros and ones, and 50-byte frames of
  all 0xff and all 0x00. Extra idle includes both 0 and 500 µs.
- `mixed` uses seed 1926, independent jitter in [−50, 50] clocks,
  random per-frame scales and gaps, and lengths 1, 2, 7, 50, 3, 1, 13.

To reproduce from the repository root, run

```sh
d=stranger/pjdl/tests
for name in basic limits mixed; do
    python3 -B "$d/sender.py" "$name"
    python3 -B stranger/kit/run_receive.py pjdl "$d/$name.txt" "$d/$name.json"
    python3 -B stranger/kit/run_receive.py pjdl "$d/$name.txt" "$d/$name.json" --slow 220
done
```

All six reference-model runs returned the exact lists in order. The
runner reported rules OK and zero receive-time writes in every run.

| Trace | Frames correct at each speed | Reads | Reads with --slow 220 | Limit |
| --- | ---: | ---: | ---: | ---: |
| basic | 3/3 | 17 | 17 | 136 |
| limits | 6/6 | 186 | 184 | 688 |
| mixed | 7/7 | 120 | 118 | 484 |

The slow runs simulate SPI access time on the model. I did not run RTL
or the hidden judge.
