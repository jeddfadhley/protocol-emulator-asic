# Task: PJDL receiver on Chronium (receive round)

**Protocol.** PJDL, Padded Jittering Data Link (the single-wire link of PJON, "SoftwareBitBang").
Public spec: https://www.pjon.org/PJDL-specification-v4.1.php (PJDL v4.1: Communication modes,
Byte transmission, Frame transmission, Medium access control, Synchronous response).
You have no network; the facts below are the ones the judge relies on.

**Your role.** Receiver (bus monitor). Listen only: the chip must never drive a signal pin, and
the sender does not wait for any reply. The sender never requests a synchronous response
(optional in v4.1, Synchronous response), so no ACK appears on the wire.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** The PJDL bus wire on ui_in[0]. Idle level: low (high = 1).

**Settings fixed for this test.** Mode 1, the default (Communication modes): data bit 44 us,
padding bit 116 us; one byte (sync pad + 8 bits) is 512 us nominal. One frame per message.

**One message.** One frame: a Python `list` of its data bytes in wire order, each an `int`
0..255; 1 to 50 bytes (50 = PJON's default maximum packet length). The frame initializer and
sync pads are not part of it. Example: `[1, 255, 0, 170]`. Any byte values occur; the bytes
are not interpreted (no header, length or CRC checking is needed or wanted).
**Payload bits of one message:** 8 x number of bytes.

**What the sender puts on the wire for one message.**
- Sync pad (Byte transmission): line high for one padding bit (116 us), then low for one data bit (44 us).
- Byte (Byte transmission): a sync pad, then 8 data bits, LSB first, 44 us each, high = 1, low = 0.
  Equal neighbouring bits show no edge between them; a 1 in bit 7 runs straight into the next
  sync pad's high with no edge.
- Frame (Frame transmission): the frame initializer, 3 sync pads back to back, then each byte
  (its own sync pad + 8 bits), back to back, no gaps.
- After the last byte the sender releases the line: it stays low (falling at the end of the
  last bit if that bit is 1). Nothing marks the end of a frame except that no further sync pad
  follows its last byte.
- Between frames (Medium access control): the line is low for at least one byte time plus a
  random delay before the next frame's first sync pad. The signal starts and ends idle low.

**Timing the sender may use.** The spec states no tolerances; these are those of real PJDL
senders (crystal/resonator MCUs, software-timed bits), and the signal varies over all of them:
- Bit rate: every duration of a frame scaled by one factor in 1 +- 1.5 %, drawn per frame
  (data bit 43.3..44.7 us, padding bit 114.3..117.7 us). Bit k of a byte starts k + 1 data
  bits after its sync pad's falling edge (+- jitter); no drift beyond the factor.
- Edge jitter: each edge independently up to +- 1 us from its ideal place, so a single high or
  low pulse can be up to 2 us shorter or longer.
- Idle before each frame (from the end of the previous frame's last bit, or from the start of
  the signal): 512 us x the rate factor plus 0 to 500 us, i.e. about 504 us to 1020 us.
  Inside a frame the line is never low longer than 9 data bits (about 400 us), nor high longer
  than 8 data bits + one padding bit (about 470 us).

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the
signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`.
The signal starts 2,000 clocks after setup() returns and plays while receive() runs;
`info["clocks"]` is its length and `info["messages"]` how many messages it carries. receive()
returns the list of messages, in order, each exactly as "One message" defines, at most
2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the
messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the
chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN,
and may not write pin registers or pin configuration. The firmware does the receiving:
finding edges, recovering bits and timing, and assembling fields happen on the chip. The host
only collects words and splits or joins them into the message's fields (shifts, masks, byte
order); it may drop check fields. Decoding samples, durations or line codes on the host is
"pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside
the limits above, plays it into the pins on the reference model at this clock and compares
your returned list with the messages sent: all right, in order, none missing, none extra. It
then reruns the same hand-in on the chip's RTL, where every host access goes over SPI and
takes about 220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO
quickly can pass on the model and lose data on the chip. You get one hand-in; there is no second.
