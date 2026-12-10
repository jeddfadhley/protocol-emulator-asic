# maple_bus examiner notes (Round 5)

## Sources
- Marcus Comstedt, "Maple bus wire protocol", http://mc.pp.se/dc/maplewire.html: the two lines
  SDCKA/SDCKB (idle high, both sides drive them), the start pattern (SDCKA low, 4 SDCKB pulses,
  SDCKA high), the bit transfer (the lines take turns: one falls as the clock while the other
  holds the bit), the end pattern (SDCKB low, 2 SDCKA pulses, SDCKB high), and the ~2 Mbit/s rate.
- Marcus Comstedt, "Maple bus", http://mc.pp.se/dc/maplebus.html: the frame (header word
  = additional-word count, sender AP, recipient AP, command; then the data words; then an XOR
  checksum byte), the AP address layout (port in bits 7-6, main peripheral bit 5, sub-peripherals
  bits 4-0), and the command codes (1..14, negative codes -1..-5 for error replies).
- I quote both from memory (no network). I name the topics I use, not numbered sections, because
  those pages have no section numbers and I can't check their headings. The sigrok decoder agrees
  with this picture: it reads length, src, dst, cmd in that order, so 32-bit words go out MSB first.

## Choices
- **Pins / channels.** SDCKA = uio[0] (trace bit 0), SDCKB = uio[1] (bit 1). Both sides drive
  these lines on a real bus, so they go on bidirectional pins. They are pulled up, so idle is high.
  There is no peer: the chip only sends frames. A peer that replies would only matter for a
  host that waits for responses, and no reply is needed to test the sending side.
- **Clock.** 50 MHz. The longest frame (255 words) is about 4.1 ms, far below 40 M clocks.
- **Bit rate.** 2 Mbit/s (500 ns cell = 25 clocks). This is the bus's one standard rate.
- **Annotation class `data`.** It carries the data-word bytes, which are most of every message.
  Gap: src, dst and cmd appear only in their own classes, so the texts don't check them.
  The decoder does check indirectly: the length byte must match the frame (else a size-error
  annotation, which fails the judge), and the checksum covers the header (a checksum mismatch
  is an error annotation too). But a frame with a wrong cmd/dst/src *and* a checksum computed
  over those wrong bytes would pass. I accept that because the contract allows only one annotation
  class, and limits() is for timing only.
- **Messages.** There are 12 per seed. The sizes always include 0, 1 and 255 (the 8-bit length
  maximum) and one size from 100 to 254; the rest are 2..64. In the first two messages, the
  header extremes are cmd/dst/src = FF/FF/00 and 00/00/FF. The other commands come 70 % from
  the spec's code list and otherwise from 0..255. Addresses are drawn as host, main peripheral
  (with any subs mask) or a single sub-peripheral, on any port. Data words are random 32-bit
  values, with 0, FFFFFFFF and alternating patterns mixed in.
- **Payload bits** = 32 x (1 + words): the header word (the length byte is information: it
  says how many words follow) plus 32 per data word. The checksum and patterns are framing.
- **MAX_CLOCKS = 5,000,000.** The worst case for these message rules is at most 1161 data words
  plus 12 headers and checksums, at the slowest allowed cell of 30 clocks: about 1.12 M clocks.
  Host writes that don't overlap the wire add about 0.3 M on the RTL (128 clocks a word),
  plus setup. So about 1.6 M in total, and 5 M gives more than 3x. A synth trace is about 0.6 M.
- **TAIL_CLOCKS = 2000.** The decoder closes a frame at the end pattern's last edge (SDCKB rising).

## Limits (limits())
The public pages give no tolerance numbers, so I decided the figures and wrote them in TASK.md.
1. **Edge spacing around falling edges, 100 ns.** The receiver samples on the clock line's fall
   (maplewire, bit transfer), so the data line must be stable before and after it, and every
   pulse (clock pulses, start/end pattern pulses) must be visible. The rule: no edge on either line
   may be within 100 ns of any fall on either line. In a correct stream every fall is
   a clock fall (the line that just clocked can only stay low or rise for the next bit, and the line
   that held data can only rise before it clocks), except an initial SDCKB fall when the first bit
   is 0. So the rule is a setup + hold + pulse-width rule. Rises may coincide.
   100 ns (5 clocks) is a fifth of a bit. A 3-phase (167 ns) or 2-phase (250 ns) layout passes
   easily; changing data in the same instruction as the clock, or one clock before it, fails.
2. **Bit cell 400..600 ns (500 ns +-20 %),** from one clocking fall to the next, over the whole
   stream from the length byte's first bit to the checksum's last bit (maplewire, ~2 Mbit/s).
   This also means no pauses between bytes or words. The bus is self-clocked, so the real tolerance
   is loose. ±20 % still accepts the ~480 ns cells I remember (unverified) from Dreamcast measurements and rejects a divider
   off by 2. The end pattern pulses and the gaps between frames are checked only by rule 1.
   I'm not sure of this: neither ±20 % nor "no pause inside a frame" is a number from the spec.

## Broken waveforms
- `lsb_first`: each byte sent LSB first (wrong texts, size error).
- `little_endian_words`: 32-bit words sent in memory (little-endian) byte order.
- `no_checksum`: the XOR byte is missing (the decoder reports a size error).
- `rate_4mbps`: 240 ns cells (a clock divider off by two). The decoder still decodes it; limit 2 rejects it.
- `data_late`: the data line changes 20 ns before the clock falls. The decoder still decodes it; limit 1 rejects it.

## Unsure
- The exact page/section wording of the sources (quoted from memory).
- The tolerances (see the limits above). No minimum inter-frame idle is required beyond rule 1. I know
  of no published number for it.
