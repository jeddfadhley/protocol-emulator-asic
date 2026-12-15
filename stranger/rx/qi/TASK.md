# Task: Qi packet receiver on Chronium (receive round)

**Protocol.** Qi wireless power, Power Receiver to Power Transmitter packets (load modulation,
after demodulation). Public spec: https://www.wirelesspowerconsortium.com/ - WPC "System
Description Wireless Power Transfer, Vol. I: Low Power, Part 1: Interface Definition" v1.1/v1.2,
chapter "Communications Interface": receiver-to-transmitter bit encoding, byte encoding, packet
structure (v1.1 sections 6.2-6.3, v1.2 sections 5.2.x). No network; these facts are what the judge uses.

**Your role.** The Power Transmitter's listener. Listen only: the chip must never drive a signal
pin. Qi has no reply on this path; the signal is the receiver's packets alone.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** Demodulated data line on ui_in[0]. Idle (unmodulated) = low.

**Settings fixed for this test.** f_CLK = 2 kHz nominal (t_CLK = 500 us), differential bi-phase,
LSB first, odd parity (all fixed by the spec).

**One message.** A Python list of ints 0..255: the header byte, then its message bytes; no
checksum. The header h sets the message size (spec, packet structure): 0x00-0x1F: 1;
0x20-0x7F: 2 + (h-32)//16; 0x80-0xDF: 8 + (h-128)//8; 0xE0-0xFF: 20 + (h-224)//4 (1 to 27
bytes). Any header value may occur, reserved ones too. Example: `[81, 5, 0, 128, 255, 7]`.
**Payload bits of one message:** 8 x len(message) (header + message bytes).

**What the sender puts on the wire for one message.**
- Bits (differential bi-phase): every bit cell of t_CLK begins with a transition; a ONE has a
  second transition mid-cell, a ZERO none. Only transitions carry meaning, not the level.
- Packet: preamble of 11 to 25 ONE bits, header byte, message bytes, checksum byte (XOR of the
  header and all message bytes).
- Each byte: start bit ZERO, 8 data bits LSB first, parity bit (odd: data + parity hold an odd
  number of ONEs), stop bit ONE. No gap between bytes. Parity and checksum are always correct.
- The checksum's stop-bit cell is closed by a transition at its end. If the line is then high,
  the sender releases it to low t_CLK/2 later (one lone transition, not a bit). Then quiet, low.
- Between packets the line stays low with no transitions.

**Timing the sender may use** (all varied by the judge; work over all of it).
- f_CLK = 2 kHz +/- 4 % (spec, bit encoding): t_CLK 480.8 to 520.8 us, drawn per packet,
  constant within a packet.
- Each transition may sit up to +/- 5 us from its ideal place (not in the spec; typical of
  timer-driven senders): half-cells from 230 us, full cells up to 531 us.
- Preamble: 11 to 25 ONE bits (spec, packet structure).
- Silence before the first packet and between packets (last transition to first preamble
  transition): 2 ms to 8 ms. The signal ends after at least 2 ms of silence.
- 10 packets per test, 1 to 27 message bytes each.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the
signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`.
The signal starts 2,000 clocks after setup() returns and plays while receive() runs;
`info["clocks"]` is its length and `info["messages"]` how many messages it carries. receive()
returns the list of messages, in order, each exactly as "One message" defines, at most
2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the
messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the
chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN,
and may not write pin registers or pin configuration. The firmware does the receiving: finding
edges, recovering bits and timing, and assembling fields happen on the chip. The host only
collects words and splits or joins them into the message's fields (shifts, masks, byte order);
it may drop check fields. Decoding samples, durations or line codes on the host is "pass with
host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside
the limits above, plays it into the pins on the reference model at this clock and compares your
returned list with the messages sent: all right, in order, none missing, none extra. It then
reruns the same hand-in on the chip's RTL, where every host access goes over SPI and takes about
220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO quickly can pass
on the model and lose data on the chip. You get one hand-in; there is no second.
