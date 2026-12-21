# Task g02: RECEIVE the protocol "Change Portrait"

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

### Change Portrait — two switch snapshots in one Manchester burst

## Wires

Wire 0 is DATA, driven by the sender, idle 0. Each sample is its integer level
at 50 MHz (one tick = 20 ns). An edge time is the index of the first
sample with the new level.

## Message

Each message is a JSON object such as `{"earlier": 10, "later": 6}`.
Its only fields are integers `earlier` and `later`, each 0 through 15.
Each snapshot holds four switch states (1 on, 0 off). A message carries
8 payload bits. Always visit the switches in order of bit weights
8, 4, 2, 1 (most significant first).

## Signalling

A half lasts 2 us (100 ticks). A Manchester bit occupies two consecutive
halves. Encode 0 as high then low (10) and 1 as low then high (01).
Concatenate halves without gaps. Equal adjacent levels merge into one run.

## Framing

1. Start each burst with four raw halves 1110.
2. Send four Manchester bits for A = earlier AND later, then four for
   O = earlier OR later. Both operations are bitwise.
3. For each switch where A and O differ, in switch order, send just its
   earlier bit. The number k of these direction bits is the number of
   ones in A XOR O. No bits are sent here for unchanged switches.
4. Send the XOR of the preceding 8+k Manchester bits as a Manchester
   parity bit. This makes their total including parity even. Exclude
   the raw start and the stop from this calculation.
5. Send a stop of low then high (01), return low and idle for at least
   40 us. The burst has exactly 24+2k halves before the return to idle.

For each switch read the pair (A bit, O bit). For 00 both states are
off, for 11 both are on, and 10 is illegal. For 01 take the next direction
bit as the earlier state and its complement as the later state.

## Timing tolerance

Begin with at least one idle sample before the first rise. Split bursts
at low runs lasting at least 1000 ticks. This is a split threshold only.
Each burst starts with a rise and includes the fall into idle. Between
these edges expand every complete run into halves of its own level.
The first run must last 290..310 ticks (three high halves). Each later
run lasts either 94..106 ticks (one half) or 192..208 (two halves).
This includes the low after the three highs, which may merge with the
first data half. Parse pairs starting immediately after the four raw halves.

All limits are inclusive. Require one real duration multiplier r for the
entire capture, initially in [0.98, 1.02] (RATE_TOL = 2%). Within each
burst allow a free time origin and independent jitter of ±2 ticks (40 ns)
on every edge. For **every pair** of burst edges, including the endpoints,
let n be 100 times the expanded half count between them and d their actual
separation in ticks. Intersect the allowed r range with [(d−4)/n, (d+4)/n].
The run windows alone are insufficient.

From each burst's final fall count g ticks to the next rise or to capture
end (sample count as exclusive end time). Require g+4 ≥ 2000·r, i.e.
intersect with r ≤ (g+4)/2000. This is the only gap test. Longer idle is
unlimited. Use exact fractions or cross products for all intersections.

## Errors

Reject the whole capture for a nonbinary sample, missing initial idle,
wrong start, invalid run or Manchester pair, illegal map pair, wrong
length, failed parity, wrong stop, empty final r intersection or truncation
including missing return to idle or insufficient final idle. Ignore no
glitches. Return no messages and an error on failure. Otherwise return
messages in order with no errors. Idle alone, even empty, is valid and
carries no messages.

## Example

For `{"earlier": 10, "later": 6}` the snapshots are 1010 and 0110.
A = 0010 and O = 1110. Weights 8 and 4 changed, so send 10 for them.
The five ones in `0010 1110 10` give parity 1. Grouped by field the halves
are `1110 10100110 01010110 0110 01 01`. Nominal edge times in us from
the first rise after initial idle are listed below.

- DATA rises at 0, 8, 12, 18, 26, 30, 34, 42, 50, 54.
- DATA falls at 6, 10, 14, 22, 28, 32, 38, 46, 52, 56.

The nominal minimum idle ends at 96 us.
