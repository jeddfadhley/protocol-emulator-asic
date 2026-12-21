# Task g10: RECEIVE the protocol "Patch Panel"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to **receive** this protocol: firmware that listens to a
sender on input pins and hands the host the messages.

## Chip and pins

- Chip clock 50 MHz; the signal is sampled once per clock.
- Wire k of the spec arrives on `ui_in[k]` (chip input pin 8 + k): wire 0 (DATA) on ui_in[0].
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

### Patch Panel: eight socket records describe four cables

## Wires

Wire 0 is DATA, idle 1, driven by the sender. Sample every 20 ns.
An edge time is the zero-based index of the first sample at the new level.

## Message

One JSON array of four triples `[[a,b,s],[a,b,s],[a,b,s],[a,b,s]]`.
All entries are integers. Each cable joins sockets 0 <= a < b <= 7
and has setting 0 <= s <= 15. Use each socket exactly once. Sort triples
by increasing a. Settings may repeat. The 7 × 5 × 3 × 1 = 105 pairings
need 7 bits, plus four 4-bit settings, for 23 payload bits.

## Signalling

Each bit lasts 4 us at its own level. Each character is 8N1, one start
bit 0, eight data bits least significant first, then one stop bit 1.
No parity. Four contiguous characters start at 0, 40, 80 and 120 us
relative to frame start. Follow with 40 us high (ten bits) including
after the final character of the final frame. Frame starts are 200 us
apart. Consecutive equal levels merge without an edge.

## Framing

Number the sorted cables 0..3. This number is the label at BOTH ends.
Process sockets 0..7 in order. At socket a of a triple take h = floor(s/4).
At socket b take h = s mod 4. The socket nibble is 4 × label + h.
Pack socket 2j into the low nibble and socket 2j+1 into the high nibble
of character j, j = 0..3. Thus h goes on the wire before the label,
each two-bit field low bit first.

Reset the label table each frame. Read the eight nibbles in socket order.
For nibble v, label = floor(v/4) and h = v mod 4. A new label must equal
the number of distinct labels already seen. Store that socket and h.
On its second occurrence pair the stored socket with the current socket
and compute s = 4 × stored h + current h. Reject any third occurrence.
Require exactly two occurrences each of 0,1,2,3. Output in label order,
even when the second ends arrive in a different order.

## Timing tolerance

RATE_TOL = 0.02. All times scale together by 0.98..1.02. Each edge may
also move independently by ±40 ns (2 samples). Use this exact receiver test,
which allows independent run variation and requires no common rate fit.

Skip all leading high samples. The first falling edge starts slot 0.
Expand each maximal constant run from there, except the very last run,
into k copies of its level. Require the unique integer k in 1..19 with
`196k - 4 <= run length in samples <= 204k + 4` (nominal 200k).
The windows are disjoint. Count across character and gap boundaries
without splitting runs before this test. A run can include up to nine
character bits and ten gap bits.

The final run must be high. Let p be the number of expanded bits since
the first fall modulo 50, before expanding this last run. Set k = 50 - p.
Require 1 <= k <= 19 and at least 196k - 4 high samples in this run.
Append k ones. Extra trailing high samples are unlimited.
Split the result into successive frames of 50 bits. Require zeros at
slots 0,10,20,30 and ones at slots 9,19,29,39 and 40..49 (zero-based).
Slots 10j+1 through 10j+8 are the data of character j.

## Errors

Empty or entirely high captures give no messages and no error. Otherwise
require at least one initial high sample and only sample values 0 and 1.
Reject the whole capture on the first violation of any rule, including
unmatched run lengths, short final high, partial frames, wrong start,
stop or gap bits, label order or counts. Report an error and no messages.
Never skip pulses or resynchronize. Damage that still satisfies all rules
yields the resulting messages in frame order without error.

## Example

For `[[0,5,13],[1,3,2],[2,7,9],[4,6,7]]` the labels in socket order are
0 1 2 1 3 0 3 2, first seen as 0 1 2 3 and each used twice. The h values
are 3 0 2 2 1 1 3 1. Closing labels 1,0,3,2 gives settings 4×0+2 = 2,
4×3+1 = 13, 4×1+3 = 7 and 4×2+1 = 9. The hex nibbles 3 4 A 6 D 1 F 9
pack as hex bytes 43 6A 1D 9F. In time order the characters are
`0110000101 0010101101 0101110001 0111110011` then ten ones.
Nominal edges in us from frame start, alternating from falling, are
`0 4 12 28 32 36 40 48 52 56 60 64 72 76 80 84 88 92 104 116 120 124 144 152`.
The final high lasts 12 bits to 200 us, requiring at least 2348 samples.
