# Task g06: RECEIVE the protocol "Common Read"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to **receive** this protocol: firmware that listens to a
sender on input pins and hands the host the messages.

## Chip and pins

- Chip clock 50 MHz; the signal is sampled once per clock.
- Wire k of the spec arrives on `ui_in[k]` (chip input pin 8 + k): wire 0 (A) on ui_in[0], wire 1 (B) on ui_in[1], wire 2 (D) on ui_in[2].
  The chip only listens.
- The sender's timing varies inside the spec's tolerances: the overall
  rate, each edge's jitter and every gap the spec lets a sender choose are
  drawn at random within those limits. Every wire shows its idle level
  before the first message and after the last.

## Host

`handin.py` defines `async setup(bench)` and `async receive(bench, info)`.

- `setup(bench)`: load and start your firmware (the wires are idle; at
  most 2,000,000 clocks).
- The signal starts 2,000 clocks after `setup()` returns and plays, one
  sample per clock, while `receive()` runs. `info` is
  `{"clocks": n, "messages": k}`: the signal's length and the number of
  messages, nothing else. `receive()` returns the k messages, in order, as
  a list in the JSON form of the spec's "Message" section, at most
  2,000,000 clocks after the signal ends.
- While `receive()` runs, with W = the sum over the messages of
  ceil(payload bits / 8) + 4: at most 4 W + 64 host reads (every read
  counts, status polls too) and at most W + 16 host writes; no read of
  PIN_IN; no write to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR, PIN_LATE or an
  engine's PINMAP or PINCFG.
- Finding edges, recovering bits and timing, framing and checks happen in
  the firmware. The host only collects words and arranges them into the
  message's fields; decoding on the host makes the hand-in "pass with host
  help", which is not a pass.
- The bench API is in `sw/pemu/bench.py` and `sw/pemu/hostapi.py`.

## Judging

A test of 8 to 16 messages that you do not know, drawn over the spec's
whole range, sent with timing you do not know (inside the tolerances).
Your hand-in passes only if `receive()` returns exactly those messages, in
order, under the host rule. It is then rerun on the chip's RTL with every
host access over SPI (about 220 clocks each), the pins compared with the
model on every clock.

## The protocol

### Common Read: two clock streams share a data wire and one payload bit

## Wires

Wire 0 is clock A, wire 1 is clock B and wire 2 is data D.
All are sender-driven, idle low. Sample every 20 ns (one tick), wire k in
bit k, other bits zero. Edges use the first index at the new level.

## Message

A JSON object with exactly three integers, a in 0..127, b in 0..7 and s
in 0..1, e.g. `{"a":83,"b":2,"s":1}`. Payload is 7 + 3 + 1 = 11 bits.

## Signalling

All times below are nominal us from frame start. A rises at 12i and
falls at 12i + 6 for i = 0..9. B rises at 1 + 20j and falls at 11 + 20j
for j = 0..5. Read D at each rise. Subscript 0 denotes the least
significant bit. Read the rows from left to right.

    A rise    0  12  24  36  48  60  72  84  96 108
    A reads   0  a6  a5  a4  a3   s  a2  a1  a0  pA
    B rise    1  21  41  61  81 101
    B reads   0  b2  b1   s  b0  pB

Keep D low for both initial zeros. For all later reads set D to the
indicated bit 0.4 us before the rise, except that the pair at 60 and 61
uses just one setting at 59.6. Hold each setting until the next one in
time across both rows. Thus D holds s throughout [59.6,71.6) us.
Reset D low at 115 us. Same-level settings make no edge. No other
transitions are allowed, even between reads.

## Framing

pA is the XOR of the first nine A reads and pB the XOR of the first five
B reads. Each row including parity has even weight. Count s once in each.
End the frame at 120 us. Leave at least 40 us further idle after every
frame including the last. Longer idle is unrestricted.

Assume idle immediately before sample 0. Allow any leading idle, even none.
Group the edges into frames by splitting at each run of at least 1000
all-low samples between active samples. The edge entering such a run belongs
to the earlier frame. Shorter internal low runs stay inside the group.
This grouping threshold is fixed. Check the actual idle requirement below.

## Timing tolerance

RATE_TOL = 0.02. Use one real duration multiplier f in [0.98, 1.02] for
the entire capture. Match each group's complete ordered sequence of edges
(wire and direction) to the nominal waveform for its decoded message.
Within a frame each edge may deviate from its scaled time by 2.5 ticks
(40 ns jitter plus 10 ns sampling allowance), with a free common time origin.
Use these exact inclusive tests in ticks (50 ticks/us).

* For **every pair** of edges in the same frame, even on different wires,
  let d be their positive nominal separation and h their measured separation.
  Require (h - 5)/d <= f <= (h + 5)/d. This accounts for both edges' errors.
* From the last A fall to the next frame's first A rise require at least
  `2300 * f - 5` ticks (46 us from 114 to 160). For the last frame measure
  instead to index N, the capture length, with the same bound. These are
  the entire gap tests.

Intersect all bounds on f, including gaps, before deciding. A single point
suffices. Do not round bounds or fit each interval at a different rate.

## Errors

Return the messages in order and no problems on success. Empty or entirely
idle captures are valid with no messages. Reject the entire capture with
no messages and a problem on any violation, including an invalid sample,
simultaneous edges, extra or missing edges, wrong initial zeros, unequal
shared reads, failure to hold D, either parity failure, no common timing
fit, insufficient idle or a cut-off frame (including ending high on any
wire). Never skip a damaged group.

## Example

For `{"a":83,"b":2,"s":1}`, a = 1010011 and b = 010 in binary.
A has 4 + 1 ones before parity, so pA = 1. B has 1 + 1, so pB = 0.
Times below are nominal us from frame start. All wires start low.

    A rises    0  12  24  36  48  60  72  84  96 108
    A falls    6  18  30  42  54  66  78  90 102 114
    B rises    1  21  41  61  81 101
    B falls   11  31  51  71  91 111
    D rises   11.6  35.6  59.6  83.6 107.6
    D falls   20.6  47.6  71.6 100.6 115

Keep all wires low from 115 until at least 160 us.
