# Board protocol captures judged by sigrok, 9 Dec 2026

Board: Basys 3, Chronium v5 bitstream (chip ID 0x5045, version 5, 50.000 MHz).
Logic analyser: XIAO RP2040 at 200 MHz. One PIO sample every N x 5 ns, written to RAM by DMA, started by an edge on the pin (sw/xiao/probe.py, mode "capture").
Code: branch board-capture, sw/pemu/boardcapture.py. Traces, manifest and per-capture JSON: docs/board-capture-2026-12-09/.

The same register writes went to the board and to the Python model (sw/pemu/model.py, unchanged). Data reaches the engine from the packet RAM by DMA, so the host is out of the timing once the start write lands.

## Wiring as used
- PEMU pin 7 (JA10) goes to XIAO GP3 (D10).
- XIAO GP1 (D7) gets no signal from JB8 (PEMU pin 13): no edges in two tries. The wire looks loose.
- So every protocol ran on pin 7 alone (PEMU_CAPTURE_ONE_PIN=1). SPI and I2C need two pins and were not run.

## Results

| protocol | setting | decoded items | sigrok verdict (stand-in) | payload match | timing vs model |
|---|---|---|---|---|---|
| can_1m | can_tx 1000 kbit/s on pin 7 (loopback; no other node: no ACK) | 1 | clean | yes | 56/56 edges within 1 sample (10 ns) after -11.8 ppm fit; max 9.2 ns |
| can_500k | can_tx 500 kbit/s on pin 7 (loopback; no other node: no ACK) | 1 | clean | yes | 34/34 edges within 1 sample (10 ns) after -11.3 ppm fit; max 9.0 ns |
| dali | dali.pasm (push-pull) Manchester, Te 416.6 us, pin 7; no gear — push-pull copy, loopback, no ACK | 6 | clean | yes | 56/56 edges within 1 sample (1000 ns) after +5.6 ppm fit; max 977.0 ns |
| dmx | replay.pasm, 250 kbit/s DMX512 (break 100 us, MAB 12 us), 6 slots, pin 7 — replayed (host-computed waveform, chip places each edge) | 8 | 2 warnings | yes | 32/32 edges within 1 sample (100 ns) after +0.0 ppm fit; max 0.0 ns |
| nec | replay.pasm, NEC unit 562.5 us (4.5 us ticks), demodulated, pin 7 — replayed (host-computed waveform, chip places each edge) | 5 | clean | yes | 72/72 edges within 1 sample (1000 ns) after +3.8 ppm fit; max 842.2 ns |
| onewire | onewire.pasm (push-pull) CLKDIV 49 (1 us ticks), pin 7; no device — push-pull copy, loopback, no ACK | 7 | clean | yes | 196/196 edges within 1 sample (200 ns) after -1.0 ppm fit; max 193.8 ns |
| uart_fast_pin7 | pin 7 231,481 Bd (8N1, DMA) | 32 | clean | yes | 184/184 edges within 1 sample (5 ns) after +6.7 ppm fit; max 3.4 ns |
| uart_mbd_pin7 | pin 7 1,562,500 Bd (8N1, DMA) | 60 | clean | yes | 392/392 edges within 1 sample (5 ns) after +12.5 ppm fit; max 3.7 ns |
| uart_slow_pin7 | pin 7 115,741 Bd (8N1, DMA) | 50 | clean | yes | 305/306 edges within 1 sample (40 ns) after +12.9 ppm fit; max 51.7 ns |
| ws2812 | ws2812.pasm CLKDIV 5: 1.2 us bits, 6 LEDs, GRB, pin 7 | 6 | clean | yes | 288/288 edges within 1 sample (5 ns) after +21.0 ppm fit; max 3.7 ns |

### How to read the table
- **sigrok verdict:** the stand-in sw/pemu/sigrok.py decoded every trace. The real sigrok-cli (Ubuntu package, decoders at the pinned commit) decoded the same .sr files in run https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48370602267 (conclusion: success). All annotations were identical on 10/10 decoder runs. The 5 runs that have an expected payload passed on both judges. DMX's 2 warnings are UART frame errors inside the break, which is expected for a break.
- **Payload match:** every decoded payload equals what was sent: UART bytes, CAN ID, data and CRC-15, DMX slots, NEC address and command plus a repeat code, 1-Wire ROM commands and ROM, DALI forward frames, WS2812 colours.
- **Timing vs model:** each captured edge is compared with the model's edge, both measured from the trigger edge. The fixed pad delay therefore cancels and is not measured here. A straight-line fit absorbs the two crystals' frequency difference. The fitted ppm values swing between -12 and +21 because most captures span only 40 us to 4 ms. Over the long captures (NEC 111 ms, DALI 50 ms) the fit is +4 to +6 ppm.
- Of 1,616 edges, 1,615 lie within one sample of the model.
- The exception is uart_slow: one edge is 51.7 ns off after the fit, with 40 ns samples. Without the fit every edge there is within 40 ns (raw max 40 ns).

### Labels and limits
- **Push-pull copies:** I2C, 1-Wire and DALI drive the bus with PIN_OE (open-drain). The runs here use copies of the programs with pindirs turned into pins and the levels inverted, plus push noblock. Their inputs read the chip's own output through loopback, so there is no ACK and no presence pulse.
- **Replayed waveforms:** NEC and DMX have no transmit program on the chip. They are played by replay.pasm from a host-computed edge list: the chip places each edge, but the waveform comes from the host.
- **Added samples:** the capture starts at the trigger edge, so 64 idle samples are added in front of each trace for the decoders. These are the only samples that were not measured.
- **CAN:** there is no other node, so the ACK slot is recessive.

## Audio (pin 7 on GP3)
- **Ode to Joy (tone engine):** first 7.2 s. 15 notes in the song's order, all within 0.7 cents of A440 equal temperament. WAV: 2026-12-09-ode-to-joy-board.wav.
- **Smooth Grooves, one voice:** 14.4 s. 27 notes, all within 1.4 cents, following the melody. WAV: 2026-12-09-smooth-grooves-board.wav.
- **Smooth Grooves, sound-card mode (pemu.fpga dac), first board run:**
  - **First attempt: no music.** Pin 7 played the 64 prefilled words, then went low.
  - **Cause (host side):** BridgeStream padded the wire with one long write burst to register 0x7F. The SPI address increments after every word (docs/isa.md, except at the streaming ports), so the burst wrapped to 0x00 and wrote zeros over the instruction memory and every register.
  - **Why the tests missed it:** the test's BridgeSim wrote every word to the same address.
  - **Fix (board-capture, sw/pemu/dac.py):** padding is now single-word writes to 0x7F, one frame each. BridgeSim models the address increment, and the old code now fails the bridge test. New regression test; sw/tests/test_dac.py passes 11/11.
  - **Second attempt:** the full song (20.1 s) played. The dac command printed no ring-low warning.
  - **Capture:** the XIAO streamed pin 7 over USB, one sample per 1.28 us, 65.1 s, no gaps, 0 overruns.
  - **Comparison with the stream the PC rendered:** both put through the same 1 kOhm / 10 nF RC (15.9 kHz) plus a 4th-order 12 kHz low-pass. Correlation in 19 one-second windows: median 0.981, minimum 0.965.
  - **Not evidence:** bit-for-bit agreement (53 %). The XIAO samples once per bit on its own crystal, so its sampling phase drifts across the chip's bit edges.
  - WAV: 2026-12-09-smooth-grooves-dac-board.wav
