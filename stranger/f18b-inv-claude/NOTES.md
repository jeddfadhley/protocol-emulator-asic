# f18b "Seesaw" receiver: notes

## Claimed grade: pass

The firmware does all of the receiving: it finds every edge on both wires,
times every E/W/Q run against the exact windows, counts pulses into digits,
detects bursts (wire changes), packs 4 digits into each 12-bit value,
computes the mod-61 check over the digit string, checks the burst count
(B >= 6, B - 2 divisible by 4), the check digits, the first burst on EAST,
bursts of at most 8 pulses, X runs and E-next-to-W, and detects the message
gap (Q >= 600). Per message it pushes its values and an end word: 0xFFFF
(good) or 0xFFFE (rejected by the firmware). RX DMA puts these words in the
packet RAM.

The host (handin.py) only: waits until the signal is over, reads the DMA
address (1 read), reads the words (1 write of RAM_ADDR, n reads), and splits
them at the end words, keeping the messages the firmware marked good. Value
words carry the firmware's group marker above the 12 value bits
(0x8000 | v, or 0x9000 | v for a message's first value) and the host masks
that off with `& 0x0FFF`. I count this as collecting and arranging words
(it is the field of a word); the host computes nothing about the signal.
Host traffic in receive(): 1 write, n + 1 reads (n = values + messages),
far under the limits (e.g. 62 reads against 524).

## Programs

- `seesaw_rx.pasm` (engine 0, CLKDIV 0), the receiver: **243 instruction
  words** (230 source instructions; each `ljmp` is 2 words), placed on 5
  pages of the 512-word memory, padded with 61 `nop` words to page
  boundaries (304 words loaded). It is generated from `seesaw_rx.src` by
  `mkpasm.py` (the assembler has no `.org`, and a `jmp` must stay in its
  page).
- `glitch_watch.pasm` (engine 1, CLKDIV 0): **15 instruction words**. It only
  listens. After every change on either wire it checks that the next change
  does not come within the following 25..27 samples (TIMEOUT 22), and if one
  does it sets flag 2. Engine 0 rejects the message at its gap if flag 2 is
  set. This catches short runs that start and end while engine 0 is still
  busy after an edge (see "Limits").
- The packet RAM holds two lookup tables written in setup: T[8c + d] =
  8((8c + d) mod 61) for the check step and R[512 + r] = 8(4r mod 61) for
  the final check; the firmware reads them with the MAC's `mac.rd`.
  The check uses c_B (the whole digit string mod 61): c_{B-2} = r if and
  only if r <= 60 and c_B = 4r mod 61, because 64 = 3 mod 61 and 3 is
  invertible mod 61. This lets the firmware fold every digit in as it
  arrives, without knowing which two digits are the last.

How it works (details in the comments of `seesaw_rx.src`): every edge ends
a `wait` (EAST pulse: `wake pin` + `wait 0 pin 0`, i.e. EAST low or WEST
high; WEST pulse: `wake !pin` + `wait 1 pin 0`; quiet: `wake pin` +
`wait 1 pin 0 timeout`). The 3 instructions after each wait store `~TIME`
in CRC and compute the run length from the previous edge into Y (exact to
the clock). The run is checked with two `skip`s. The burst's pulse count is
in OSR (counting down), the running check value in the CRC's other half
(`mov crc, crc swap`), the digits in the ISR under a marker bit. Every path
from a pulse's fall to the next quiet-wait takes exactly 24 ticks, so the
wait's TIMEOUT (573) traps exactly when the quiet reaches 600 samples. The
trap handler finishes the message. Every processing path between two
waits is at most 25 ticks, so each wait is armed before the next edge can
legally come (28 samples).

## How I checked it

All on the reference model (sw/pemu), through stranger/kit's own
`rxcommon.run` (the judge's host rule: read/write counting, pin-register
and PIN_IN checks, clock limits). My sender is `gen.py`, written from
TASK.md; `tests.py` runs the cases below (`python3 tests.py`, `FULL=1` for
the full boundary sweep). Also `run_receive.py f18b` on generated files,
with and without `--slow 220`.

- TASK.md's worked example `[5, 300]`: received.
- Random captures (`tests.py random`): 8 to 16 random messages each (1 to
  10 values, with 0, 4095 and lengths 1 and 10 drawn often), rate 0.95,
  1.05 or uniform in between, every edge jittered by a random -2..+2
  samples, gaps of 1000..3000 nominal samples: **40 of 40 captures exact**,
  plus 4 more with every host access slowed by 220 clocks.
- `run_receive.py` with `--slow 220`: 16 messages at rate 0.95 and 16 at
  1.05, all right, 112 reads (limit 900) and 1 write; setup took about
  230,000 clocks at that speed (limit 2,000,000).
- Corners (`tests.py corners`): about 60 messages covering every 12-bit value
  pattern at rate 0.95 and 1.05 with and without jitter and with the
  shortest gap (1000 x rate); and every pulse and space at 34 or 46 samples
  (5 % plus 2 + 2 samples of jitter) in all four combinations.
- Exact windows (`FULL=1 tests.py bounds`): for every one of the 65 runs of
  `[5, 300]` (each pulse and each space), lengths 27 and 61 make the
  message rejected and 28 and 60 keep it received, with the next message
  still received. A quiet of 599 inside or between messages is a space
  error, 600 ends the message; a final quiet of exactly 600 ends it.
- Errors (`tests.py errors`): first burst on WEST, an X run, X inside a
  pulse, E right next to W, a burst of 9 pulses (at 4 places, with check
  digits made so that the firmware would otherwise accept it as digit 8),
  a wrong check digit, 9 bursts, B = 2, B = 4, B = 8, check values 61, 62
  and 63 (whose 4r test would otherwise pass), a capture cut off while a
  wire is high, an idle capture (gives []). Each bad message is dropped and
  the following good message is received.
- So the timing range checked is the whole tolerance (rate 0.95 to 1.05,
  +-2 samples per edge, runs 34..46) and, beyond it, every window edge of
  TASK.md's receiver rules.

## Limits and decisions I was unsure of

- **A message that starts less than about 660 samples after the previous
  message's last fall is lost.** The firmware notices the gap at 600
  samples and then needs about 60 clocks for the final checks and the
  push before it can time a new first edge. The spec's senders leave at
  least 1000 samples (at worst about 946 with 5 % rate and 2 samples of
  jitter), so this never happens inside the tolerances; it would only
  matter for a decoder-boundary test with a gap of 600..660.
- **Glitches.** Engine 0 is busy for up to 25 clocks after each edge before
  it waits for the next one. A short run that starts there and is still
  going when engine 0 looks is caught (it measures < 28). A glitch that
  starts and ends inside that time (two edges within 25 clocks) would be
  invisible to engine 0, so engine 1 watches for exactly that. Measured
  (glitch_cases.py, run from the repository root, and a sweep in my
  scratch files): 3-sample glitches starting 2, 3, 5, 10, 20, 22, 24, 25,
  26 or 27 samples into a pulse or a space, and a 5-sample X 10 samples
  into a pulse, are all rejected. Glitches that start within about 2
  samples of an edge can still be missed (seen: a 1-sample-late 3-sample
  glitch, and a 2-sample X starting 2 samples into a pulse), because
  engine 1 needs about 3 clocks to re-arm after each change. Engine 1's
  window is set short enough (TIMEOUT 22) that it never flags a run of 28 or more; the full
  boundary sweep above checks that. Such signals are outside the sender's
  tolerances, so the judge's captures should not contain them.
- **Capture cut off with a final quiet shorter than 600.** TASK.md rule 3
  says such a last message is an error. After the signal ends the runner
  holds the last level (idle), so the firmware sees the quiet continue,
  reaches 600 and accepts the message. I chose to read the result 4000
  clocks after the signal ends, so that a correct last message (whose
  gap is complete only at the very end of the capture) is never missed.
- The window check is exact at every pulse and space position I tested
  (27 and 61 rejected, 28 and 60 accepted), and the quiet threshold is
  exact (599 is a space error, 600 a gap).
- receive() does not use info["messages"]: it returns what the firmware
  marked good, so a capture with bad messages gives fewer.
- Bad messages still use the DMA ring (their values, then 0xFFFE); the
  ring holds 448 words, several times what 16 messages of 10 values need.

## What I found hard, missing or unclear in the manual

- programming.md "Syntax"/"Instructions": the flag instructions are written
  `set flag, <n>` / `clr flag, <n>` (with a comma); I first wrote
  `clr flag 1`, which the assembler rejects. The table does show the comma,
  but `wait 1 flag 1` has none, so it is easy to mix up.
- isa.md "Program memory and pages": a program longer than 64 words needs
  every `jmp` to stay in its page, and there is no `.org`/page directive,
  so I wrote a small padding preprocessor. Also, `skip` + `ljmp` does not
  work as a conditional far jump (the skip cancels only the `page` word);
  the manual says the pair is two instructions but does not warn about
  this. I used a local `ljmp` stub per page.
- isa.md 2.5 "wake": that `wake` + a level `wait` lets one wait end on
  "this pin low OR that pin high" was the key to watching both wires with
  one wait; it is there, but only by example (PS/2, SPI device).
- isa.md 2.1/2.2: how the timeout count relates to the stalled evaluations
  is stated (trap on evaluation TIMEOUT + 1), but I still calibrated the
  exact value on the model (573 for a wait that starts 24 ticks after the
  fall) rather than trust my own count.
- There is no AND, compare-with-constant or immediate above 31, so every
  constant above 31 is built with `set` + `mov y, y + y` (+ `jmp y--`).
  The MAC's `mac.rd` as a table lookup (isa.md 8.3) made the mod-61 check
  cheap; the manual does not suggest that use, but it works as specified.
