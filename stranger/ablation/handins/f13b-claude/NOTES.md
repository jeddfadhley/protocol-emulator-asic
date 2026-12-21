# f13b (WEAVE-8) receiver: notes

**Claimed grade: pass**, for valid captures. The firmware finds the edges,
samples DAT, decodes the header, de-interleaves, corrects single-bit errors in
every codeword (header included) and assembles the bytes. The host reads N-1,
then the finished bytes, two per word, and puts them in a list.

Not done: the firmware does not *report* invalid captures (see "Decided").

## Programs (words include page padding and unrolled phases)

| Program | Engine | Words | Job |
|---|---|---|---|
| `collect.pasm` | 0 | 381 | collects bit planes, counts codewords, s1, assembles and pushes bytes |
| `synd3.pasm` | 1 | 411 | s3 of all codewords, plane n3, corrects n3, passes over the p0 plane |
| `synd2.pasm` | 2 | 344 | s2 of all codewords, plane n2, corrects n2 |

1,136 words in all. `gen_pasm.py` writes the three files (unrolling, page
padding); it is a development tool, `handin.py` loads only the `.pasm` files.
`gen_signal.py`, `sweep.py` and `late_pins.py` are the tests.

## How it works

The difficulty is memory. The code is interleaved over the whole frame, so with
N = 16 all 32 codewords stay open until the p1 plane: 4 data planes + s3 + s2 =
6 x 32 = 192 bits, which is exactly X, Y, ISR and OSR of all three engines, with
nothing left to work in.

- s3 and s2 are accumulated as the planes arrive, in rings of N bits (X and Y;
  `x + x`, then add K = 2^(16-N)), so p3 and p2 need no storage of their own.
- Three 16-bit half-planes are parked in the multiply unit: two in ACC, one in
  its A register. `mac.give` hands them to the engines half-way through p1.
- N-1 sits on uio2-5, driven by the chip and read back. `mov pc, pins` and
  `mov pc, ~pins` jump into a ladder, so "16-N shifts" and "N edges" need no
  register. In the p1 plane the same pins carry the nibble being corrected and
  select its parity.
- The collecting register starts with a marker bit that reaches bit 15 at the
  last codeword, so it is also the codeword counter.
- All engines wait on the same CLK edges with CLKDIV 0, so they run in step and
  hand over bits (flags, pins) at fixed ticks after an edge.
- Each nibble is corrected when its p1 bit arrives. p0 is not needed for that:
  with at most one wrong bit, s3 s2 s1 decide (111, 110, 101, 011).

## Unavailable features I would have used

- **Packet RAM (and `mac.rd`/`mac.wr`)**: to store the planes or codewords.
  Instead: the MAC's ACC and A, rings in X/Y, and the pins, as above.
- **DMA / RAM as output buffer**: instead the 4-word RX FIFO with two bytes per
  word. The host pops on a schedule derived from the slowest legal sender,
  because a STATUS poll before every pop is too slow at 220 clocks per access
  (my first version failed exactly there).
- **CRC register** as a spare register (one per engine): done without.
- **Wait timeout**: to find the gap and resynchronise after a bad frame.
  Instead the edges are counted (8 + 16 N).

## How it was checked

All on the model, with my own sender written from TASK.md; its edges for `[92]`
equal the example in TASK.md. No RTL here, and no second decoder to compare with.
Every sweep run used `ablation_check.py` + `run_receive.py`: exact messages,
"rules: OK" and "ABLATION RULE: OK" are all required. Final firmware:

- `sweep.py 40`: 60 fixed cases + 40 random ones, half with `--slow 220`. The
  fixed ones have all sizes 1-16 with 0 or 1 flipped bit in *every* codeword, rate
  0.97 / 1 / 1.03 with +-2 jitter, minimum gaps, every CLK spacing 43 or 57,
  DAT changing 11 samples from a CLK edge on either side, runs of 16-byte
  and of 1-byte frames at the fastest rate, and gaps of 10,000. 100 of 100 pass.
- `sweep.py 100 5000`: 100 more random signals (8-16 messages, random rate,
  jitter, gaps 300-3,000). 100 of 100 pass.
- `--slow` 100, 204 and 240; and the uio inputs one clock late (`late_pins.py`),
  since the engines talk over those pins: pass.
- Limit: constant CLK spacing of 42 passes, 41 fails. A sender stays in 43..57.
- Host reads: at most 58 % of the limit; no writes while receiving.

## Hard, missing or unclear in the manual

- isa.md 2/3: no AND/XOR and no register-to-register shift; XOR is a branch
  plus an add, and swapping X and Y without a spare register takes 7 ticks.
- isa.md 1: that a *driven* uio pin can be read back in normal mode (so pins work
  as shared storage) is not said plainly. The latency for engine to pin to
  engine is not given: I derived 3 ticks from "Input synchronizer" and use 4+.
- isa.md 3 ("MOV"): `mov pc, ~pins` with the invert op works but is not mentioned.
- isa.md 8.3: that A can be read back only by multiplying by 1 is left to the reader.
- programming.md: no figure for how fast a host can empty a FIFO over SPI when it
  must also poll STATUS.

## Decided while unsure

- **Invalid captures.** `receive()` must return k messages and has no form for "a
  problem", so frames with setup violations, bad spacing, double errors or a
  wrong length are not detected; after a wrong length the receiver loses sync.
  p0 is counted but not checked (it would need s0 kept for every codeword).
- **Corrected bits.** TASK.md does not say if the test flips bits, so I assumed it
  may: any one bit in any codeword.
- **uio2-7 are driven by the chip** (uio6-7 constant 0). They carry no wire of the
  protocol, so I read "the chip only listens" as being about the signal pins.
- Spacings of 38..42 and 58..62, which the receiver procedure allows, cannot come
  from a sender within tolerance: 42 passes, 38..41 do not work, 58..62 are untested.
