# rc_encode: examiner notes

## Sources (no network; from memory of the public datasheets)
- EV1527 OTP encoder datasheet (Silvan Chip / eV): "Code bits" (20-bit code
  C0..C19 + 4 data bits D0..D3 from keys K0..K3), "Code word" (preamble +
  24 bits), data-code timing (bit 0 = 4 osc clocks high + 12 low, bit 1 =
  12 high + 4 low, preamble = 4 high + 124 low). With T = 4 osc clocks: 0 =
  1T+3T, 1 = 3T+1T, sync = 1T+31T. DOUT is low when no word is sent.
- PT2262 datasheet (Princeton Technology), "Code word": address/data bits
  followed by one sync bit, same 1:3 / 3:1 / 1:31 proportions.
No URL is given in TASK.md because I can't confirm a stable public URL offline.

## Settings
- Linecoding `xx1527` (EV1527), remote model none (the decoder fixes the model
  to xx1527 itself). EV1527 is the most common chip in today's 433 MHz fobs. It
  is also the only line code whose decoder output has one annotation class
  carrying most of the message. With the PT2262 default, the classes are
  per-symbol ("0", "1", "f"), and none of them carries the word.
- ANNOTATION = code-word-addr: "Address 0x.. .. .." carries all 20 code bits
  (20 of 24 payload bits). The 4 data bits only appear in another class, so
  limits() reads them back from the waveform and compares them with the
  message. This is a content check, not timing. I added it so that every
  field is judged. TASK.md tells the programmer that all 24 bits are checked.
- T = 350 us. The datasheet sets T by the oscillator resistor and gives no
  single value. 350 us is the common value for 433 MHz fobs and the usual
  receiver default. I'm not sure of the datasheet's own typical value
  (roughly 300-400 us in practice).
- Clock 50 MHz: one word = 128T = 44.8 ms = 2.24 M clocks, which is less
  than 40 M.

## Framing decision
The EV1527 datasheet draws the preamble before the 24 bits. In a repeating
stream that is the same as PT2262's "bits, then sync". For a single word, the
last bit's low phase only ends with the next rising edge. Sending the sync
after the bits supplies that edge and keeps the line low at idle. So I chose
one word per message = C0..C19, D0..D3, then sync (1T high, >= 31T low).
TASK.md states this order explicitly. Real fobs repeat the word while a key
is held. One word per message keeps the expected texts one per message.
Repeats would carry no information. The word length is fixed by the
protocol, so messages can't vary in length; they vary in content instead.

Bit order: C0 first, with Ci = bit i of "code". D0 (key K0) first. The
decoder's address value uses the same convention (first bit = LSB).

## Messages
9-12 per seed. Always included: 0x00000/0, 0xFFFFF/F, 0x55555/A, 0xAAAAA/5,
a single set code bit with a single data bit, and a single cleared code bit
with a single cleared data bit. The rest are random, non-palindromic codes
(so bit order matters). The order is shuffled. Payload = 24 bits (20 + 4),
so the budget is 7 host words.

## Limits (limits())
The datasheets give no numeric tolerance (timing follows an RC oscillator).
I decided on +-10 % per pulse around nominal k*T with T = 350 us:
- bit 0: high 1T, low 3T; bit 1: high 3T, low 1T (EV1527 data-code timing);
- sync: high 1T, low >= 31T - 10 % (EV1527 preamble timing). There is no
  upper bound, because idle low may follow;
- line low at start and between and after words, no extra pulses (DOUT
  idle low);
- 24 bits per word, followed by the sync, matching the message (data bits
  included).
At 50 MHz a correct transmitter meets all of these exactly, so 10 % costs
nothing. The decoder itself only checks long/short ratios of 1.5-5.

## MAX_CLOCKS / TAIL_CLOCKS
12 words x 2.24 M = 26.9 M. MAX_CLOCKS = 60 M (> 2x). TAIL_CLOCKS = 40T =
700,000. This covers the 31T sync low if finish() returns at the sync's
falling edge.

## Broken waveforms
- msb_first: code bits sent C19 first (wrong bit order). The decoder text is wrong.
- data_reversed: data bits sent D3 first. limits() content check catches it.
- no_data: data field missing (20 bits + sync). Decoder misframes.
- short_sync: sync low 20T, words back to back. The decoder reads it fine;
  the preamble limit catches it.
- slow_unit: T = 450 us (+29 %). The decoder reads it fine; the timing limit
  catches it.

## Unsure
- T value and the +-10 % tolerance (my decision, see above).
- Whether EV1527 labels D0 as K0 or K3. I chose D0 = K0, sent first. This
  matches the decoder's K0 = 21st bit.
