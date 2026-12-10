# ir_irmp examiner notes (Round 5)

## Sources
- NEC uPD6121 / uPD6122 remote-control transmitter data sheet (NEC Electronics):
  transmission code format (leader 9 ms + 4.5 ms, 16-bit custom code, 8-bit data
  code + inverted data code, stop burst), repeat code (9 ms + 2.25 ms + burst),
  108 ms frame cycle, all derived from a 455 kHz ceramic resonator
  (T = 256 / 455 kHz ~ 562.6 us; nominal 562.5 us = 9 ms / 16).
- SB-Projects "NEC protocol" page, https://www.sbprojects.net/knowledge/ir/nec.php
  (sections "Protocol", "Extended NEC protocol", "Repeat codes"), the usual public
  summary of the same facts.
- I had no network in this session; the section names above are from memory and
  I could not re-check them. Every number used is also in irmpprotocols.h, which
  agrees with them (9000/4500/2250/560/1690 us); I took nothing else from IRMP
  into TASK.md.

## Protocol and settings
- ir_irmp decodes ~40 IR protocols. I picked **NEC**, the most widespread
  consumer IR protocol, in its **extended** form (16-bit custom code), which covers
  classic NEC (high address byte = inverted low byte) as a subset and so lets the
  test exercise the whole 16-bit address field.
- The line is the **demodulated** envelope, **active low** (idle high, low = burst),
  i.e. what an IR receiver module outputs and what this decoder reads by default
  (`polarity` = active-low, fixed in OPTIONS). The decoder samples at 20 kHz, so a
  38 kHz carrier could not be decoded anyway; a real device that does this is a
  wired-IR / IR-repeater output. Pin 8 = uo_out[0] (only the chip drives it).
- Clock 50 MHz. Shortest frame (repeat code) ~11.8 ms = 0.6 M clocks << 40 M.
  50e6 / 20 kHz (the library's rate) = 2500, an integer, as the decoder requires.

## Messages
- `{"address": 0..0xFFFF, "command": 0..0xFF, "repeats": 0..3}`; 8 messages per seed.
- Every seed has one message at (0x0000 or 0xFFFF, 0x00) and one at
  (0xFFFF or 0x0000, 0xFF): all-zero / all-one fields, shortest and longest frames.
  The rest are half classic NEC, half random extended addresses.
- Repeat counts: the multiset {3, 1, 0 x 6}, shuffled: 12 transmissions. I kept the
  count low on purpose: each transmission costs a 108 ms cycle = 5.4 M clocks, and
  the judge records one Python int per clock (12 cycles ~ 66 M samples).
- Excluded: address 0x87EE (IRMP reports it as Apple's NEC variant, a different
  protocol) and two neighbouring messages with equal (address, command): IRMP sets
  its repeat flag on an identical frame within 150 ms, so such a pair would be
  ambiguous; a real remote would send repeat codes for a held key instead.
- Payload bits 16 + 8 + 2 = 26 -> 8 host words per message.

## Annotation
- Class `packet` (the decoder's only one). Its longest text carries protocol, the
  16-bit address, the command and the repeat flag, e.g.
  `Protocol: NEC (2), Address 0x04fb, Command: 0x0008, Flags: -`; each repeat code
  gives the same text with `Flags: repeat`.

## Limits (limits())
The spec gives nominal times only; the tolerance is set by the resonator, and no
number is printed for the transmitter. **I fixed +-5 % on every duration**: wide
enough to accept the rounded values everyone quotes (560 / 1690 us vs 562.5 /
1687.5) and any resonator, tight enough that a transmitter timed for a wrong clock
(IRMP itself accepts +-30 %) fails. Checked: leader mark 9 ms, leader space 4.5 ms /
2.25 ms, every later mark 562.5 us, bit spaces 562.5 / 1687.5 us, 32 bits + stop
burst, repeat code = one burst after 2.25 ms, repeat start = previous start + 108 ms
+-5 %, new frame start >= previous start + 108 ms - 5 % (no upper bound: a key press
can come any time), transmission kinds/count in message order, line high at the end.
Transmissions are split at idle > 20 ms (longest in-frame space 4.5 ms, shortest
correct gap ~31 ms). A low run from clock 0 is the reset strap (docs/isa.md sec. 1)
and is ignored if 10 ms of idle follow it before the first leader.

## MAX_CLOCKS / TAIL_CLOCKS
- Minimum correct run ~1.3 s (66 M clocks); MAX_CLOCKS 160 M (3.2 s), > 2x, leaving
  room for host latency between messages.
- TAIL_CLOCKS 2.5 M (50 ms): IRMP closes a frame after 15.5 ms of idle.

## Broken waveforms
- `slow_unit`: all times 8 % long (timing for the wrong clock). Decodes; limits fail.
- `msb_first`: bytes sent MSB first. Wrong address/command texts.
- `plain_command`: command byte sent twice, no inverted check byte. IRMP reports a
  different protocol (Onkyo) with a 16-bit command.
- `early_repeat`: repeat codes 40 ms after the end of the previous transmission
  instead of on the 108 ms cycle. Decodes; limits fail.

## Unsure
- Whether the data sheet means the 108 ms cycle also as a minimum between frames of
  *different* keys. I took it as: a new frame never starts inside the 108 ms cycle of
  the previous transmission (the chip finishes its cycle). Only a lower bound.
- The +-5 % tolerance is my decision (see above), not a printed number.
