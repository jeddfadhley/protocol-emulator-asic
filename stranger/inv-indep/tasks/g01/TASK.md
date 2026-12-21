# Task g01: SEND the protocol "Pocket Argument"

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

### Pocket Argument — an opcode that schedules its own argument

## Wires

Wire 0 is CLK, idle 0. Wire 1 is DATA, idle 0. The sender drives both.
At 50 MHz, sample i is the integer CLK + 2·DATA at tick i (20 ns per tick).
An edge time is the index of the first sample with the new level.

## Message

Each message is a JSON object such as `{"opcode": 215, "argument": 11}`.
Its only fields are integers `opcode` (0 through 255) and `argument`
(0 through 15), for 8 + 4 = 12 payload bits. Send both most significant
bit first.

## Signalling

Each bit takes 4 us (200 ticks). At offset 0 set DATA to the bit, holding
it for the whole cell. Raise CLK at 1 us (50 ticks), sample DATA on that
rise, then lower CLK at 3 us (150 ticks). Cells are contiguous. At the end
of the last cell set DATA to 0. Equal successive levels produce no edge.

## Framing

Each message occupies one burst with no start bit. Number the four
argument bits A0 through A3 in transmission order (A0 has weight 8).

1. Start j at 0. Send each of the eight opcode bits. Immediately after
   each opcode 1, send A[j mod 4] and increment j, even for opcode bit
   eight. Inserted ones never trigger insertions.
2. If j < 4, append A[j] through A3 in order. Otherwise append nothing.
3. Send one parity bit, the XOR of all bits sent so far in this burst,
   including every replay. The XOR of all cells including parity must
   be zero. Follow the parity cell with at least 40 us idle.

The receiver reads eight opcode bits, consuming one extra cell whenever
the opcode bit is 1. Save up to four insertions as argument bits and
compare every later insertion to its saved bit. Fill any missing bits
from the tail. For w opcode ones expect 9 + max(4,w) cells including parity.

## Timing tolerance

All limits are inclusive. Begin with at least one idle sample before the
first edge. Split bursts at runs of both wires low lasting at least 1000
ticks. This is a split threshold only. Include the edge entering idle in
the preceding burst. The next edge starts the next burst. Count the final
idle through the capture end, using sample count as the exclusive end time.

Require one real duration multiplier r for the entire capture, initially
in [0.98, 1.02] (RATE_TOL = 2%). Within each burst allow a free time origin
and independent jitter of ±2 ticks (40 ns) on every edge on either wire.
Rebuild the nominal edge list from the bits sampled on CLK rises. Require
exactly those changes in order, with no simultaneous changes. For **every
pair** of edges in the burst, even across wires, let n be their nominal
separation in ticks and d their observed separation. Intersect the allowed
r range with [(d−4)/n, (d+4)/n]. This fully tests the burst's timing.

For each gap let g be the tick count from the last edge to the next
burst's first edge or to capture end. Start n at 2000 (40 us). Add 50
if this burst ends with CLK falling (last bit zero). Add another 50 if
there is a next burst and its first edge is CLK rising (first bit zero).
These additions count the silent parts of the cells. Require g+4 ≥ n·r
(intersect with r ≤ (g+4)/n). This is the only gap test. Longer idle is
unlimited. Use exact fractions or cross products for all intersections.

## Errors

Reject the whole capture on any sample outside 0..3, missing initial idle,
missing, extra or wrong edges or cells, replay mismatch, failed parity in
any burst, empty final r intersection, or truncation including short final
idle. No glitches are ignored. Return no messages and an error on failure.
Otherwise return the messages in order with no errors. Idle alone, even
empty, is valid and carries no messages.

## Example

For `{"opcode": 215, "argument": 11}`, opcode 11010111 selects six bits
1,0,1,1,1,0 from 1011. Grouping each opcode bit with its insertion gives
`11 10 0 11 0 11 11 10`. There is no tail. Ten ones give parity 0.
The complete stream is `111001101111100`. Nominal edge times in us from
cell zero after initial idle are listed below.

- DATA rises at 0, 20, 32 and falls at 12, 28, 52.
- CLK rises at 1, 5, 9, 13, 17, 21, 25, 29, 33, 37, 41, 45, 49, 53, 57.
- CLK falls at 3, 7, 11, 15, 19, 23, 27, 31, 35, 39, 43, 47, 51, 55, 59.

The last cell ends at 60 us. The nominal minimum idle ends at 100 us.
