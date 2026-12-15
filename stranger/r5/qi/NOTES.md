# Examiner notes: qi (Round 5)

## Sources
- WPC "System Description, Wireless Power Transfer, Volume I: Low Power, Part 1: Interface
  Definitions" (Qi v1.1 / v1.2), section 6.3 Communications Interface, Power Receiver to
  Power Transmitter: 6.3.1 bit encoding (differential bi-phase, f_CLK = 2 kHz +- 4 %),
  6.3.2 byte encoding (start 0, 8 data LSB first, odd parity, stop 1), 6.3.3 packet structure
  (preamble 11..25 ONEs, header, message, checksum = XOR of header and message; message size
  from the header). I wrote these from memory, with no network. The section numbers may differ
  slightly between spec versions; the content has stayed the same since v1.0.
- The decoder: decoder/qi/pd.py (pinned commit). I read it to choose the annotation class and
  to predict its texts, and to make sure synth() is read the way the spec intends.

## Settings
- Channel `qi` = trace bit 8 = uo_out[0]. The receiver drives it alone. There are no options.
- Clock 50 MHz. The shortest frame (11 + 3x11 bits = 22 ms = 1.1 M clocks) is far below
  40 M clocks, so I kept 50 MHz. t_CLK = 25,000 clocks.
- Peers: none. Qi v1.x PRx-to-PTx communication is one-way. The PTx FSK channel (v1.2+) is
  not part of this decoder.

## Annotation class
`packet-data`. It is the only class that carries the packet type and its decoded fields.
The bytes class gives raw hex, but one annotation per byte with no packet structure. The
checksum class always uses the name `packet-checksum-ok`, even for its "error" text, so the
judge's warning/error filter would not catch a bad checksum. limits() checks the checksum
for that reason. Parity, start and stop errors use the `byte-error` class, so the
judge's filter does catch those.

expected() reproduces the decoder's texts, including its quirks. Power Class is bit 7
only. "Prop = %d,Count" has no space. Device ID masks bit 7. Control Error is two's
complement. Codes >= 9 show as Reserved.

## Messages (11 per draw, shuffled)
One message = [header, message bytes] with the length the header implies. The checksum is
left out because it is protocol work the firmware must do. Payload bits = 8 x len(msg),
which counts only information and leaves out framing and the derived checksum.

Each draw holds one of each of these:
- Signal Strength (0x01): 0, 255 or random.
- End Power Transfer (0x02): code 0..10.
- Control Error (0x03): 0x80 (-128), 0x7F, 0xFF, 0 or random.
- Received Power (0x04).
- Charge Status (0x05).
- Configuration (0x51, 5 bytes).
- Identification (0x71, 7 bytes).
- A proprietary header from the decoder's list, 1..20 bytes.
- The longest kind: 0xF0..0xFF, 23..27 bytes.
- A reserved 1-byte header.
- A reserved 2..7-byte header.

I left out header 0x06 (Power Control Hold-off) and 0x81 (Extended Identification). The
pinned decoder raises an exception on both: putp() gets a wrong number of arguments for
0x06, and '%' is applied to a list for 0x81. Those are decoder bugs, not protocol limits.
The firmware is not affected, because the task says any header may appear.

The decoder's texts do not show every byte (proprietary and reserved packets, Configuration
byte 2 ...). So limits() reads each packet independently and compares its bytes with the
message. Without this, a firmware could send wrong payload bytes and still pass. This is a
content check and not a timing check, and I added it on purpose so the test has teeth.

## Limits (limits(), own bi-phase reader with numpy)
- Bit duration 24,039..26,041 clocks. This is 1/(2 kHz x 1.04) .. 1/(2 kHz x 0.96)
  (6.3.1), checked per bit.
- Each half of a ONE: half of those bounds. 6.3.1 puts the second transition on the clock's
  falling edge. **Unsure:** I do not remember the spec stating a duty cycle, so I assume a
  50 % clock with the same +-4 % tolerance. The decoder only checks +-25 %.
- Preamble 11..25 ONEs (6.3.3). The decoder only needs 4.
- Framing, odd parity, length from header, checksum (6.3.2, 6.3.3), and bytes == message.
- At least 1 ms (2 t_CLK) of quiet before every packet. **Test framing, not a spec number.**
  The spec does not separate packets with a fixed gap that I can cite. The decoder needs
  more than 1.25 t_CLK with no edge, or it stays inside the previous packet. I chose 2 t_CLK.
- **Closing transition:** a decision of this test. With differential bi-phase, the length of the
  last bit is only defined by a transition at its end, and the decoder needs that edge to
  count the checksum's stop bit. The TASK states this explicitly.
- Not checked: the upper bounds between packets (t_next = 21 ms in the identification and
  configuration phase, and the control error interval in power transfer). They depend on the
  system phase, and random packets do not form a valid phase sequence. Checking them
  would be stricter than the spec. Analog modulation depth and transition times do not
  apply to a logic line.

## Clocks
MAX_CLOCKS = 94,000,000. The worst draw has 94 wire bytes in 11 packets. With a 25-bit
preamble each, at the slowest legal f_CLK, that is 34.1 M clocks. Add 11 x 21 ms gaps
(11.6 M) and 20 ms of setup (1 M), then double it: 93.3 M. An assert in hidden.py keeps
this true. synth() traces are 27..31 M clocks. TAIL_CLOCKS = 100,000 (2 ms), because the
decoder emits a packet at its closing edge.

## synth()
Idle high, then 2 ms of quiet. Preambles are 25, 18 and 11 in rotation, so both
extremes pass. Exact 25,000-clock bits and 12,500-clock halves, then a closing edge and
2 ms of quiet.

## Broken waveforms (all fail in the selftest, for 3 seeds)
- slow_clock_6pct: bit 26,600 clocks (1.88 kHz). The decoder accepts it; limits() rejects it.
- msb_first: data bits MSB first. The texts differ.
- short_preamble_8: 8 preamble ONEs. The decoder accepts it; limits() rejects it.
- even_parity: the decoder shows byte errors.
- no_checksum: the checksum byte is left out, so packets never complete.
- checksum_without_header: the XOR leaves out the header. The decoder's texts still match;
  limits() rejects it.
- no_gap_between_packets: packets back to back. The decoder misreads them.
