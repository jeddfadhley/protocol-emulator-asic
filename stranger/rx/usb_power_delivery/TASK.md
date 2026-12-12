# Task: USB Power Delivery receiver on Chronium (receive round)

**Protocol.** USB Power Delivery (USB PD), BMC physical layer. Public spec: https://www.usb.org/document-library/usb-power-delivery
(USB PD Rev 3.0: 5.4 4b5b, 5.5 ordered sets, 5.6 packet and CRC, 5.8.1 BMC, 5.8.5 BMC timing; 6.2.1.1 header). The judge relies on these facts.

**Your role.** A monitor on one CC wire: report every packet on it. Listen only: never drive a signal pin; nobody waits for you.
The signal is two ports and a cable plug talking normally: each packet is followed by the GoodCRC reply its receiver sends
(a separate packet, also a message), except GoodCRC itself, resets and Debug packets (no reply).

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** CC on ui_in[0]; low when idle (before, between and after packets).

**Settings fixed for this test.** BMC at nominal 300 kbit/s (polarity does not matter in BMC).

**One message.** A dict `{"sop": str, "header": int or None, "data": [int]}`. `sop` names the ordered set that starts it:
`"SOP"`, `"SOP'"`, `"SOP''"`, `"SOP'_Debug"`, `"SOP''_Debug"`, `"Hard_Reset"` or `"Cable_Reset"`. `header`: the 16-bit
message header as sent (0..65535), None for a reset. `data`: the 32-bit data objects in order (their count is header
bits 14..12, 0 to 7; [] for a reset). Header fields may hold any value, reserved ones too (Debug packets). The CRC is
not part of the message. Example: `{"sop": "SOP", "header": 0x1082, "data": [0x608148B5]}`.
**Payload bits of one message:** 3 (which ordered set) + 16 (header) + 32 per data object; a reset counts 3.

**What the sender puts on the wire (one packet).** (5.6, 5.8.1)
1. Preamble: 64 bits alternating, starting with 0, ending with 1.
2. Ordered set, 4 K-codes: SOP = S1 S1 S1 S2; SOP' = S1 S1 S3 S3; SOP'' = S1 S3 S1 S3; SOP'_Debug = S1 R2 R2 S3;
   SOP''_Debug = S1 R2 S3 S2; Hard Reset = R1 R1 R1 R2; Cable Reset = R1 S1 R1 S3. A reset ends here.
3. Header (16 bits), each data object (32 bits), CRC-32 (32 bits); each least significant nibble first, a nibble as a 5-bit code.
4. EOP K-code, then the trailing edge (below), then idle.

4b5b codes (5.4, Table 5-1), written bit4..bit0, **bit 0 sent first**: 0=11110 1=01001 2=10100 3=10101 4=01010 5=01011
6=01110 7=01111 8=10010 9=10011 A=10110 B=10111 C=11010 D=11011 E=11100 F=11101; S1=11000 S2=10001 S3=00110 R1=00111
R2=11001 EOP=01101. CRC-32 (5.6.2) over the header and data bytes in sent order (little endian): polynomial 0x04C11DB7,
reflected, init and final XOR 0xFFFFFFFF (the IEEE 802.3 CRC). It is always right in this test.

BMC (5.8.1): every bit starts with a transition; a 1 has another one mid-bit, a 0 has none. After the last EOP bit there is
one more transition at its end; if that leaves the line high, it returns low half a bit later. Then low until the next preamble.

**Timing the sender may use.** Each packet independently:
- Bit rate 270 to 330 kbit/s (fBitRate; unit interval UI 3.03 to 3.70 us).
- After the preamble the rate may differ from the preamble's by up to 0.25 % (pBitRate), still within 270 to 330 kbit/s.
- Every transition (bit edge or mid-bit) may sit up to +-0.015 UI off its ideal time (Tx eye mask, 5.8.5), independently
  per edge, then rounded to the 20 ns clock.
- Idle between packets (last transition to next first one): 25 us (tInterFrameGap min) to 195 us (tTransmit, GoodCRC
  reply limit). The signal starts with at least 1,000 clocks + 25 us of idle.
- 12 to 15 messages per test; up to 7 data objects each.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal is idle until it
returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal starts 2,000 clocks after setup()
returns and plays while receive() runs; `info["clocks"]` is its length and `info["messages"]` how many messages it
carries. receive() returns the list of messages, in order, each exactly as "One message" defines, at most 2,000,000
clocks after the signal ends. While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4):
the host may read at most 4 W + 64 words from the chip (every read counts, status polls too) and write at most W + 16;
it may not read PIN_IN, and may not write pin registers or pin configuration. The firmware does the receiving: finding
edges, recovering bits and timing, and assembling fields happen on the chip. The host only collects words and splits or
joins them into the message's fields (shifts, masks, byte order); it may drop check fields. Decoding samples, durations
or line codes on the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the limits above, plays
it into the pins on the reference model at this clock and compares your returned list with the messages sent: all
right, in order, none missing, none extra. It then reruns the same hand-in on the chip's RTL, where every host access
goes over SPI and takes about 220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO quickly
can pass on the model and lose data on the chip. You get one hand-in; there is no second.
