# Examiner notes: uart (Round 5)

## Spec basis
UART has no single standard. With no network, I worked from memory of:
- **ITU-T V.1**: binary 1 = mark, binary 0 = space. I take the idle and
  stop level as mark = logic high (a non-inverted logic-level UART, as on
  every MCU TX pin).
- **ITU-T V.4**: start-stop character: start element (space, one unit),
  information bits with bit 1 (least significant) first, stop element
  (mark). V.4 itself describes 7-bit IA5 + parity; I use the same structure
  with 8 data bits and no parity (8N1), the format almost every device uses.
- **ITU-T V.14**: start-stop characters coming from the DTE; the stop element
  is at least one unit interval, and the signalling rate lies within the
  *basic range* of +1 % / -2.5 % of nominal. I remember the numbers clearly
  but not the exact clause numbers, so TASK.md names the recommendations
  and what each one covers, not clause numbers.

## Settings
115200 bit/s 8N1, LSB first, idle high: the most common UART setting in
practice. No parity, so the frame has no check field. The decoder options are
all fixed explicitly in OPTIONS (format hex, sample point 50 %, no packets).
Clock 50 MHz: one frame is ~4340 clocks, far below 40 M, so no reduction.
Nominal bit time 434.03 clocks. The manual's own UART example (432
clocks/bit, +0.47 %) falls inside the range, so it doesn't contradict it.

## Annotation
`tx-data`: one text per byte, the byte value. That's the only class that
carries the message content (the bit and start/stop classes don't). Channel
`tx` = trace bit 8 = uo_out[0]. Expected texts = two-digit upper-case hex
per byte, in order. TASK.md doesn't mention the text format.

## Messages
12 messages, each a list of 1..32 bytes. Each set always has lengths 1, 2
and 32 (the extremes), and the rest are random 1..32. About 30 % of bytes
come from an extremes pool (00, FF, 55, AA, 01, 80, 7F, FE, 0F, F0), and
00/FF/55/AA are forced to appear at least once. 0x00 gives the longest
space run (9 units, just short of a break); 0xFF gives the shortest frame
content (only the start element). Payload bits = 8 x bytes, so the
budget is bytes + 4 host words.

MAX_CLOCKS = 4,000,000: the worst case is 12 x 32 x 10 units at the slowest
legal bit time (445.2) = 1.71 M clocks, and 2x that is 3.42 M. The extra
leaves room for idle time from host latency. TAIL_CLOCKS = 10,000 (> 2 frames), so
a finish() that returns while the last character is still in the shift
register still gets that character recorded and decoded.

## Limits (hidden.limits)
For each falling edge that starts a character:
1. Rate (V.14 basic range): there must be some Tb in [T/1.01, T/0.975] =
   [429.7, 445.2] clocks such that every edge within 9.5 nominal units
   lies within JIT = 2 clocks of k x Tb. The decoder resynchronises on
   every start edge and samples at mid-bit, so it accepts about ±5 %. This
   check is the one that holds the transmitter to its own tolerance. JIT
   = 2 clocks (0.5 % of a unit) allows for whole-clock edge quantisation
   of a fractional divider.
2. Stop element (V.4/V.14 >= one unit): next start (or end of trace) at or
   after s + 9 x Tb + T_MIN - JIT. Decision: the stop is held to the
   *shortest legal* unit (T/1.01), not to the character's own Tb. That's
   the looser of the two readings, and I picked it so as not to be tighter
   than the spec. A stop of 0.99 unit at 434 passes; 0.98 fails.
3. Mark >= T_MIN before the first start element (each start element
   follows a stop element or idle mark). The line may be low out of reset
   before that: the uo_out reset level depends on the reset strap, which
   the programmer may not control.
4. The line ends at mark.
No limit on idle length between characters or messages (start-stop allows
any idle). No break check: a break would show up as decoder frame errors or
extra/missing texts.

## Broken waveforms
- `bit_time_48mhz`: divider computed for a 48 MHz clock (417 clocks, +4.1 %).
  The decoder still reads every byte correctly. Only limit 1 rejects it.
- `bit_time_slow`: 448 clocks/bit (-3.1 %). Decoder passes; limit 1 rejects it.
- `msb_first`: wrong bit order; the decoder texts differ.
- `short_stop`: stop element 0.6 unit between back-to-back characters.
  The decoder samples the stop at mid-unit and accepts it; limit 2 rejects it.

## Unsure about
- Exact V.14 clause numbers (see above), and whether to apply V.14's
  DTE-to-modem rate range to a generic UART. There's no better public
  number for transmitter tolerance. The common ±2 % app-note budget would
  be stricter on the fast side, so I kept V.14's +1 %/-2.5 %.
- The asymmetric range is lopsided: +1 % (fast) is tight. 430 clocks/bit
  (+0.94 %) passes and 429 (+1.17 %) fails. A divider rounded to 434 or
  435, or the manual's 432, is well inside.
