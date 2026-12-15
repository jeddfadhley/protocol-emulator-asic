# Examiner notes: ook (Round 5)

## Which protocol

sigrok's `ook` is a generic on-off-keying decoder (NRZ, Manchester, differential
Manchester), not one protocol. To test "a real device of this protocol" I had to
pick one concrete OOK protocol it decodes. I chose **Oregon Scientific version
3.0** weather-sensor messages:
- the decoder was written for Oregon Scientific sensors (its own docstring
  talks about the "Oregon 1 preamble", and upstream sigrok stacks `ook_oregon`
  on it);
- its Manchester mode with a preamble of '1' bits (half-bit pulses) is exactly
  the Oregon v2.1/v3 physical layer;
- v3.0 is the simplest current variant (v2.1 doubles every bit, inverted then
  normal; v1.0 is a 342 Hz protocol with a different preamble).

Spec relied on: "Oregon Scientific RF Protocols", v1.0
(OregonScientific-RF-Protocols.pdf, the commonly circulated public description):
- "Physical Layer: Version 3.0": Manchester, 1024 Hz data rate, 24 preamble
  '1' bits, sync nibble 0xA, nibbles sent LSB first.
- "Message Layout": sensor ID (4 nibbles), channel (1), rolling code (2),
  flags (1), then sensor-specific data nibbles, then checksum.
- "Checksum": 8-bit sum of the nibbles from the sensor ID to the end of data.
I had no network and worked from memory, so the section names are as I
remember them. Points I was unsure about, and what I decided (TASK.md
states the decisions, so the programmer does not depend on my memory):
- **Manchester polarity.** I believe the doc says a 1 bit is an on-to-off
  transition at mid-bit. That is also what the decoder reads as '1' with
  invert = no, so `1 = high, low` (high = RF on).
- **Checksum nibble order.** Sent low nibble first. rtl_433-style decoders
  nibble-swap the checksum byte, which matches this. Decided, stated in TASK.md.
- **ID / rolling-code nibble order.** High nibble first, so an ID written
  "F824" goes out as F, 8, 2, 4 (each LSB first). That is how IDs are written
  in the doc's sensor tables.
- **Postamble.** Some v3 sensors send a few trailing bits after the checksum.
  I left them out: they are variable and carry no information. TASK.md says
  nothing follows the checksum.
- Some sensors also have a CRC byte. Not used here.

## Settings

OPTIONS: invert=no, decodeas=Manchester, preamble=1111 (half-bit preamble
pulses = a preamble of 1s), preamlen=7 (default filter), diffmanvar=1
(unused). Every option is fixed.

Clock: 50 MHz. The longest frame is 116 bits (113 ms), about 5.7 M clocks,
which is far below 40 M, so the clock is not lowered.

## Annotation class

`1111`: one text '0'/'1' per decoded Manchester bit, covering the preamble,
sync, all nibbles and the checksum. No other class carries message content
(`frame` = R/T markers, `info` = errors, `nrz`/`diffman`/`1010` are unused in
this mode). With preamble=1111 the bits are emitted while the decoder streams
(no repeat at timeout).

Decoder quirk built into expected(): when a frame's last bit is 0
(off-then-on), the final RF-on half-bit runs into the idle line, and the
decoder reports one more '1' after the frame. This was measured on the
pinned decoder and depends only on the message bits.

## Messages

8 per seed (N_MESSAGES). Fields: id 0..0xFFFF, channel 0..15, rolling 0..255,
flags 0..15, data 1..12 nibbles. That is 9..20 nibbles before the checksum, which
covers real v3 sensors (temp/hum ≈7 data nibbles, rain ≈11).
- One all-maximum message: every field 15/0xFFFF/255, 12 data nibbles of 15.
  The nibble sum is 300, so the 8-bit checksum wraps.
- One all-zero message with a single data nibble. Its checksum is 0x00, so the
  frame ends in a 0 bit and exercises the decoder quirk.
- Four with real sensor IDs (F824, 1984, 2914, D874) and varied lengths.
- Two fully random. The order is shuffled.
I kept the count at 8 because the frames are about 0.1 s each. The selftest
decodes ~44 M-sample traces (it takes ~7 min). More messages would not test
more of the protocol.

Payload bits: 16 + 4 + 8 + 4 + 4/data nibble (the information fields; the
preamble, sync and checksum are framing or computed, not counted).

## Limits (limits())

The spec gives the nominal rate (1024 Hz = 32768/32, crystal-derived) but **no
numeric tolerance** and no inter-message spacing for a burst. I had to choose:
- **Bit rate 1024 Hz ±1 %**, from a least-squares fit of each frame's edges to
  a half-cell grid. The rate comes from a 32.768 kHz crystal, so a real sensor
  is within ppm; 1 % is generous. It still rejects a "1 ms bit" (1000 Hz,
  −2.3 %) mistake, which the decoder itself accepts because it only measures
  relative to the preamble.
- **Every edge within ±10 % of a bit cell** of the fitted grid (jitter/skew).
  Real OOK transmitters skew on/off times by up to ~10 %, so this tolerance
  allows that.
- **No level longer than one bit inside a frame.** A low run over 1.5 bits
  separates frames, and a high run over 1.5 bits is an error.
- **≥ 10 ms RF off between messages**, from the end of the last bit cell to the
  next rising edge. This is a test setting, not a spec figure: real sensors
  repeat every ~40 s. The decoder needs only 5 half-cells (2.4 ms) to close
  a frame, so 10 ms gives it about 4× that.
- The line is low at the start.

## MAX_CLOCKS / TAIL_CLOCKS

MAX_CLOCKS = 2 × (8 × (116-bit frame + 10 ms) + 20 ms) ≈ 100.6 M clocks (2 s).
TAIL_CLOCKS = 600,000 (12 ms) > the decoder's 2.4 ms timeout.

## Broken waveforms

- `rate_1000hz`: 1 ms bit cells. Texts still match; the bit-rate limit catches it.
- `msb_first`: every nibble MSB first (wrong bit order).
- `no_checksum`: the checksum is left out.
- `checksum_swapped`: the checksum's high nibble is sent first.
- `short_gap`: only 3 ms between messages. The decoder still splits them; the gap limit catches it.
