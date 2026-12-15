# Examiner notes: caliper

## Sources
- [S] ShumaTech, "Chinese Scales" (http://www.shumatech.com/support/chinese_scales.htm),
  section "24-bit protocol" (and its note on fast mode). This is the de-facto
  public spec; there is no formal standard. Also the Instructables article
  "Reading Digital Callipers with an Arduino/USB" (same 24-bit word). Both are
  named in the decoder's docstring; I worked from memory of them (no network).
- The decoder (decoder/caliper/pd.py) was read only to know what it shows and
  what it does not check; nothing from it is in TASK.md.

## Settings
- Decoder options: timeout 10 ms (default), unit "keep" (show the packet's own
  unit, so the inch bit is visible in the text), changes "no" (show every
  packet, so repeated readings still count).
- Annotation class: `measurement` — the only class that carries message content
  (value, sign, unit). The other class is warnings only.
- Pins: CLK on 8 (uo_out[0]), DATA on 9 (uo_out[1]). The caliper is the only
  driver of both lines, so output-only pins.
- Clock 50 MHz: one packet is ~0.32 ms (16,000 clocks), far under 40 M.
- Fast mode (~20 ms per packet) rather than the normal ~3-10 packets/s rate: it is
  a real mode of these scales and keeps the 12-message trace at ~0.25 s
  (~12 M samples) instead of seconds; the pure-Python decoder and judge
  handle that in reasonable time.
- Polarity: logic levels as seen by an analyser/reader after level shifting
  (the scales' raw 1.5 V output is often inverted by a transistor stage in
  readers). I fixed: CLK idles low, 24 high pulses, DATA valid at the rising
  edge — the reading under which the decoder (samples on rising edge) and the
  spec agree. UNSURE: the raw-scale polarity in [S]; I state the fixed
  convention in TASK.md so the programmer does not need to guess.

## Messages
`{"counts": 0..65535, "negative": 0/1, "inch": 0/1}`. The spec's magnitude
field is 20 bits, but the decoder only reads bits 0-15 (bits 16-19 are ignored),
so values above 65535 would not be checkable; counts are limited to 16 bits
(655.35 mm / 32.7675 in, beyond any real caliper anyway). Bits 16-19, 21, 22
are always 0. Every draw includes 0, 65535 (mm and negative inch), 1 (negative
mm, positive inch), 0xAAAA and 0x5555 (alternating bits), plus 5 random values
of 4-16 bits with random sign/unit; shuffled. Negative zero is never drawn
(the decoder shows it as plain 0, so the sign bit would be untested there).
Payload bits: 22 (20-bit magnitude field + sign + unit) -> 7 host words.

Expected texts: signed counts / 100 with "mm", or / 2000 with "in", formatted
as Python prints a float (this is how the decoder prints them; a necessary
mirror of its output format).

## Limits (limits()), all [S] 24-bit protocol / fast mode
The spec gives only approximate values (clock ~13 us, fast mode ~20 ms), no
formal tolerances. UNSURE; I chose bands that a real cheap scale (RC-clocked)
meets and that a polled/interrupt reader needs:
- CLK low at trace start and idle low between packets.
- Clock period in a packet 10-16 us (nominal 13 us, about +-20%).
- CLK high 3-13 us, CLK low inside a packet >= 3 us.
- Setup/hold: DATA unchanged from 2 us before a rising edge until the falling
  edge (change allowed on the falling-edge clock itself).
- 24 pulses per packet (pause >= 1 ms separates packets).
- Packet start-to-start >= 18 ms (fast-mode 20 ms minus 10%). The decoder
  itself would accept back-to-back packets, so this is the gap check.
No upper bound on the interval except MAX_CLOCKS (30 M = 0.6 s; a correct
transmitter needs ~12.2 M plus setup, so >2x margin). TAIL_CLOCKS 100,000
(2 ms): the decoder emits a packet at its 24th rising edge, so little tail is
needed.

## Broken waveforms
- msb_first: 24-bit word sent MSB first (wrong bit order) -> wrong texts.
- short_gap: packets 2 ms apart (no fast-mode gap) -> interval limit.
- fast_clock: 4 us bit clock (250 kHz) -> period / pulse-width limits.
- no_setup: DATA changes on the same clock as the CLK rising edge -> setup limit
  (the decoder alone would still read the new value and pass it).
