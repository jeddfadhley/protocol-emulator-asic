# Task g03: SEND the protocol "Shingle Ring"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to **send** this protocol: firmware that puts the host's
messages on the wires, with the spec's signalling, framing, checks and
timing.

## Chip and pins

- Chip clock 50 MHz. The judge records every pin on every clock.
- Wire k of the spec is chip pin k (`uio[k]`): wire 0 (LEFT) on pin 0 (uio[0]), wire 1 (RIGHT) on pin 1 (uio[1]). Drive them as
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

### Shingle Ring: four overlapping characters on alternating wires

## Wires

Wire 0 is LEFT and wire 1 is RIGHT. Both idle high, driven by the sender only.
A capture has N integer samples 0..3, bit k for wire k, every 20 ns.
Time t in ticks means the boundary just before sample t (indices 0..N-1).
Assume idle before sample 0. A change at sample 0 counts as an edge.

## Message

One JSON array `[A,B,C,D]` of four integers in 0..15, in that order.
Payload is 16 bits. Repetitions are allowed, including four equal values.

## Signalling

One nominal cell is 4 µs (200 ticks). Each 8N1 character consists of one
low start cell, eight data cells in order bit 0 through bit 7, then one
high stop cell. Hold each level for its cell. Only changes make edges.
The pair XY means the byte `X + 16*Y`, so X goes first, LSB first.

## Framing

Start the four characters on this schedule relative to frame start.

| Index | Wire | Start (µs) | Pair |
|---|---|---:|---|
| 0 | LEFT  |  0 | AB |
| 1 | RIGHT | 22 | BC |
| 2 | LEFT  | 44 | CD |
| 3 | RIGHT | 66 | DA |

Each wire is high outside its characters, including the 4 µs between
its first stop cell and second start. Consecutive characters on opposite
wires overlap for 18 µs. The last stop ends at 106 µs. Require 40 µs of
idle on both wires after it, giving a minimum period P = 7300 ticks.
Extra idle is allowed. There is no preamble, stuffing or other field.

Let L[i] and H[i] be the low and high nibbles of byte i in start order.
Require `H[i] = L[(i+1) mod 4]` for **every** i from 0 to 3. Return
`[L[0],L[1],L[2],L[3]]`. Never repair or choose between copies.

## Timing tolerance

Use ticks throughout. Merge edges from both wires in time order. Reject
simultaneous edges. Split before each edge at least 2000 ticks after
the preceding edge. Each resulting group must be one whole frame.

Within each group, on each wire separately, place its first edge at cell
0 of that wire (x = 0 on LEFT, 1100 on RIGHT). For each following edge
on that wire advance by `floor((d+100)/200)` cells for observed spacing d
ticks from its previous edge. Each cell advances x by 200. Require both
wires, positive advances and cell indices 0..20. Toggle from idle at
each placed edge, holding elsewhere. Check cells 0..9 and 11..20 as
characters and cell 10 as idle. Both wires must end high.

Choose one real duration scale s for the entire capture, 0.98 ≤ s ≤ 1.02
(RATE_TOL = 0.02). Each frame has a real start b. For every observed
edge at t with local nominal tick x require `|t - (b + s*x)| ≤ 2`
(independent ±40 ns jitter). No further rounding allowance. The first b
is unrestricted. Each later b must be at least `previous b + s*P`.
Require `N ≥ last b + s*P`, including the final idle. Accept timing iff
such choices exist. No minimum leading idle or limit on extra idle.

For an exact test take the maximum of 0.98 and `(t2-t1-4)/(x2-x1)` over
all within-frame pairs with x2 > x1 in all frames, including cross-wire
pairs. Use this s, rejecting above 1.02. In frame order take each b as
the maximum of all its `t-2-s*x` values and, if present, the previous b
plus s*P. Check all inequalities above exactly (e.g. by cross
multiplication). Larger s cannot help since
the remaining constraints are upper bounds on s.

## Errors

Reject the capture for any invalid sample, missing or extra edge relative
to the reconstructed frame, bad start, stop, idle, timing or check, or
incomplete frame. Report one fatal error and no messages, without resync.
Otherwise return all messages in order and no errors. Empty or all-idle
captures are valid with no messages. Judge only the observed signal, even
if damage leaves another legal sequence.

## Example

`[1,2,12,7]` sends hex 21 C2 7C 17. The high nibbles 2,C,7,1 equal the
next low nibbles 2,C,7,1 including the final 1 from the first character.
All nominal edges in µs from first start, alternating fall then rise
independently on each wire, are listed below. Stay high through 146 µs.

* LEFT at 0, 4, 8, 24, 28, 36, 44, 56, 76, 80
* RIGHT at 22, 30, 34, 50, 66, 70, 82, 86, 90, 102
