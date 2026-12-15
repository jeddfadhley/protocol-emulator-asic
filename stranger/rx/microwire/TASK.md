# Task: Microwire receiver on Chronium (receive round)

**Protocol.** MICROWIRE (National Semiconductor), as used by 93Cx6 serial EEPROMs. Public spec:
National Semiconductor AN-452 (MICROWIRE serial interface) and the Microchip 93XX46/56/66/76/86
datasheets (e.g. 93LC46B, https://www.microchip.com/en-us/product/93LC46B): "Functional
Description", "Instruction Set", "AC Characteristics" (2.5 V <= Vcc < 4.5 V). No network; the facts
below are the ones the judge relies on.

**Your role.** A listener on the bus (the EEPROM's side, receiving what the master sends on DI).
Listen only: the chip must never drive a signal pin, and the sender does not wait for any reply.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** CS on ui_in[0] (idle low, active high); SK on ui_in[1] (idle low); DI (master to device)
on ui_in[2] (idle low); DO (device to master) on ui_in[3] (released = pulled high).

**Settings fixed for this test.** 4-wire Microwire, CS active high, SK idle low, MSB first, DI
sampled on the rising SK edge. Devices of every size and organization are mixed in one test
(address field 6-11 bits; data words 16 bits for x16, 8 bits for x8).

**One message.** One CS-high frame that has a start bit: a Python `str` of `'0'`/`'1'`, the DI
level at every rising SK edge after the start bit, in wire order, 8 to 44 characters. Example
(WRITE, 93C46 x16, address 0x3F, data 0x1234): `"01111111" + "0001001000110100"`.
**Payload bits of one message:** its length (one bit per character).

**What the sender puts on the wire** ("Functional Description", "Instruction Set"). CS rises
with SK low; the first rising SK edge, with DI high, is the start bit (not part of the message);
then 2 opcode bits and the address field, MSB first; then 16 or 8 data bits for WRITE (01) and
WRAL (00 01). ERASE = 11 + address; READ = 10 + address; EWEN = 00 11..., EWDS = 00 00...,
ERAL = 00 10... (rest of the address field don't-care: report what was sent). On READ the master
keeps clocking 1 or 2 words (16/32 clocks x16, 8/16 x8) with DI held low: those zeros are part
of the message; DO shows a dummy 0 and the data. After the last bit SK goes low, then CS; every
SK rise in the frame is one bit. After WRITE, ERASE, ERAL and WRAL the master polls "Ready/Busy
status": CS high with no SK clocks and DI low, DO low (busy) until the self-timed cycle ends,
then high (ready), then CS low. That frame has no start bit and is not a message.

**Timing the sender may use** ("AC Characteristics"; varied per frame and per edge):
- SK high time and low time each 260 ns to 2 us (13-100 clocks), each half varying +-10 % edge
  to edge around the sender's setting: fastest 1.92 MHz, slowest 250 kHz.
- DI changes while SK is low, at least 100 ns before the next rise (tDIS); hold >= tCKH.
- CS rise to first SK rise (tCSS): 100 ns to 4.1 us; DI is already high when CS rises.
- Last SK fall to CS fall (tCSH): 20 ns to one SK half period (spec minimum 0).
- CS low between frames (tCSL): 250 ns to 10 us.
- Ready/busy poll: DO low within 250 ns of CS rise; busy ends 1 to 6 ms (WRAL: up to 15 ms)
  after the instruction's CS fall; CS falls 100 ns to 10 us after DO goes high.
- Idle before the first frame: 20 to 40 us.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the
signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`.
The signal starts 2,000 clocks after setup() returns and plays while receive() runs;
`info["clocks"]` is its length and `info["messages"]` how many messages it carries. receive()
returns the list of messages, in order, each exactly as "One message" defines, at most
2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the messages
of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the chip (every
read counts, status polls too) and write at most W + 16; it may not read PIN_IN, and may not
write pin registers or pin configuration. The firmware does the receiving: finding edges,
recovering bits and timing, and assembling fields happen on the chip. The host only collects
words and splits or joins them into the message's fields (shifts, masks, byte order); it may
drop check fields. Decoding samples, durations or line codes on the host is "pass with host
help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside
the limits above, plays it into the pins on the reference model at this clock and compares your
returned list with the messages sent: all right, in order, none missing, none extra. It then
reruns the same hand-in on the chip's RTL, where every host access goes over SPI and takes about
220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO quickly can pass
on the model and lose data on the chip. You get one hand-in; there is no second.
