# Examiner notes: i2s (Round 5)

## Spec relied on
Philips Semiconductors, "I2S bus specification", Feb 1986, revised June 5,
1996 (republished by NXP as UM11732; the decoder points at the old
`I2SBUS.pdf`). Sections: "Basic interface design" (serial data: two's
complement, MSB first, latched on the leading/rising SCK edge; word select:
0 = left, 1 = right, WS changes one clock period before the MSB),
"Timing" (Fig. 3, transmitter timing: T, tHC, tLC, tdtr, thtr, and the
worked example). No network here, so all of it is from memory of the spec.

## Settings
- Philips I²S format, transmitter = clock master (the common configuration;
  the chip drives SCK, WS, SD; no peer, so no peers()).
- fs = 48 kHz, 64 fs bit clock, 32-bit words → SCK 3.072 MHz. This is the
  most common real setting (48 kHz audio, 64 fs, 24/32-bit codecs). It is
  not an integer divisor of 50 MHz (16.276 clocks); with ±10 % a transmitter
  may use a fixed 16-clock period (+1.7 %) or a 16/17 pattern. synth() uses
  the 16/17 pattern, data changed on the falling edge.
- Chip clock 50 MHz: a frame is ~1,042 clocks, far below 40 M.
- Pins: SCK 8, WS 9, SD 10 (uo_out[0..2]): only the chip drives them.

## Message
One message = one block of 1..8 stereo frames, `[[left, right], ...]`,
signed 32-bit ints. 12 messages per test. messages() forces at least one
1-frame and one 8-frame block and places the pairs (min, max), (max, min),
(0, -1), (-1, 0), (0x55555555, 0xAAAAAAAA) both ways, (1, -2) at random
slots; other samples are 35 % drawn from a list of extremes, otherwise
uniform. Payload bits = 64 per frame (host budget 8n + 4 words).

## Annotation class
The decoder emits only "left", "right" and "warnings"; each of the first two
carries half the content. I chose "left" and, because the judge only
compares one class, limits() decodes the right-channel words itself (same
framing as the spec: WS lead of one period) and compares them with the
messages. This is a content check, not a timing one; I list it in TASK.md
("the judge checks the content of both channels"). Without it a hand-in
could send garbage on the right channel and pass. Warning annotations
(word-length change) fail the judge anyway.

## Stream framing decisions
- The decoder (like a real receiver) closes a word when WS changes, one
  period after the change. So the very first word needs one period with WS
  low before its MSB; I state this in TASK.md as the spec's "WS changes one
  clock period before the MSB" applied to the first word.
- SCK may stop between messages (host may be slower than the wire, esp. on
  RTL), resting low. It must not run idle/silent frames: they would decode
  as extra samples. A real stream would send silence; here the messages
  define the whole stream. This is the one rule driven by "the messages
  define what is on the wire" rather than by the spec; it is in TASK.md.
- SCK must return low after the last bit: the decoder outputs the last word
  only after the falling edge, and it is the stated resting level.

## Limits (all in TASK.md)
Timing section, Fig. 3, transmitter as master. My recollection of the
spec's worked example: "transmitter with data rate 2.5 MHz (±10 %): minimum
clock period 360 ns; tHC, tLC ≥ 0.35 T = 126 ns; tdtr ≤ 0.8 T = 288 ns;
thtr ≥ 0" — i.e. T in these limits is the minimum period, and ±10 % is the
spec's own example tolerance. Applied to 3.072 MHz:
- period 0.9T..1.1T = 293.0..358.1 ns (15..17 clocks), inside messages;
- tHC, tLC ≥ 0.35 × 293.0 = 102.5 ns (≥ 6 clocks);
- tdtr ≤ 0.8 × 293.0 = 234.4 ns (≤ 11 clocks after the rising edge);
- thtr ≥ 0: at 20 ns sampling a change on the same clock as the rising
  edge is a race (and the decoder would latch the new value), so it is
  rejected;
- after a pause there is no "previous period"; I require the receiver's
  0.2 T (58.6 ns, 3 clocks) before the next rising edge, which is what
  tdtr ≤ 0.8 T leaves inside a message.
Unsure: whether the ±10 % is a frequency or period tolerance (I used
period), and whether T for tdtr should be the actual period instead of the
minimum (with the minimum it is slightly stricter only for long periods:
≤ 11 clocks after the edge; changing on the falling edge, the natural
design, is 8 clocks and passes).

## MAX_CLOCKS / TAIL_CLOCKS
Wire time at the slowest legal SCK: 96 frames × 64 × 17 + 17 ≈ 104,500
clocks; synth traces are ~80 k. MAX_CLOCKS = 2,000,000 leaves room for host
time per message on the RTL bench (>10× wire time). TAIL_CLOCKS = 2,000:
the decoder closes the last word at the next falling SCK edge (~8 clocks).

## Broken waveforms
- lsb_first: words shifted out LSB first.
- left_justified: WS changes with the MSB (MSB-justified format, no
  one-period lead).
- no_start_lead: first MSB sent without the leading WS-low period.
- sck_18_clocks: divider rounded to 18 clocks (360 ns > 358.1 ns).
- short_sck_high: 16-clock period, high only 4 clocks (80 ns < tHC).
- late_data: WS/SD change 13 clocks after the rising edge (> tdtr).
- right_silent: right channel sent as zeros (caught by the content check).
