# RC-5 extended (RC-5X) receiver on Chronium — notes

## Claimed grade

**pass.** The firmware finds the edges, times every run, recovers the
bi-phase bits and assembles each frame into one 13-bit word:
`[12]` command bit 6 (already the inverse of S2), `[11]` toggle,
`[10:6]` address A4..A0, `[5:0]` command C5..C0. The host only splits that
word with shifts and masks and joins command bit 6 to C5..C0
(`command = (w>>12 & 1) << 6 | (w & 63)`).

## Programs

| File | Instructions | Engine |
|------|-------------:|--------|
| `rc5_rx.pasm` | 36 | engine 0, CLKDIV 49 (1 tick = 1 us) |

## How it works

- Input ui_in[0] = engine pin 8 (`IN_BASE` = `JMP_PIN` = 8). The firmware
  never drives a pin: no `set`/`out pins`/side-set, and `PIN_OE` stays 0.
- Each run between edges is timed with `mov x, ~time` / `mov x, x + time`
  and classified with `skip x<y` against Y = 1300 us. TASK.md gives short
  runs as 650–1162 us and long runs as 1450–2140 us, so the margin is
  about 140 us either side. The threshold is absolute, so it works for
  every bit time in ±10 % with no per-frame clock recovery.
- The state machine is the usual one. A frame starts at the falling edge
  in the middle of S1. From a mid-bit edge, a long run lands on the next
  mid-bit edge. A short run lands on a bit boundary and has to be followed
  by a second short run (short then long is an error, and the firmware
  resyncs). After each mid-bit edge the pin level is the bit's second
  half: for S2 the raw level is taken (that is command bit 6 = 1 − S2), and
  for the other 12 bits the inverted level is taken (`mov x, ~pins`,
  `in x, 1`). The OSR count (`PULL_THRESH` 12) counts the 12 bits.
- Frame start / resync: a falling edge counts as a frame start only after
  the line has been high for 3 ms (`TIMEOUT` 3000 ticks on
  `wait 0 pin 0 timeout`; the trap handler is the single instruction
  `set x, 1` just before that wait, so a falling edge during the trap
  cannot be missed). X = 1 is set by the host at start-up because the
  line is idle then. Waits inside a frame have the same 3 ms timeout, so a
  broken frame never hangs the receiver. Frames are ≥ 80 ms apart, and the
  longest run inside a frame is 2.14 ms.
- Output: `push` into the RX FIFO. RX DMA channel 0 (short form, COUNT
  255 = forever, a ring at RAM words 0–127) moves each word into packet RAM
  at once, so a slow SPI host can never make the FIFO overflow. After the
  signal ends (plus 4 ms), the host reads `DMA0` once to see how many words
  arrived, writes `RAM_ADDR` once and reads the words. That is 1 + 7 = 8
  reads (limit 232) and 1 write (limit 58).

## How I checked it

The only test tool is `stranger/kit/run_receive.py`, on the reference
model. I wrote `gen_signal.py` from TASK.md alone. It makes 7 frames with
held-key repeats (identical frames, same toggle) and toggles that flip
between keys; addresses run 0..31 and commands 0..127, so both S2 values
occur. The first frame starts 0.2–10 ms into the signal and frames start
64 T apart. Every low burst starts on the half-bit grid and ends between
−5 and +6 carrier periods (T/64) from it, so the following high run
shrinks or grows by the same amount. Corners:

- `fast_short` / `fast_long`: T = 1.600 ms, every burst −5 / +6 periods
  (gives the 650 us shortest run and the 1450 us shortest long run).
- `slow_short` / `slow_long`: T = 1.956 ms, −5 / +6 periods (gives the
  1162 us longest short run and the 2140 us longest long run).
- `jitter`: T at a random extreme for each frame, each burst at −5 or +6
  at random.
- `random`: T uniform over ±10 %, distortion uniform over −5..+6.

`run.sh SEED CORNER [--slow 220]` generates a signal and plays it. `GAP=18`
in the environment puts frames 18 T apart instead of 64 T, so a run takes
about 3 minutes instead of 10; that is still ≥ 7 ms of idle, more than the
firmware's 3 ms rule.

Results. Each run has 7 messages and used 8 reads and 1 write:

- Real spacing (64 T): fast_short, fast_long (first frame at 0.2 ms,
  `--slow 220`), slow_short (`--slow 220`), slow_long, slow_long (first
  frame at 10 ms, `--slow 220`), jitter (`--slow 220`), random ×3: all 7/7.
- 18 T spacing: random ×6, jitter ×4, fast_short, fast_long (first frame
  at 0.2 ms): all 7/7.
- One bug was found and fixed. In the first version the program started at
  the instruction that clears X ("idle seen"), so a first frame less than
  3 ms after start-up was ignored. A fast_long run whose first frame came
  at 1.0 ms got 6/7. Now the program starts at the idle wait, with X = 1
  from the host, and the trap handler is the last instruction and wraps
  into that wait. setup() also lets the firmware watch the idle line for
  5 ms. After the fix, the 0.2 ms first-frame runs pass.

So the whole timing range of TASK.md is covered at its corners: bit time
1.600 and 1.956 ms, and burst distortion −5 and +6 carrier periods. That
includes the 650 / 1162 us short runs and the 1450 / 2140 us long runs.
All checks are on the reference model only; I have no RTL here. `--slow
220` shows the host side does not depend on SPI speed, which is expected
because DMA empties the FIFO.

## What was hard, missing or unclear in the manual

- isa.md 2.2 (wait timeouts): there is one trap address for every timed
  wait, and the handler cannot tell which wait timed out. I put the
  handler right before the idle wait, so it is one instruction long. That
  means a timeout inside a frame (impossible with a valid signal) is also
  treated as "idle seen".
- isa.md "Sources": it says `PINS` is "inputs rotated right by IN_BASE"
  under the `IN [7:5] and MOV [2:0]` heading, so I assumed `mov x, ~pins`
  rotates as well. I checked this in the model (`model.py`, the source list
  rotates `pin_in` by `in_base` for both).
- The short-form DMA register (isa.md 3a): reading `DMA0` gives ADDR[6:0],
  and I use it as a count of the words written. That works because the
  ring starts at 0 and 7 words is far below 128.
- I did not use the hardware Manchester line decoder (isa.md 2.6). The
  section describes the result ordering in great detail, but it is hard
  to see how it behaves with burst lengthening of ±9 % of a bit, a
  different rate in every frame and a first edge in mid-bit. Timing runs
  in firmware is simple and its margins are easy to check against
  TASK.md's run limits.
- programming.md refers to example programs (`nec_ir.pasm`,
  `dht22.pasm`) that are not here. The "Measure time" tip was enough.

## Decisions I was unsure about

- Calling `1 − S2` (command bit 6) a firmware job: the firmware stores the
  raw level after S2's mid-bit edge, which is already command bit 6, so the
  host never inverts anything.
- receive() waits for `info["clocks"]` + 200,000 clocks before it reads.
  The last frame's word is pushed microseconds after the last mid-bit
  edge, and the signal ends at or after the last frame.
- If the firmware ever produced more than 7 words, all of them would be
  returned (the host does not filter).
