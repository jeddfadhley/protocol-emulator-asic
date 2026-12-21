# Task g05: SEND the protocol "Last Standing"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to **send** this protocol: firmware that puts the host's
messages on the wires, with the spec's signalling, framing, checks and
timing.

## Chip and pins

- Chip clock 50 MHz. The judge records every pin on every clock.
- Wire k of the spec is chip pin k (`uio[k]`): wire 0 (C) on pin 0 (uio[0]), wire 1 (D) on pin 1 (uio[1]). Drive them as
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

### Last Standing: four counts sent in shrinking rounds

## Wires

Wire 0 is C (clock), wire 1 is D (data). The sender drives both, idle low.
Sample every 20 ns (one tick), wire k in bit k, all other bits zero.
An edge is at the index of the first sample at the new level.

## Message

A JSON array of exactly four integers in 0 through 7, indexed 0 through 3.
Each count carries three bits, for 12 payload bits.

## Signalling

Use consecutive 4 us cells, starting at time 0 of the frame. In each cell
set D to the bit at the start, raise C at +1 us and lower C at +3 us.
Read D on the rise. Hold D to the end of the cell. Set D low at frame end.
Setting the same level makes no edge. No other transitions are allowed.

Start with all four indices live. For round r = 0 through 7, take the
indices live at the start of the round, in increasing order for even r
and decreasing order for odd r. Visit each exactly once, one cell each.
Send 0 when the count equals r, retiring that index with decoded value r.
Send 1 when the count exceeds r, keeping the index for the next round.
No 1 is legal in round 7. Stop after the round that retires the last
index. There are no separators, length bits or empty slots.

## Framing

Append one parity cell, the XOR of all round bits, so the XOR of all
cells must be 0. End the frame at the end of that cell. There are
5 through 33 cells in total. Leave at least 40 us idle after each frame,
including the last. Longer idle is unrestricted.

Assume idle immediately before sample 0. Allow any leading idle, even none.
Group the edges into frames by splitting at each run of at least 1000
all-low samples between active samples. The edge entering such a run belongs
to the earlier frame. Shorter internal low runs stay inside the group.
This grouping threshold is fixed. Check the actual idle requirement below.

## Timing tolerance

RATE_TOL = 0.02. Use one real duration multiplier f in [0.98, 1.02] for
the entire capture. Match each group's complete ordered sequence of edges
(wire and direction) to the nominal waveform for its decoded cells.
Within a frame each edge may deviate from its scaled time by 2.5 ticks
(40 ns jitter plus 10 ns sampling allowance), with a free common time origin.
Use these exact inclusive tests in ticks (50 ticks/us).

* For **every pair** of edges in the same frame, even on different wires,
  let d be their positive nominal separation and h their measured separation.
  Require (h - 5)/d <= f <= (h + 5)/d. This accounts for both edges' errors.
* From the last C fall to the next frame's first C rise require at least
  `2100 * f - 5` ticks (42 us spans the final 1 us, idle and first 1 us).
  For the last frame measure instead to index N, the capture length, and
  require at least `2050 * f - 5` ticks (41 us). These are the entire gap tests.

Intersect all bounds on f, including gaps, before deciding. A single point
suffices. Do not round bounds or fit each interval at a different rate.

## Errors

Return the messages in order and no problems on success. Empty or entirely
idle captures are valid with no messages. Reject the entire capture with
no messages and a problem on any violation, including an invalid sample,
simultaneous edges, missing or extra edges or cells, illegal survival,
wrong parity, no common timing fit, insufficient idle or a cut-off frame
(including ending high on either wire). Never skip a damaged group.

## Example

For `[1,0,2,4]` the visits and bits by round are
`0123:1011  320:110  23:01  3:1  3:0`. Seven ones give parity 1.
Times below are nominal us from the first cell. Both wires start low.

    C rises   1  5  9 13 17 21 25 29 33 37 41 45
    C falls   3  7 11 15 19 23 27 31 35 39 43 47
    D rises   0  8 32 44
    D falls   4 24 40 48

The frame ends at 48 us. Stay idle through the interval [48,88) us.
