# Examiner notes: rgb_led_ws281x

## Spec used
Worldsemi WS2812B datasheet, the 800 kHz version with T0H 0.4 us / T1H 0.8 us
/ T0L 0.85 us / T1L 0.45 us (each +-150 ns), RES above 50 us
(https://cdn-shop.adafruit.com/datasheets/WS2812B.pdf). Sections:
"Data transfer time" (timing table), "Sequence chart" (0 code, 1 code, RESET),
"Cascade method" / "Data transmission method" (each LED takes the first 24
bits and passes on the rest), "Composition of 24bit data" (G7..G0 R7..R0
B7..B0, high bit first). I worked from memory because there is no network.

Why WS2812B: it is the most common part of the family and the decoder's
defaults (GRB) match it. Other datasheets disagree. The original WS2812 says
0.35/0.8 and 0.7/0.6 us, and the later WS2812B-V5 says T0H 220-380 ns and
RES 280 us. I name one document and its numbers in TASK.md so the programmer
is not guessing. A transmitter centred on the nominal 0.4/0.85 and 0.8/0.45
us values with RESET >= 280 us passes my limits.

## Settings
- `wireorder` GRB, `textorder` RGB[W] (the decoder's defaults, fixed
  explicitly). GRB is the WS2812B wire order.
- Clock 50 MHz. The shortest frame is 1 pixel, about 30 us plus a 50 us reset,
  far below 40 M clocks, so the clock is not lowered.
- Channel `din` is trace bit 8 = uo_out[0]. It is a push-pull output and
  nothing replies, so there are no peers().

## Message and annotation
- One message is one frame for the string: a list of 1..64 `[r, g, b]` pixels.
  Payload is 24 bits per pixel, so the host gets 3n+4 words.
- The annotation is `rgb`, one "#rrggbb" text per pixel. It carries all
  24 bits; the per-component classes carry only 8.
- Messages: 12 frames. The sizes always include 1, 2, 3 and 64 (a typical 60/m
  strip, still under the 1,024-word packet RAM); the rest are random 1..64.
  Pixels are fully random or drawn from {00, FF, 80, 01, 55, AA, 7F, FE}.
  Fixed witnesses go into the largest frame: black, white, pure R/G/B,
  80/01 patterns and 12/34/56. The single-pixel frame ends in FFFFFF so it
  ends in a 1 bit. This checks how the last bit before RESET is decoded, and
  it makes sure a wrong colour order or bit order changes the texts.

## limits() (all from "Data transfer time" / "Sequence chart")
- Per bit, classified by the expected bit value from the messages:
  T0H 250..550 ns, T0L 700..1000 ns, T1H 650..950 ns, T1L 300..600 ns. This is
  the datasheet's +-150 ns, no tighter and no looser, compared exactly at 20 ns
  resolution. The datasheet's TH+TL = 1.25 us +-600 ns follows from these
  limits and is not checked separately.
- The low time of a frame's last bit merges into RESET and is not checked.
- RESET: low "above 50 us", read as strictly > 50 us (>= 2501 clocks).
  This is also exactly the decoder's threshold (skip 2501). I checked it:
  a low of 2500 clocks fails and 2501 passes.
- Inside a frame, a low longer than TL max (1.0 us) but not a RESET is
  reported. Real LEDs latch partway on such a stall.
- The trace must start low. It must have exactly len(msgs) frames between
  RESETs, each with 24 x pixels bits, and the last frame must be followed by a
  RESET. The decoder would accept two messages run together without a RESET
  (it concatenates pixels), so this check is needed.
- MAX_CLOCKS 5 M: 12 x 64 pixels at the slowest legal bit (1.55 us) with
  300 us resets is about 1.62 M; I allowed about 3x for host and start-up
  time. TAIL_CLOCKS 10,000 (200 us), more than the 50 us the decoder needs to
  close the last frame.

## Broken waveforms (all fail in the selftest; each also fails limits() alone)
- `rgb_order`: sends R,G,B instead of G,R,B.
- `lsb_first`: sends each colour byte LSB first.
- `short_reset`: 20 us between frames (some sources say about 10 us works).
- `pixel_stall`: a 3 us pause between pixels (a FIFO underrun).
- `ws2811_slow`: WS2811 400 kHz timing (0.5/2.0, 1.2/1.3 us).
- `t0h_long`: the 0 code is high for 600 ns, which still decodes as 0. Only
  the T0H limit catches it.

## Unsure
- Which datasheet revision to use (see above). I chose the widely copied
  800 kHz WS2812B sheet and stated its numbers in TASK.md.
- Whether "above 50 us" includes 50 us. I chose strictly above, which also
  matches the decoder.
- I require one frame per message, latched by its own RESET. The protocol
  allows that, and it is how a string is refreshed; TASK.md states it.
