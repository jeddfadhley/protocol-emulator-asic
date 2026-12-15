# CAN to UART bridge

A CAN bus carries short frames between controllers. A PC or a logger
usually reads them through a CAN-to-serial adapter, which is a small
microcontroller with a CAN controller. Chronium does the same job with two
programs and no host in the data path.

Engine 0 receives each frame on the CAN bus and acknowledges it, as any
node on the bus does. Engine 1 sends the frame's bytes on a UART pin. The
frame passes between them through the packet RAM. After setup the host
does nothing. The chip's RTL is unchanged: this is firmware only.

The delay is fixed by the two programs, so it can be computed in advance.

**At 500 kbit/s, from the falling edge of Chronium's own ACK on TXD to the
falling edge of the first UART start bit: 149 to 152 clocks, which is 2.98
to 3.04 µs at 50 MHz.**

Both edges are Chronium output pins, so on a board their pad delays cancel.

Files:
- programs: [`can_bridge_rx.pasm`](../sw/programs/added/can_bridge_rx.pasm) (62
  of 64 words) and [`uart_tx_bridge.pasm`](../sw/programs/added/uart_tx_bridge.pasm)
  (20 words). They were written after the counted runs, so they live in
  `sw/programs/added/` and the counts of the 72 shipped programs leave them out;
- scenario, checks and the sigrok judge: [`sw/pemu/can_bridge.py`](../sw/pemu/can_bridge.py)
  and [`can_bridge_judge.py`](../sw/pemu/can_bridge_judge.py);
- board tool: [`sw/pemu/can_uart_bridge.py`](../sw/pemu/can_uart_bridge.py);
- tests: [`sw/tests/test_can_uart_bridge.py`](../sw/tests/test_can_uart_bridge.py)
  and two cases in [`test/test_bridge_rtl.py`](../test/test_bridge_rtl.py).

## How it works

| | Engine 0 (receiver) | Engine 1 (transmitter) |
|---|---|---|
| Program | `can_bridge_rx` | `uart_tx_bridge` |
| CLKDIV | 50 ticks a CAN bit: 0 at 1 Mbit/s, 1 at 500 kbit/s, 3 at 250 kbit/s | 3: 8 ticks a bit, 1.5625 Mbaud |
| Pins | RXD: pin 11, `ui_in[3]`. TXD: pin 4, `uio[4]` | UART TX: pin 13, `uo_out[5]` |
| DMA | channel 0: FIFO to RAM | channel 1: RAM to FIFO |

**Receiver.** `can_bridge_rx` is `can_rx_line` with three changes. The
line decoder recovers the bit clock and removes stuff bits, as before. The
program checks the CRC and drives the ACK slot dominant for one bit. It
now also reads extended frames: when the IDE bit is recessive it reads the
18 more identifier bits. It writes one byte per RAM word, so a data byte
can never look like the end of a frame. After the frame it writes a status
word, 4 pad words and then rings a doorbell flag. Flags 1 and 2 alternate,
as in the [DMX bridge](bridge.md). A doorbell is one flag bit, so two
flags let the receiver run one frame ahead.

**Transmitter.** `uart_tx_bridge` waits for the doorbell and drops the 4
pads. It then sends the low byte of each word as 8N1, LSB first. It stops
after the status word, whose high byte is not zero. Its DMA reads at most
4 words ahead, so the pads keep it from reading a word the receiver has
not written yet.

**The UART record.** Each frame becomes one record. The line idles between
records.

| Bytes | Standard frame | Extended frame |
|---|---|---|
| Identifier | `ID[10:3]`, then `ID[2:0]` RTR IDE | `ID[28:21]`, `ID[20:18]` SRR IDE, `ID[17:10]`, `ID[9:2]`, `ID[1:0]` RTR r1 |
| Length | r0 and DLC | r0 and DLC |
| Data | min(DLC, 8) bytes | min(DLC, 8) bytes |
| CRC | `CRC[14:7]`, `CRC[6:0]` | `CRC[14:7]`, `CRC[6:0]` |
| Status | 0xFF: acknowledged. 0xFE: an error | the same |

Bit 0 of the second byte is IDE, so a reader knows the format from it. A
standard frame with 8 data bytes is 14 bytes. An extended one is 17. The
reader can check the CRC itself. `parse_record()` in `can_bridge.py` does.

## The latency, counted

All counts are clocks of the 50 MHz chip clock. `latency_window()` in
`can_bridge.py` computes them.

| Step | Clocks at 500 kbit/s |
|---|---|
| Receiver: from the `set pins, 0` that starts the ACK to `set flag`, 60 ticks at CLKDIV 1 | 120 |
| The transmitter sees the flag on the next clock | 1 |
| The transmitter waits for its next tick at CLKDIV 3 | 0-3 |
| Transmitter: 7 ticks from its `wait` to the start bit | 28 |
| **Total** | **149-152** |

The 60 receiver ticks are the ACK slot itself (49), the release, the
status word, the pads and the flag choice.

| CAN rate | Window (clocks) | At 50 MHz |
|---|---|---|
| 1 Mbit/s | 89-92 | 1.78-1.84 µs |
| 500 kbit/s | 149-152 | 2.98-3.04 µs |
| 250 kbit/s | 269-272 | 5.38-5.44 µs |

Both engines' clock dividers start on the same clock. So the
transmitter's wait depends only on where the receiver's tick falls in its
own 4-clock cycle. At 500 kbit/s only 150 and 152 occur. At 250 kbit/s
every frame takes 272.

**When the UART is behind.** A record can take longer to send than the
next frame takes to arrive. An extended 8-byte record lasts 109 µs. A
standard frame with no data lasts about 100 µs at 500 kbit/s. The
transmitter then starts the next record 90 ticks after the start bit of
the previous record's last byte. Nothing is lost, because the two flags
hold the second doorbell. At 250 kbit/s the UART is never behind.

## Evidence

**Model** (`sw/tests/test_can_uart_bridge.py`, run on every push):
- the Blue Pill's own frames, from the unmodified STM32_CAN `Write`
  example: three loops, the sender sampling at 88.9 % as its bxCAN does;
- random standard and extended frames at three rates, with clock errors up
  to ±0.15 % and random gaps;
- DLC 0, 8, 9 and 15, the lowest and highest identifiers, data that
  stuffs every fifth bit;
- a bad CRC and a remote frame: not acknowledged, record status 0xFE, and
  the next frames whole;
- sigrok's `can` and `uart` decoders agreeing with the sent frames;
- the board tool end to end, on the model behind the fake serial bridge.

The sender is our own model of a CAN controller (`CanSender`). It checks
every bit it sends. An ACK that starts before the ACK slot, or ends after
it, shows there as a bit error. It sends each frame once and answers a
missing ACK with an error flag, as the Blue Pill's example does.

**Model, many frames** (`test.yaml`, jobs `can-bridge` and
`can-bridge-merge`). Ten shards run 1,060 random frames. sigrok's
unmodified `can` decoder reads the bus as Chronium's RXD sees it. Its
`uart` decoder reads the UART pin. For every frame, the sent frame, the
acknowledged frame on the bus and the UART record must agree. Every
latency must be inside the window, or follow the rule for a UART that is
behind. The merge job prints the histogram. The real `sigrok-cli` then
decodes the first case of each shard.

Result on the Mac (11 Dec 2026, `can_bridge_judge`, 20 shards, seeds 3000-3059):

The run had 60 cases and 1,120 frames, 341 of them extended. Every frame was
acknowledged, and both decoders agreed with the sent frame in every one.

| Rate | Window | Latency: frames | Behind the previous record | ACK edge minus slot start (clocks): frames |
|---|---|---|---|---|
| 1 Mbit/s | 89-92 | 89: 79, 90: 94, 91: 98, 92: 83 | 101 | +1: 206, +2: 249 |
| 500 kbit/s | 149-152 | 150: 93, 152: 121 | 3 | -2: 57, -1: 103, 0: 55, +1: 2 |
| 250 kbit/s | 269-272 | 272: 448 | 0 | -13 to -5: 448 |

The CI jobs had not run when this page was written. Their result is in the
job summary of `can-bridge-merge`.

**RTL.** `test/test_bridge_rtl.py` runs two cases on Icarus: 6 frames at
1 Mbit/s and 4 at 500 kbit/s. Both benches start the CAN sender the same
number of clocks after the engines' restart pulse. The RTL's UART and TXD
lines must then equal the model's, change for change, to the clock. They
do. The latencies were 91, 91, 92 and 91 clocks at 1 Mbit/s, with two
records behind. At 500 kbit/s they were 152, 150, 152 and 150.

`test/gl_programs.py` has the same 1 Mbit/s case as job `x_can_bridge`.
Its RTL lockstep with the model passed. It has not run on the gates.

## On the board (Monday)

Run on Monday 14 Dec with a Teensy 4.0 (FlexCAN) as the sender instead of
the Blue Pill, on a transceiver-less diode bus: GO on the third sender
firmware after two FAILs; the latency capture (run B) was not run
([lab record](lab-2026-12-14.md#can-receive-and-uart-forwarding)). The plan
below is as written before the run.

The board tool sets up the bridge and leaves the board alone. It then reads
the packet RAM back and judges an optional sigrok capture. The peer is an
STM32F103 "Blue Pill" running the unmodified STM32_CAN example `Write`
(pazi88/STM32_CAN @ `3fe2247`). It sends five frames every 50 ms at
500 kbit/s: 0x1A5, 0x1AC32CF5 (extended), 0xA63 (extended), 0x23 and
0x55, each with 8 bytes and a counter. The library's `begin()` turns
automatic retransmission off. A frame Chronium does not acknowledge is
lost, and the counter shows the gap.

**Wiring** (Basys 3 names, as `pemu.can_peer`):

| From | To |
|---|---|
| JA7 (pin 4, TXD) | transceiver A, D |
| transceiver A, R | JC3 (pin 11, RXD) |
| JA6 (3.3 V), JA5 (GND) | transceiver A, power |
| Blue Pill PA12 (CAN_TX) | transceiver B, D |
| transceiver B, R | Blue Pill PA11 (CAN_RX) |
| CANH, CANL | CANH, CANL, twisted, 120 Ω at each end |
| analyser D0, D1, D2 | JC3 (RXD), JA7 (TXD), JB8 (pin 13, UART) |

Use 3.3 V transceivers only, such as the SN65HVD230.

```
cd sw
python3 -m pemu.can_uart_bridge --seconds 0.3 --peer-fw-sha <sha256 of the image>
python3 -m pemu.can_uart_bridge --seconds 0.3 --capture can-uart.sr   # with a capture
```

The capture must hold RXD, TXD and the UART pin. Sample at 24 MS/s or
more. The tool writes a witness folder in `test/board/`.

**GO** needs all of these:
- at least 5 frames forwarded, each record with a good CRC and status 0xFF;
- the five `Write` frames in order, with no counter step missing;
- the UART engine's DMA caught up with the receiver's;
- with a capture, every frame sigrok sees acknowledged has its record, and
  every latency is inside the window, give or take one sample.

## Limits

- **One-way only.** The transmitter's engine uses its one DMA channel to
  read the RAM. Nothing goes from the UART back to the bus.
- **Data frames only.** A remote frame is reported as an error and not
  acknowledged. So is a frame with r0 or r1 recessive. Every controller
  sends them dominant.
- **Not a full CAN node.** Chronium never transmits frames, error flags or
  overload frames, and keeps no error counters. It only acknowledges good
  frames.
- **Rates.** One CAN bit must be 50 engine ticks: 1 Mbit/s, 500, 250 or
  125 kbit/s at 50 MHz. The model ran 1 Mbit/s, 500 and 250 kbit/s. The
  RTL ran 1 Mbit/s and 500 kbit/s.
- **ACK timing.** Chronium's ACK edge sits a few clocks off the sender's
  slot start. At 250 kbit/s it is up to 13 clocks early, 6.5 % of a bit.
  The Blue Pill samples the CRC delimiter at 87.5 % of the bit, before
  that edge.
- **No back-pressure.** The ring is 1,024 words. A sustained burst faster
  than the UART would overwrite records. The two flags absorb one frame.
- **DLC 9 to 15.** These carry 8 bytes, and Chronium forwards them so.
  sigrok's `can` decoder reads them as CAN FD lengths, so the sigrok check
  uses DLC 0 to 8 only.
- **No board run yet.** Everything above is the model and the RTL. The
  board is an FPGA, not silicon.
