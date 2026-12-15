# Task: HDMI-CEC receiver on Chronium (receive round)

**Protocol.** HDMI Consumer Electronics Control (CEC). Public spec: HDMI 1.4b, Supplement 1
"Consumer Electronics Control (CEC)", https://www.hdmi.org/spec/index (CEC 5.2 bit timing, CEC 6
frame description, CEC 9 signal free time). You have no network; the facts below are the ones the
judge relies on.

**Your role.** Bus monitor: you receive every frame on the CEC line, whoever sends it. Listen only:
the chip must never drive the line, and the sender does not wait for any reply.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** CEC line on ui_in[0]. Open-drain bus with pull-up: idles high.

**Settings fixed for this test.** Standard CEC bit timing (data bit period 2.4 ms nominal), MSB
first, single line. Nothing else to configure.

**One message.** One CEC frame, as a dict `{"initiator": I, "destination": D, "opcode": OP,
"operands": [b, ...]}`: I and D are the header's logical addresses (0-15; 15 is "unregistered" as
initiator, "broadcast" as destination); OP is the first data block (0-255), or `None` for a
header-only (polling) frame; operands are the remaining data blocks in order (ints 0-255, 0 to 14 of
them). Example: `{"initiator": 4, "destination": 0, "opcode": 0x82, "operands": [0x10, 0x00]}`. The
test sends 5 frames: one header-only, one of the maximum 16 blocks, and others of 2-3 blocks; any
address, opcode and operand value may occur. **Payload bits of one message:** 8 per block (header
4+4, opcode 8, 8 per operand).

**What the sender puts on the wire for one message.** (CEC 5.2, 6.) A start bit, then each block: 8
data bits MSB first (header block: initiator in the high 4 bits, destination in the low 4), then the
EOM bit (1 on the last block of the frame, else 0), then the ACK bit. Every bit begins with a
falling edge; the bit value is set by when the line rises again: logical 1 = short low, logical 0 =
long low (sample ~1.05 ms after the falling edge). The initiator sends ACK as a 1; on a frame to one
device (header-only pings included) the follower acknowledges by holding the line low as for a 0
(you see a 0); on broadcast frames, and on allocation polls (header-only, initiator = destination)
which nobody answers, you see a 1. The ACK bit never changes the message. All frames in this test complete normally (no negative-acknowledge aborts, no arbitration loss,
no retransmissions). Between frames the line stays high for at least the signal free time (CEC 9.1).

**Timing the sender may use.** Varies per frame and per edge, anywhere within:
- start bit: low 3.5-3.9 ms (3.7 nominal), falling edge to next falling edge 4.3-4.7 ms (4.5) (CEC 5.2.1);
- data bit (including EOM and ACK): falling edge to next falling edge 2.05-2.75 ms (2.4 nominal) (CEC 5.2.2);
- logical 1: low 0.4-0.8 ms (0.6); logical 0 and the follower's ACK 0: low 1.3-1.7 ms (1.5) (CEC 5.2.2);
- between frames (end of the last ACK bit period to the next start bit): 5 nominal bit periods (12 ms) when the initiator changes, 7 (16.8 ms) when the same initiator sends again, plus 0 to 1.2 ms more (CEC 9.1). The first frame starts 20 us after the signal starts; the last ACK bit is followed only by idle.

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

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the
limits above, plays it into the pins on the reference model at this clock and compares your returned
list with the messages sent: all right, in order, none missing, none extra. It then reruns the same
hand-in on the chip's RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3
on the model): firmware that needs the host to empty a FIFO quickly can pass on the model and lose
data on the chip. You get one hand-in; there is no second.