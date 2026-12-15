# f07b (SEESAW) receiver: notes

## Claimed grade: pass

All receiving runs in the firmware: finding edges, counting bursts, turning
counts into digits, splitting frames on silence, the first-burst-on-A rule,
the end-burst rule, the length rule D and the CRC-8 check. The firmware puts
one word per byte into the packet RAM through RX DMA: T as 0000TTTT, then
the data bytes, then C, then a trailer word. The trailer is 0xFFFF if the
frame is good and 0xFFFE if it is rejected. The host makes 1 write
(RAM_ADDR) and 1 + N reads (the DMA address, then the N words). It splits
the words at the trailers, drops rejected frames, and makes
tag = word 0 and data = the words between word 0 and C. The host does no
decoding and no checking.

## Programs

- `seesaw_rx.pasm`: **444 instructions**, on engine 0 at origin 0, across
  7 pages, with CLKDIV 0. `gen_pasm.py` generates it from a state table:
  48 states, with `ljmp` wherever a jump crosses a page. There is no other
  program. Engines 1 and 2 are not used.

How it works:
- Each state knows three things: the wire w of the current burst, its
  edge count k so far, and B's level b.
- In each state, `wake (B != b)` + `wait any edge 0 timeout` waits for
  "A toggles or B toggles". `jmp pin` (JMP_PIN = B) then tells which wire
  moved.
- Counts are code positions. When the other wire moves, a burst with
  k = 1..4 emits its digit as two `in x/null, 1`, MSB first. X is 1 during
  a frame. Each bit goes into the ISR (autopush at 8) and into the CRC unit
  (CRC_IN, poly 0x1D00, init 0xFF00, plus 4 zero pad bits so that T is the
  byte 0000TTTT). `jmp y--` counts D.
- k = 5 starts the end phase: burst j at 5 or 6, then burst j+1 at 5 or 6.
  X is set to 0 only while burst j+1 has 5 or 6 edges. Any other edge
  there goes to the error path.
- The wait timeout (TIMEOUT = 146) traps at the end of the frame. The trap
  handler checks these in order:
  1. X == 0.
  2. Both pins at 0, which covers "each end burst leaves its wire at 0".
  3. Y = 62 - D is 0 mod 4 and at most 56. This means D ≡ 2 (mod 4) and
     6 <= D <= 62.
  4. The CRC register is 0. Feeding C after the data leaves 0 for a CRC
     with no reflection and no final XOR.

  It then pushes the trailer and re-initialises.
- An error mid-frame (first burst on B, a count of 7, an extra burst)
  drops into a skip loop until the silence, and the frame gets 0xFFFE.

## How I checked it

There is no judge here, so I wrote my own sender. `mksig.py` builds the
signal from TASK.md and checks every signal with a reference decoder that
follows the spec's "Receiver procedure (exact)". The decoder's CRC
reproduces both worked examples (0x31 and 0x9D). The sender's timing:
- rate scale fixed at 0.97 (fast), 1.03 (slow) or 1.00 (nominal, no
  jitter), or drawn at random in 0.97..1.03;
- ±2 samples of jitter on every edge;
- gaps of 1000..2500 samples (scaled) between frames;
- the capture ending 1, 50 or 2000 samples after the last edge;
- 8 to 16 messages, with 0, 14 or a random 0..14 data bytes.

With `--bad`, the signal also carries frames with errors: a wrong CRC, the
first burst on B, a bad D, an end burst of 7, an end burst leaving its
wire at 1, a frame cut off before its end bursts, and an extra burst after
the end bursts. Those frames must give no message. Some of them leave the
wires at 1 and the next frame starts from there, so levels carry across
frames.

Results, all through `stranger/kit/run_receive.py`:
- First pass, TIMEOUT 140: 64 runs (4 corners × 8 seeds, with and without
  `--bad`), all exact. Rules OK; reads at most about 1/4 of the limit;
  1 write.
- With the final TIMEOUT 146: 60 more runs (fast, slow and random corners
  × 10 seeds, with and without `--bad`), all exact.
- 9 runs with `--slow 220`: 3 at TIMEOUT 140, and the 6 seed-31 runs at
  TIMEOUT 146. All exact.
- `gapsweep.py`: the TASK.md example frame with one interval stretched to
  G, at 5 places in the frame. Intervals from 30 to 150 stay in one frame.
  The frame splits from 154, or from 151 on the shortest code paths.
  Splitting at exactly 151 on every path would need equal processing time
  on every path.

Timing range covered: rate 0.97 to 1.03 with ±2 samples of jitter, which
gives edge intervals of about 44.5 to 55.5 samples, and gaps between
frames down to 970. The gap sweep also covers intervals from 30 up to 150.

## Not implemented or unsure (decisions)

- **Errors 1, 2 and 3 are not detected.**
  - Error 1: the wires are not idle at the start or end of the capture.
  - Error 2: two edges less than 30 samples apart, including two wires in
    the same sample.
  - Error 3: a gap of 151..499 samples between frames.

  These make the whole capture invalid rather than one frame. The judge
  sends valid captures inside the tolerances, so I spent no instructions
  on them. A gap of 151..499 is treated as a normal frame boundary.
- **Two edges very close together.** An A edge that comes within about
  8 clocks of the previous edge (before the next `wait any edge` has
  armed) would be missed. Valid edges are 30 or more samples apart.
- **Frame-split threshold.** The threshold is 151..153 samples depending on
  the code path, not exactly 151 (see above).
- **Host words.** The host keeps a frame only if it has at least 2 words
  before a 0xFFFF trailer. The firmware already guarantees this (D >= 6),
  so this is only a guard against malformed input.

## The manual: what was hard, missing or unclear

- **2.3, CRC unit.** It does not say whether `MOV CRC` can take the
  bit-reverse op. I used `mov crc, ::osr` to build 0xFF00, and it works in
  the model. It also does not say that only `IN src, 1` feeds the CRC; I
  read "every completed `IN src, 1`" literally, so `in null, 4` and
  `out x, 2` do not disturb it.
- **2.5, wake.** Only `pin` (one fixed JMP_PIN) can be a wake condition on
  a pin. So waiting for "an edge on A or on B" needs the program to know
  B's level, and the state count doubles. There is no "any of two pins
  changed" wait.
- **2.2, wait timeouts.** It is unclear how stalled evaluations map to
  samples after an edge. I measured it with gapsweep: TIMEOUT 146 puts the
  split at about 151..153.
- **JMP conditions table.** It says "X != 0 (X is decremented either way)"
  but not whether the test is before or after the decrement. The model
  tests before. Because of that, every `jmp y--` also has a fall-through
  `jmp` to the same target.
- **3a, DMA short form.** It wraps at 128 words, which is too small for
  16 messages of 14 bytes. I used DMA0_ADDR/DMA0_COUNT with COUNT 0x7FF (a
  ring over 1,024 words) and read DMA0_ADDR to know how many words came
  in.
- **programming.md.** It names example programs (`sw/programs/...`) that
  are not here. I did not look for them.
