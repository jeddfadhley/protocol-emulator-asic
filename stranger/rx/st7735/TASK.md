# Task: ST7735 4-line serial receiver on Chronium (receive round)

**Protocol.** Sitronix ST7735 TFT controller, 4-line serial MCU interface (CSX, SCL, SDA, D/CX), write
direction. Public spec: Sitronix ST7735 datasheet,
http://www.displayfuture.com/Display/datasheet/controller/ST7735.pdf (sections, cited by title: "Serial
interface" - 4-line write mode, data transfer break/pause; "AC characteristics" - serial interface
timing; "Command list" - system and panel function commands). The ST7735R/S datasheets use the same
interface. You have no network; the facts below are the ones the judge relies on.

**Your role.** A bus monitor beside the display: you see what the MCU writes. Listen only: the chip must
never drive a signal pin. ST7735 writes have no acknowledge or reply; no read commands are sent, so only
the MCU drives SDA.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** CSX (chip select, active low) on ui_in[0], idle high. SCL on ui_in[1], low whenever no bit is
clocked. SDA on ui_in[2]. D/CX on ui_in[3] (low = command byte, high = parameter/pixel byte). Before the
first and after the last message SDA is low and D/CX high; between messages SDA and D/CX keep whatever
level they last had, or change (they are don't-care while CSX is high).

**Settings fixed for this test.** 4-line serial, 8-bit transfers, MSB first, SDA sampled on the rising
SCL edge (SPI mode 0: SCL idles low). Write only. Each test sends 12 messages.

**One message.** One CSX-low frame: a dict `{"cmd": c, "params": [p0, p1, ...]}`, c = the command byte
(0-255), params = the following parameter or pixel bytes in order (each 0-255), 0 to 256 of them (memory
write frames are the long ones). Example: `{"cmd": 42, "params": [0, 2, 0, 129]}` (column address set),
`{"cmd": 41, "params": []}` (display on). **Payload bits of one message:** 8 x (1 + number of params).

**What the sender puts on the wire for one message** ("Serial interface", 4-line write). CSX falls; then
the command byte with D/CX low, then each parameter byte with D/CX high, 8 SCL pulses per byte, bit 7
first; SDA is read at each rising SCL edge; D/CX is read with the last bit (D0) of each byte. CSX rises
after the last byte. CSX never rises inside a byte, and never between the bytes of one message: one
CSX-low frame = one message, always exactly one command byte, first. No check fields, no padding.

**Timing the sender may use** ("AC characteristics", serial write: tscycw >= 66 ns, tshw, tslw >= 15 ns,
tsds, tsdh >= 10 ns, D/CX setup and hold >= 10 ns, tcss, tcsh >= 15 ns, tchw >= 40 ns; whole 20 ns
clocks):
- SCL rate per message anywhere from 1 MHz to 12.5 MHz, duty 25-75 %, every edge jittered by up to +-20
  ns. Any single SCL high or low phase can be as short as 20 ns; every rise-to-rise and fall-to-fall
  period is at least 80 ns. Longest SCL high: about 0.8 us.
- Between two bytes of a message SCL may stay low an extra 0 to 2 us.
- SDA changes only while SCL is low, at least 20 ns before the rising edge and not before the previous
  falling edge.
- D/CX changes only while SCL is low or CSX high: at least 20 ns after the last falling edge of a byte
  and 20 ns before the next byte's first rise.
- CSX falls 20 ns to 1 us before the first rising SCL edge; rises 20 ns to 1 us after the last falling
  SCL edge; stays high 40 ns to 5 us between messages. The receiver must work over all of this range.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal is
idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal starts
2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its length and
`info["messages"]` how many messages it carries. receive() returns the list of messages, in order, each
exactly as "One message" defines, at most 2,000,000 clocks after the signal ends. While receive() runs,
with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64
words from the chip (every read counts, status polls too) and write at most W + 16; it may not read
PIN_IN, and may not write pin registers or pin configuration. The firmware does the receiving: finding
edges, recovering bits and framing, and assembling fields happen on the chip. The host only collects
words and splits or joins them into the message's fields (shifts, masks, byte order). Decoding samples,
durations or line codes on the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the
limits above, plays it into the pins on the reference model at this clock and compares your returned
list with the messages sent: all right, in order, none missing, none extra. It then reruns the same
hand-in on the chip's RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3 on
the model): firmware that needs the host to empty a FIFO quickly can pass on the model and lose data on
the chip. You get one hand-in; there is no second.
