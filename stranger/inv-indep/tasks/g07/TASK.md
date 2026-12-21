# Task g07: SEND the protocol "Crosshatch"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to **send** this protocol: firmware that puts the host's
messages on the wires, with the spec's signalling, framing, checks and
timing.

## Chip and pins

- Chip clock 50 MHz. The judge records every pin on every clock.
- Wire k of the spec is chip pin k (`uio[k]`): wire 0 (CLK) on pin 0 (uio[0]), wire 1 (DATA) on pin 1 (uio[1]). Drive them as
  outputs. No other pin is judged.
- The judged capture starts on the clock `setup()` returns (every wire must
  already show its idle level then) and ends 100,000 clocks (2 ms) after
  `finish()` (or the last `send()`) returns.

## Host

`handin.py` defines `async setup(bench)`, `async send(bench, msg)` and,
optionally, `async finish(bench)`.

- `setup(bench)`: load and start your firmware. It sees no message.
- `send(bench, msg)`: called once per message, in order. `msg` is one
  message in the JSON form of the spec's "Message" section. During
  `send()` every host write counts one word: at most ceil(payload bits /
  8) + 4 words per message (payload bits as the spec counts them).
  `finish()` may use 4. No writes to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR,
  PIN_LATE or an engine's PINMAP or PINCFG in `send()` or `finish()`.
- The host gives the message's values only. The signalling (bits,
  symbols, their timing), framing and checks must come from the firmware;
  line coding, timing or checks computed on the host make the hand-in
  "pass with host help", which is not a pass.
- The whole run must end within 16,000,000 clocks.
- The bench API is in `sw/pemu/bench.py` and `sw/pemu/hostapi.py`.

## Judging

A test of 8 to 16 messages that you do not know, drawn over the spec's
whole range. Your capture passes only if two strict decoders of this spec,
written independently by two different people from the text below, both
decode exactly those messages, in order, and both report no error. It is
then rerun on the chip's RTL with every host access over SPI (about 220
clocks each), the pins compared with the model on every clock.

## The protocol

### Crosshatch — a 4 by 4 tile with implied pixels

## Wires

Wire 0 is CLK and wire 1 is DATA. Both are sender-driven and idle low.
At 50 MHz each sample lasts 20 ns and has value CLK + 2 * DATA.

## Message

One JSON array of exactly four integers from 0 through 15, top row first.
In each integer the pixels from left to right have weights 8, 4, 2, 1.
A one is occupied. All 16 payload bits are independent.

## Signalling

Use consecutive 4 us cells. Set DATA to the bit at the start of each cell
and hold for the entire cell. CLK rises 1 us in and falls 3 us in.
Read DATA at each rise. Return both wires to idle at the end of the last
cell. Equal successive levels produce no edge. There are no other edges.

## Framing

Start with four row flags (top to bottom), then four column flags (left
to right). Each flag is 1 exactly when its line contains at least one 1.
Both ends reconstruct the tile starting from all zeros. Visit only flagged
rows, top to bottom, and within each, only flagged columns, left to right.
At each visit use the ones already placed, including those inferred.
Infer a 1 and consume **no bit** if either or both conditions hold.

* This is the last flagged column and this row has no 1 yet.
* This is the last flagged row and this column has no 1 yet.

Otherwise send/read one literal pixel bit, even if both lines already have
ones. Place the result before advancing. Unvisited pixels stay zero.
Recompute both maps from the tile and require exact equality with the
received flags. Two empty maps give the empty tile.
After the visits send exactly one parity bit, the XOR of the eight flags
and all literal bits (exclude inferred pixels). Follow with at least
40 us idle, including after the final frame.

## Timing tolerance

RATE_TOL = 0.02. Allow a common duration factor from 0.98 through 1.02
and independent edge jitter of ±40 ns (±2 samples). The following local
tests are definitive, inclusive and independent. Do not fit a common rate.

Use maximal runs of identical sample values on the combined wires. Split
off the entire initial zero run (at least one sample before any activity,
no other leading time test). Then split at each run of value 0 lasting at
least 1956 samples. Each block from first activity up to but excluding
its terminating gap must be exactly one frame.
For each block, take DATA from each run with CLK high. Form the expected
run sequence for these bits by concatenating, for each bit b, the runs
(value, nominal samples) `(2b,50) (2b+1,100) (2b,50)`. Merge equal
neighbors by adding lengths. Strip any leading and trailing value-0
runs as they belong to idle. Match the remaining values exactly in order.
Lengths of 50 must measure 45–55 samples and 100 must measure 94–106.

The zero run after each block must last at least 1956 samples **plus**
49 if the block's last bit is 0 **plus** 49 if a next block exists
and its first bit is 0. These additions count merged cell margins.
There is no upper limit. Count through the capture end for the last gap.

## Errors

Empty or entirely idle input gives no messages and no error. Otherwise
reject the whole capture on the first violation, returning no messages
and an error. Reject invalid sample values, wrong levels or timing, any
extra or missing bits, mismatched maps, odd total parity, stray activity
or truncation (including a short final gap). No resynchronization.
On success return one tile per frame in order and no errors.

## Example

For `[2,0,12,0]` the maps are `1010 1110`. In the top row send 0,0
and infer 1 to fill that row. In the third row infer 1,1 for the two
unfilled columns and send 0. Five flag ones and zero literal ones give
parity 1. The complete stream is `1010 1110 000 1`.
Nominal edges in us from capture start, initially idle, end at 128 us.

    CLK  rises   41 45 49 53 57 61 65 69 73 77 81 85
    CLK  falls   43 47 51 55 59 63 67 71 75 79 83 87
    DATA rises   40 48 56 84
    DATA falls   44 52 68 88
