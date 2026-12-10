# NOTES: numbers_and_state (examiner)

## What the "protocol" is
sigrok's numbers_and_state is not a wire protocol with a standard: it reads
a set of logic lines as one parallel bit pattern, optionally sampled on a
clock edge, and shows the pattern as a number. There is no standards
document. I made it a concrete, realistic bus: a **synchronous parallel
word bus** (a clocked data port, as used by parallel-output ADCs, latch /
FIFO write ports and debug state ports), with the receiver taken to be a
74HC574 octal positive-edge D register. Documents relied on:
- 74HC574; 74HCT574 datasheet (NXP / Nexperia), "Dynamic characteristics"
  table, VCC = 4.5 V, -40..+85 C column: tsu (Dn to CP) 15 ns, th 5 ns,
  tW (CP pulse width) 20 ns, fmax 24 MHz. These numbers are from memory
  (no network); I am fairly but not fully sure of them. At 20 ns per chip
  clock, any tsu in (0, 20] ns and th in (0, 20] ns give the same check,
  so small errors in the remembered values do not change the verdict.
  fmax does matter: anything between 20 and 25 MHz gives "rising edges at
  least 3 clocks apart"; I chose the industrial-range column (24 MHz).
- Two's complement (generic; bit 5 weight -32).
- Public description of the decoder: sigrok wiki "Protocol decoder:
  Numbers and state" (named here only; nothing from it is in TASK.md).

## Settings and why
- Pins: only 7 chip-only outputs (8-14). CLK on 8, D0..D5 on 9..14, so a
  6-bit word. uio pins are for lines the other side also drives; nothing
  does here.
- Decoder options: clkedge rising, count 6, interp signed, fracbits 0,
  format "-" (native decimal). Signed exercises the sign bit (offset binary
  and bit-order mistakes are visible). ieee754 is impossible with 6 lines
  (needs 16/32/64; and its 16-bit path is broken in this decoder anyway);
  enum without a map file prints the same number as unsigned.
- Annotation class: "number", the interpreted value (the message content).
  "raw" carries the same bits but not the interpretation.
- Clock: 50 MHz; a frame is a few hundred clocks.

## Decoder behaviour that shapes the test
The decoder emits a value only when the sampled pattern *changes*, with
the start of the trace (sample 0, not a clock edge) as the first pattern,
and never closes the last pattern. Hence:
- expected() = run-collapse of [0 (idle)] + every latched word, minus the
  last run. The idle bus must be 0 from sample 0 (pins 8-14 reset low).
- I added an **end-of-record word 0** after every message (my convention,
  not from any standard) so the last word of each message, including the
  last one, is followed by a different latched value and shows up. The
  last message never ends with 0 (forced in messages()).
- Repeats collapse in the decoder, so limits() also compares the full list
  of words latched at every CLK rising edge with the expected list (one
  edge per word, park word after each record). This is a framing check,
  not a timing check; I added it because the decoder cannot see a missing
  or doubled repeated word, and TASK.md states the rule.

## Messages
12 messages, lengths {1,1,2,3,4,5,7,8,10,12,16,16} in rng order; words are
mixed: 30% extremes (-32, 31, -1, 0, 1, -31, 30), 15% repeats of the
previous word, rest uniform; -32, 31, -1, 1 forced in somewhere.
Payload bits = 6 per word. Host budget ceil(6n/8)+4 >= n for n <= 16, so
one host word per bus word fits; packing is not required.

## Limits (limits())
- idle at start: CLK low, D = 0 (TASK "Idle").
- tsu >= 15 ns: data at the rising-edge clock equals data one clock before.
- th >= 5 ns: a change one clock after the edge is 20 ns: no extra check.
- fmax 24 MHz: rising edges >= 41.7 ns apart (>= 3 clocks).
- tW >= 20 ns: always met at one sample per clock; not checked.
- latched word list equals every record + park 0.

## MAX_CLOCKS / TAIL_CLOCKS
At most 97 edges; host writes over SPI cost a few hundred clocks each and
program load ~100 writes, so a correct hand-in needs well under 200k
clocks. MAX_CLOCKS = 4,000,000 (>> 2x). TAIL_CLOCKS 10,000 (the decoder
needs nothing after the park edge; it is just idle).

## Broken waveforms
- setup_violation: data and CLK rise on the same clock (0 ns setup).
- msb_first: D0 carries the MSB (bit order reversed).
- offset_binary: sign bit inverted (offset binary instead of 2's complement).
- clock_too_fast: 40 ns clock period (25 MHz > fmax 24 MHz).
- no_end_of_record: the park word after each record is missing.

## Unsure
- The exact 74HC574 numbers (see above).
- The end-of-record word is my invention, needed so the decoder shows every
  message's last word; it is stated plainly in TASK.md.
