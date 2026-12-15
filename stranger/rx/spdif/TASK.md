# Task: S/PDIF receiver on Chronium (receive round)

**Protocol.** S/PDIF, consumer digital audio interface. Public spec: IEC 60958-1 (interface format: subframe, frame, block, channel coding, preambles) and IEC 60958-3 (consumer: channel status, sampling-frequency accuracy, jitter), https://webstore.iec.ch (search "IEC 60958"). You have no network; the facts below are the ones the judge relies on.

**Your role.** Receiver. Listen only: the chip must never drive a signal pin. S/PDIF is one-way; there is no reply of any kind.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** The S/PDIF data line (logic level) on ui_in[0]. Idle (sender off) is low.

**Settings fixed for this test.** Frame rate (sampling frequency) 48 kHz; 64 time slots = 128 unit intervals (UI) per frame: 6.144 MUI/s, nominal UI = 162.76 ns = 8.14 clocks. Linear PCM, 2 channels, 24-bit audio words (aux slots 4-7 are the 4 LSBs).

**One message.** One frame, as a dict
`{"ch1": {"audio": A, "v": V, "u": U, "c": C}, "ch2": {same keys}}`;
ch1 = subframe 1 (preamble Z or X), ch2 = subframe 2 (preamble Y). `audio` = time slots 4-27 as an unsigned int 0..0xFFFFFF (slot 4 = bit 0, slot 27 = bit 23; not sign-extended); `v`, `u`, `c` = the bits of slots 28, 29, 30 (0 or 1). Example:
`{"ch1": {"audio": 8388608, "v": 0, "u": 1, "c": 0}, "ch2": {"audio": 16777215, "v": 1, "u": 0, "c": 0}}`.
Return every frame the sender sends, in order (10 to 16 of them).
**Payload bits of one message:** 54 = 2 x (24 audio + V + U + C).

**What the sender puts on the wire** (IEC 60958-1, interface format). Subframe = 32 time slots: 0-3 preamble, 4-27 audio LSB first, 28 V, 29 U, 30 C, 31 P (even parity over slots 4-31). Frame = subframe 1, subframe 2. Channel coding is biphase-mark: every slot (2 UI) begins with a transition; a 1 has a second one after 1 UI, a 0 none. Preambles (8 UI) break that code; as line levels per UI after a low line: Z = 11101000 (subframe 1 of a block's first frame; a block is 192 frames), X = 11100010 (other subframes 1), Y = 11100100 (subframe 2); inverted after a high line. Even parity makes every preamble follow the same level, so here each starts with a rising edge.
The sender starts from idle low with the first frame of a block (Z), sends the messages back to back (the format has no gaps), then stops: after the last parity slot it makes the 3-UI high pulse that begins the next preamble, then the line goes low and stays low. That partial preamble is not a message. The C bits are channel-status bits 0..n-1 of the block (IEC 60958-3 consumer: bit 0 = 0), the same in both subframes. V = 1 flags an unreliable sample; it is still just a field.

**Timing the sender may use.** One fixed rate for the whole signal, within:
- frame rate 48 kHz +-1000 ppm (IEC 60958-3, sampling-frequency accuracy Level II, the normal consumer level): UI = 8.13 to 8.15 clocks;
- each edge displaced from its ideal place by up to +-0.025 UI (0.05 UI peak-to-peak), independently per edge (IEC 60958-3 transmitter jitter); with edges landing on whole clocks, a 1-, 2- or 3-UI pulse lasts 7-9, 15-17 or 24-25 clocks;
- idle low for 1,000 to 1,500 clocks (after the 2,000 lead clocks) before the first edge.

**Host.** Your handin.py defines `async def setup(bench)` (load and start
the firmware; the signal is idle until it returns; at most 2,000,000 clocks)
and `async def receive(bench, info)`. The signal starts 2,000 clocks after
setup() returns and plays while receive() runs; `info["clocks"]` is its
length and `info["messages"]` how many messages it carries. receive()
returns the list of messages, in order, each exactly as "One message"
defines, at most 2,000,000 clocks after the signal ends. While receive()
runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4):
the host may read at most 4 W + 64 words from the chip (every read counts,
status polls too) and write at most W + 16; it may not read PIN_IN, and
may not write pin registers or pin configuration. The firmware does the
receiving: finding edges, recovering bits and timing, and assembling
fields happen on the chip. The host only collects words and splits or
joins them into the message's fields (shifts, masks, byte order); it may
drop check fields. Decoding samples, durations or line codes on the host
is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's
signal with timing inside the limits above, plays it into the pins on the
reference model at this clock and compares your returned list with the
messages sent: all right, in order, none missing, none extra. It then
reruns the same hand-in on the chip's RTL, where every host access goes
over SPI and takes about 220 clocks (1 to 3 on the model): firmware that
needs the host to empty a FIFO quickly can pass on the model and lose data
on the chip. You get one hand-in; there is no second.
