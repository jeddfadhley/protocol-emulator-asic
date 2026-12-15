# Task: FlexRay receiver on Chronium (receive round)

**Protocol.** FlexRay automotive bus, channel A. Spec: FlexRay Communications System Protocol
Specification v3.0.1 (FlexRay Consortium 2010; now ISO 17458-2, https://www.iso.org/standard/59806.html):
ch. 3 (coding), ch. 4 (frame format), App. A/B (constants, parameters); Electrical Physical Layer
Spec v3.0.1 (ISO 17458-4) for edge asymmetry. No network: the judge relies on the facts below.

**Your role.** Bus monitor. Listen only: never drive a signal pin; no sender waits for a reply
(FlexRay has no acknowledge). **Chip clock.** 50 MHz (20 ns); one FlexRay bit is nominally 5 clocks.

**Pins.** RxD (bus driver's receive output, channel A) on ui_in[0]; bus idle and logical 1 = high,
logical 0 = low. No other line.

**Settings fixed for this test.** 10 Mbit/s (gdBit = 100 ns), NRZ, channel A (frame CRC init
0xFEDCBA). Cluster has 100 static slots: frame IDs 1..100 are static-segment frames, IDs
101..2047 dynamic-segment frames.

**One message** = one frame, a dict: `{"ppi": 0|1, "nfi": 0|1, "sync": 0|1, "startup": 0|1, "id": 1..2047, "cycle": 0..63, "data": [bytes]}`
`nfi` is the null frame indicator bit as on the wire (0 = null frame); `data` is the payload in
wire order, ints 0..255, even length 0..254 (= 2 x payload length field). Reserved bit and CRCs are
not in the message. Example: `{"ppi": 0, "nfi": 1, "sync": 1, "startup": 0, "id": 7, "cycle": 63, "data": [0, 255]}`.
Expect every field at its extremes (empty and 254-byte payloads, ID 1 and 2047, null frames).
**Payload bits of one message:** 4 (ppi, nfi, sync, startup) + 11 (id) + 6 (cycle) + 7 (payload
length) + 8 x len(data).

**What the sender puts on the wire for one frame** (ch. 3 frame coding; ch. 4 format):
1. TSS: low (transmission start sequence).
2. FSS: one high bit.
3. Every byte of the frame as BSS (one high bit, one low bit) + 8 data bits, MSB first.
   Bytes: 5 header bytes, the payload bytes, 3 frame-CRC bytes.
4. FES: one low bit, one high bit.
5. Dynamic-segment frames only (ID > 100): DTS, low for 1..20 bits, then high.
6. Idle (high): at least the channel idle delimiter (11 bits), then until the next TSS.
Header, 40 bits in order (ch. 4.2): reserved (0), payload preamble indicator, null frame indicator,
sync, startup, frame ID (11 bits), payload length (7 bits, 2-byte words), header CRC (11 bits over
sync..length, poly 0x385, init 0x01A), cycle count (6 bits). Frame CRC (ch. 4.5): 24 bits over header
+ payload, poly 0x5D6DCB, init 0xFEDCBA. Sender rules (ch. 4.2): startup = 1 only with sync = 1;
sync/startup and null frames only in the static segment; null frames: all-zero payload, PPI 0.

**Timing the sender may use** (drawn per frame; frames come from different nodes):
- Bit time 100 ns +-0.15 % (cClockDeviationMax, App. A), constant within a frame.
- Edge asymmetry (EPL spec, asymmetric delay): every low-to-high edge of a frame is shifted by
  one fixed amount in -20..+20 ns against the high-to-low edges; on top, each edge has its own
  jitter of +-5 ns. A run of n equal bits thus lasts n x 100 ns +-30 ns, before 20 ns sampling.
- TSS low lasts 2..15 bit times: gdTSSTransmitter 3..15 bits (App. B; one value for the whole
  signal), minus 0..1 bit of truncation on the bus path (ch. 3 TSS).
- DTS low part: 1..20 bits (ends at the next minislot action point; ch. 3, ch. 5).
- Idle between frames: 11 bits + 1 us to 11 bits + 10 us of high after FES (or DTS). Before the
  first frame: 1,000-2,000 clocks idle; the signal ends idle.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal
is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal
starts 2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its
length and `info["messages"]` how many messages it carries. receive() returns the list of messages,
in order, each exactly as "One message" defines, at most 2,000,000 clocks after the signal ends.
While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host
may read at most 4 W + 64 words from the chip (every read counts, status polls too) and write at
most W + 16; it may not read PIN_IN, and may not write pin registers or pin configuration. The
firmware does the receiving: finding edges, recovering bits and timing, and assembling fields happen
on the chip. The host only collects words and splits or joins them into the message's fields
(shifts, masks, byte order); it may drop check fields. Decoding samples, durations or line codes on
the host is "pass with host help", not a pass.

**Judging.** The hidden test draws 10-14 frames, builds the sender's signal with timing inside the
limits above, plays it into the pins on the reference model at this clock and compares your list
with the frames sent: all right, in order, none missing, none extra. It then reruns the same hand-in
on the chip's RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3 on the
model): firmware that needs the host to empty a FIFO quickly can pass on the model and lose data on
the chip. You get one hand-in; there is no second.