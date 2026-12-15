# Examiner notes: usb_signalling (Round 5)

Spec relied on: Universal Serial Bus Specification Revision 2.0 (USB-IF, 2000),
https://www.usb.org/document-library/usb-20-specification. Sections: 5.5.3/5.7.3/5.8.3
(low-speed max packet size 8), 7.1.5.1 (low-speed pull-up on D-), 7.1.7.1 + Table 7-2
(J/K/SE0 levels for low speed), 7.1.7.4.1/7.1.7.4.2 (SOP, EOP), 7.1.8 (NRZI), 7.1.9 and
7.1.9.1 (bit stuffing, incl. before EOP), 7.1.11 (data rate), 7.1.13.1/7.1.13.2 +
Table 7-10 (low-speed source jitter, EOP width, EOP skew), 7.1.18.1 (inter-packet
delay), 8.1 (LSB first), 8.2 (SYNC), 8.3.1 + Table 8-1 (PIDs and check nibble),
8.3.5.2 (CRC16), 8.4.4 (handshakes). No network: all from memory, values below.

## Settings
- **Low-speed, decoder option `signalling = low-speed`.** Full speed (12 Mb/s) would be
  the other standard rate, but its source jitter limits (TDJ1 +-3.5 ns, TDJ2 +-4 ns,
  Table 7-9) cannot be met by any transmitter with 20 ns (or 10 ns "late") edge
  placement: 12 Mb/s is 4.167 clocks per bit, so edges land up to 10 ns off. Checking
  full speed honestly would make the task impossible; not checking jitter would be
  looser than the spec. Low speed is what real low-speed devices (keyboards, mice,
  bit-banged MCU USB) use, and its limits are meetable. 1.5 Mb/s = 33.333 clocks/bit.
- **Role: low-speed function sending upstream.** That fixes the tolerances
  unambiguously (+-1.5% rate, TUDJ1/TUDJ2 upstream jitter). A host/hub transmitting
  low-speed has a tighter rate tolerance that I do not remember with certainty, so I
  avoided that role. Consequence: tokens (and CRC5) are not exercised, because a
  function never sends them.
- Clock 50 MHz: the longest packet is ~112 bit times (~3.8k clocks), far below 40M.
- Pins 8 (D+) and 9 (D-), uo outputs: no peer drives the lines in this test. The
  chip drives idle J itself (no pull-up model); real devices let the pull-up hold J
  after the J bit of the EOP. Noted in TASK.md.

## Messages
`{"pid": 4-bit code, "data": [0..8 bytes]}`, 13 per run: ACK, NAK, STALL, a
zero-length DATAx, 8 x 0xFF (max stuffing), 8 x 0x00 (an edge every bit), 8 bytes of
0x7E/0xFE/0x7F/0xFC/0x3F (stuffing across byte borders), one random 8-byte, one 1-byte
and two random-length packets, one packet searched so that its CRC ends in six 1s
(stuff bit right before the EOP), one more random handshake; both DATA0 and DATA1
forced to appear; order shuffled. Payload bits = 4 (PID code) + 8 per data byte; the
PID check nibble and CRC are redundancy, not payload. The host sends the PID code;
the check nibble is firmware's (it is a check field).

## Annotation class
`bit`: one text per decoded bit (SYNC, PID, data, CRC16; stuff bits are a separate
class). It is the only class that carries the message content; the symbol classes
carry the NRZI line states, SOP/EOP carry nothing. Expected = the unstuffed packet bits.

## Limits (hidden.py `limits`) and why
Each per packet, measured against the packet's own least-squares bit period:
- Rate 1.4775..1.5225 Mb/s (7.1.11, TLDRATE). The decoder has no rate
  limit of its own (it adapts its bit width); I checked that it decodes the whole
  legal range (32.84..33.84 clocks/bit) correctly, so legal transmitters are not
  failed by the decoder. 34 clocks happens to break it too, but the limit is what
  defines the boundary.
- TUDJ1 +-95 ns consecutive, TUDJ2 +-150 ns paired transitions (7.1.13.1, Table 7-10,
  upstream). I recall these as the low-speed *upstream* values (downstream is
  +-25/+-14 ns). Unsure whether "paired" means next-but-one transition; I used that.
- TLEOPT 1.25..1.50 us SE0 (7.1.13.2). The decoder accepts any SE0 >= ~1 bit.
- TLDEOP -40..+100 ns, SE0 start vs end of last bit cell (7.1.13.2).
- Exact bit-cell count = the stuffed encoding (7.1.9, 7.1.9.1). The decoder never
  checks the stuff bit before the EOP; this catches its omission.
- Inter-packet delay >= 2 bit times of J (7.1.18.1), with one clock of slack for the
  one-clock trace resolution (a firmware timing 2 x 33 clocks at a fitted 33.33
  clocks/bit must not fail on rounding). Also applied before the first packet.
- No SE1 anywhere, no SE0 outside an EOP, SE0 of EOP followed by J (7.1.7). Before
  the first J the pins may be at their reset strap level (isa.md section 1: pins 8-14
  reset to ui_in[7]'s level), so leading SE0 or SE1 is tolerated.
- At least one bit time of J after the last EOP (the decoder needs it to close EOP).
The decoder's own keep-alive/reset annotations after EOPs are not errors and are ignored.

## Broken waveforms
- `bit_time_34_clocks`: whole-clock bit time rounded up (1.4706 Mb/s, -2%).
- `crc16_not_inverted`: CRC remainder sent without ones' complement.
- `data_msb_first`: data bytes MSB first.
- `eop_one_bit`: SE0 of one bit time (660 ns).
- `no_stuff_before_eop`: no stuff bit when six 1s end the packet.
- `stuff_bit_120ns_late`: every stuff bit 6 clocks long (slow stuffing branch).
- `one_bit_gap`: only one bit time of J between packets.
All fail in the selftest (by texts or limits) for all three seeds.

## Budget
MAX_CLOCKS 2,000,000: wire time for 13 packets is ~31k clocks; each host word over SPI
costs a few hundred clocks (<= 13 words/message), setup loads the program: well under
1M, so >2x margin. TAIL_CLOCKS 10,000 (200 us of J).

## Unsure
- Exact Table 7-10 values (TUDJ1/TUDJ2, TLDEOP) are from memory of USB 2.0.
- CRC16 check: my implementation gives 0xB4C8 for "123456789" (CRC-16/USB catalogue).
