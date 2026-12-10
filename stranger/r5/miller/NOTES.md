# Examiner notes: miller (round 5)

## Protocol and sources
The sigrok "miller" decoder says it is for (modified) Miller as used by NFC
at 106 kbaud, with falling edges for modified Miller (its defaults:
106000 Bd, falling edge). The real-world use of that is ISO/IEC 14443 Type A,
reader (PCD) to card (PICC). Sources (from memory, no network):
- ISO/IEC 14443-2: 6.1 (fc = 13.56 MHz +/- 7 kHz), 8.1.1 (bit rate fc/128),
  8.1.2 (100 % ASK pause, t1 = 28/fc .. 40.5/fc for fc/128), 8.1.3 (sequences
  X/Y/Z; logic 1 = X; logic 0 = Y, but Z after a 0 or right after S;
  S = Z; E = logic 0 + Y; no information = at least two Y).
- ISO/IEC 14443-3: 6.2.3.1 short frame (S, 7 bits LSB first, E),
  6.2.3.2 standard frame (S, bytes LSB first each followed by odd parity, E).
Unsure: the clause numbers are as I remember the 2010-2020 editions and may
be off by one level between editions; the iso.org links (73597 = 14443-2,
73598 = 14443-3) are from memory too. The t1 numbers 28/fc and 40.5/fc are
the fc-based values of the newer editions (the 2001 edition gave 2..3 us,
nearly the same window).

## Settings
- Decoder options: baudrate 106000 (the spec's nominal "106 kbit/s"; the
  decoder only uses it to classify edge spacings to 0.5 bit, so the
  0.06 % difference to fc/128 does not matter), edge "falling" (pauses).
- Channel data = pin 8 (uo_out[0]); only the chip drives it. High = carrier
  on, low = pause. 50 MHz clock: the longest frame (256 bytes, ~2306 bits)
  is ~1.1 M clocks, far below 40 M, so no lower clock.
- Annotation "bitstring": one text per frame with every bit (S, data,
  parity, E), so it carries the whole message; "bit" carries one bit each.
  The decoder reports S as a leading 0 and E's logic 0 as a trailing 0,
  in wire order, grouped by 4 with a space after every 4th bit.

## Messages
A message is one 14443-3 frame: `{"short": 0..127}` or `{"data": [1..256
bytes]}`. CRC_A is not added by the transmitter (it is data at this layer;
REQA/anticollision frames have none), but the odd parity per byte is a check
field the firmware must compute. Bit-oriented anticollision frames (split
bytes) are left out: they need a bit count field and are rare.
Each draw: REQA 0x26 first, WUPA 0x52, short 0x00 or 0x7F, a random short,
all-0x00 frames (long Z runs), all-0xFF frames (long X runs), 0x55/0xAA
alternation, a one-byte frame with an extreme value, one 256-byte frame
(FSD maximum of 14443-4, tests streaming and drift), and random frames of
1..64 bytes; order shuffled after REQA. Payload bits: 7 per short frame,
8 per byte.

## Limits (limits())
1. Grid / bit time (14443-2 6.1 + 8.1.1 + 8.1.3): every pause start lies at
   n x 64/fc from the frame's S pause start, one fc in 13.56 MHz +/- 7 kHz
   for the whole frame, +/- 1 clock for sampling. A PCD derives its timing
   from its carrier, so the carrier tolerance is the spec's own bit-time
   tolerance. At 50 MHz this effectively requires 236 clocks per half bit
   (fc_eff 13.5593 MHz); 235 or 237 fail. Strict, but that is the spec.
2. Pause length t1 (14443-2 8.1.2): 28/fc .. 40.5/fc (with fc tolerance,
   +/- 1 clock): 103..150 clocks. t2..t4 (edge shapes) are meaningless for
   a two-level digital envelope and are not checked. A pause that never
   ends is a failure. A low level at the very start of the trace (before
   setup turns the "carrier" on) is not a pause and is allowed.
3. Gaps (14443-2 8.1.3): >= 2 bit durations of carrier before the first S;
   between frames, E (0 + Y) then >= two Y before the next S, i.e. the next
   S starts >= 4 bits after a last Z pause, >= 4.5 after a last X pause.
   Unsure: whether E's own Y counts toward "no information". I read them as
   separate (E, then idle). A gap of 3 bits decodes fine but fails here.
   (14443-3 timings such as FDT and the request guard time involve a card
   reply, and there is no card here, so they are not checked.)
4. After the last frame the line must stay high long enough for E + idle.

## Clocks
MAX_CLOCKS 12 M: worst draw is about 463 data bytes + 4 short frames, about
4300 bits = 2.0 M clocks; 6x margin covers host pacing between frames.
TAIL_CLOCKS 10 000: the decoder closes a frame 3 bit times (~1416 clocks)
after the last pause.

## Broken waveforms
- msb_first: bytes / short frame sent MSB first.
- even_parity: even instead of odd parity.
- no_parity: standard frames without parity bits.
- bit_time_235: half bit 235 clocks (from 50e6/106000 rounded down),
  fc_eff 13.617 MHz, outside +/- 7 kHz.
- pause_4us / pause_1us5: pause 200 / 75 clocks, outside t1.
- no_idle_gap: frames back to back after E (no "no information" Y).
