# caliper receive test: examiner's notes

## Sources
- Shumatech, "Chinese scales" (http://www.shumatech.com/support/chinese_scales.htm):
  the scale's data port, the CLK/DATA pair, frames repeated at a slow rate.
- Instructables, "Reading Digital Callipers with an Arduino / USB": the 24-bit
  format: 24 bits LSB first, bits 0-15 value, bit 20 sign, bit 23 inch.
- Both are informal descriptions of reverse-engineered devices; there is no
  formal standard and no stated tolerances. No network in this session, so
  every figure below is from memory of those pages and of real calipers.

## Settings and decoder
- DECODER `caliper`, CHANNELS clk=bit 16 (ui_in[0]), data=bit 17 (ui_in[1]).
- OPTIONS: timeout 10 ms (the default; frames are >= ~99.6 ms apart and bits
  <= 16.2 us apart, so the timeout only fires between frames, with an empty
  buffer, and never warns); unit `keep` (the receiver reports the wire's unit
  bit, so no conversion); changes `no` (every frame is shown, so each message
  gives exactly one text).
- ANNOTATION `measurement`: its long text carries the value, sign and unit,
  i.e. the whole message. (The other class only carries warnings.)
- Polarity: the decoder samples DATA on the rising CLK edge and reads high
  as 1. Raw calipers (1.5 V logic) are usually read through an inverting
  transistor stage; I define the signal as a monitor behind that stage sees
  it: CLK idles low with one high pulse per bit, DATA idles low. TASK.md
  says so. Unsure whether every caliper's raw polarity matches; the
  receiver only needs the convention stated on the sheet.
- Unused bits 16-19, 21, 22 are sent as 0 (as observed on real calipers);
  they are therefore not part of the message.

## Messages
- {"value": 0..65535, "negative": bool, "inch": bool}; payload 18 bits.
- 6 messages per test (not 8-16): the caliper's frame rate is the limit.
  With frame periods up to 150 ms, 6 messages take at most 5 x 150 ms + lead
  = 37.6 M clocks at 50 MHz (fits 40 M); 7 would not. 50 MHz is kept since
  >= 4 messages fit (the rule allows fewer messages before a lower clock).
- Drawn: full scale 65535 inch (32.7675 in), zero (either unit), a negative
  odd inch count (0.0005 in resolution), a negative mm count with bit 15
  set, a positive mm count, and a bit pattern (0x5555/0xAAAA/...) with random
  sign and unit; shuffled. Negative zero is not drawn (a real caliper does
  not send it, and the decoder would show it as "0.0").

## Timing (each per frame unless stated; corners in brackets)
| parameter | range | fast | slow | basis |
|---|---|---|---|---|
| CLK period | 10-16 us | 10 | 16 | ~13 us nominal (~77 kHz) on real calipers, RC oscillator spread ~±25 % |
| CLK high time | 25-50 % of period | 25 % | 50 % | pulse width varies between models |
| DATA change point | 10-50 % into CLK low | 50 % (least setup) | 10 % | DATA changes after the falling edge, stable at the rising edge |
| edge jitter | ±0.2 us per edge | 0 | 0 | oscillator / firmware jitter |
| frame period (start to start) | 100-150 ms | 100 | 150 | normal output rate ~7-10 frames/s |
| lead idle before first frame | 20 us - 1 ms (>= 1000 clocks) | 1000 clocks | 1 ms | the receiver starts at an arbitrary point between frames |

Unsure: the exact normal frame rate (sources I recall say roughly every
100-150 ms; some calipers may be slower, ~300 ms, which could not fit the
clock budget) and the exact bit clock (I recall ~13 us). The "fast mode"
(~20 ms) described by Shumatech belongs to the older 48-bit format, so
it was not used. Gaps are the protocol's own frame spacing, not padding.

## Reply
None: the caliper port is output-only; no acknowledge exists.
