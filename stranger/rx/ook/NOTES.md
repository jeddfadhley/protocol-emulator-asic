# NOTES: ook receive test (examiner)

## What protocol, and why

sigrok's `ook` decoder is not tied to one protocol: it decodes the demodulated data line of an
on-off-keyed radio link as NRZ, Manchester or differential Manchester, locking onto a preamble.
OOK itself has no spec, so I had to choose a real device protocol that has a public description.
I chose **Oregon Scientific protocol v3.0** (433.92 MHz weather sensors). It is the most widely
documented OOK sensor protocol, the decoder's own comments mention Oregon preambles, and its
"preamble of 1s" is what the decoder calls the 1111 preamble.

Source (from memory; no network here): "Oregon Scientific RF Protocol Description" (wmrx00
project, http://wmrx00.sourceforge.net/Arduino/OregonScientific-RF-Protocols.pdf), sections
"Version 3.0 Protocol" (1024 Hz data rate, Manchester, no bit doubling, 24-bit preamble of 1s,
sync nibble), "Version 2.1 Protocol" (Manchester polarity: 0 = off-to-on at mid-bit, 1 =
on-to-off; v3.0 uses the same coding without v2.1's doubled bits), "Message Formats" (nibbles
LSB first, sensor id 4 nibbles, channel, 2-nibble rolling code, flags nibble, sensor data,
8-bit sum-of-nibbles checksum).

## Decoder settings

- `invert=no`: the line is high when the carrier is on, as an OOK receiver's data output is.
- `decodeas=Manchester`: the protocol is Manchester coded.
- `preamble=1111`: the Oregon preamble is a run of 1 bits, which shows as half-bit pulses.
  I fixed it instead of `auto` because `auto` picks between two interpretations by error
  count, which could flip on a message with few long pulses.
- `preamlen=7` (default), `diffmanvar=1` (default, unused in Manchester mode).

Annotation class `1111`: one text ('0'/'1') per decoded bit, so it carries every bit of the
message (preamble, sync, every field and the checksum). The other classes carry only frame
marks or error text.

Decoder quirk (checked against the decoder, written into expected()): the decoder ends a
frame on 2.5 bit periods of silence and then treats that silence as one more half bit. When a
message's last bit is 1 (on, then off) this produces that last bit normally; when it is 0 (off,
then on) the final carrier-off edge is shown as one extra '1'. expected() adds that '1'. The
signal itself carries exactly the protocol's bits.

## Message

`{"id", "channel", "rolling", "flags", "data"}`: the fields the sender puts on the wire. The
checksum is left out (a check field; the sheet says the host may drop check fields). Mapping
of nibbles to integers (first-sent nibble most significant for id and rolling) is my
representation choice; the spec prints ids nibble by nibble in sending order (e.g. "F824"),
which matches `id = n0<<12 | ... | n3`. Payload bits = 32 + 4 per data nibble.

Ranges: every field over its full width (the receiver must not validate channel or flags).
Data length 1 to 12 nibbles: real v3 sensors carry about 4 (temperature only) to about 10-11
(rain/wind) data nibbles; 1 and 12 widen this slightly as extremes. messages() always includes
one message with all-zero fields and 1 data nibble, one with all-ones fields and 12 data
nibbles (long runs of equal bits and the longest message), one with data drawn from {0, 15},
and three random ones; shuffled.

## Clock and message count

50 MHz. One bit is ~48,800 clocks, and a 12-data-nibble message is 116 bits (~5.7 M clocks at
the slow corner). 8 messages could not fit 40 M clocks with realistic lengths, so, as the rules
ask before lowering the clock, I use **6 messages** (worst case: lengths 1, 12 and four of 11,
slow corner, 10 ms gaps: ~34.7 M clocks; seen: 29-32 M). I did not shorten messages further
to keep the real length range.

## Timing (spec gives only the nominal rate)

| parameter | range | per | basis |
|---|---|---|---|
| bit rate | 1024 Hz +-2 % | message | v3.0 nominal 1024 Hz; no tolerance in the spec. Sensors run from a crystal, but the demodulated edges seen by a base station drift; +-2 % is a moderate real-world tolerance |
| on/off skew | carrier-on runs +-10 % of a half bit (off runs the opposite) | message | OOK receivers' slicers/AGC lengthen or shorten on-pulses; the decoder itself compensates for this ("skewed waveforms") |
| edge jitter | +-1 % of a bit period, uniform | edge | demodulator noise |
| gap between messages | 5-10 ms carrier off | message | real sensors repeat every ~40 s; the spec sets no minimum. I compress to 5-10 ms (>= ~5 bit periods: clearly not part of a message, short so the signal is not padded) |
| preamble | 24 bits, fixed | - | v3.0 fixes it |
| lead | 1,000 idle clocks | - | selftest rule |

Corners: **fast** = rate +2 %, on-runs short (-10 %), every edge jittered the full 1 % in the
direction that shortens on-runs further, gaps 5 ms. **slow** = rate -2 %, on-runs long
(+10 %), full jitter lengthening them, gaps 10 ms.

## Unsure

- Exact wording/sections of the Oregon PDF are from memory. In particular: the Manchester
  polarity for v3.0, the sync bits as sent (0101, which is nibble 0xA read LSB first), and the
  checksum nibble order (low first). TASK.md states each explicitly, so the receiver does not
  depend on my memory being right; the signal and the sheet agree.
- Some v3 sensors may send extra bits after the checksum (CRC/postamble); my sender sends
  none, and the sheet says so.
- Tolerances are my choice of realistic values, stated in TASK.md, since the spec has none.
