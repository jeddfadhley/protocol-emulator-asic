# Protocols and programs

## At a glance

- **27 protocols** run as programs of 2 to 64 instructions; the two USB low-speed devices are 346 and 363.
- Ten more, drawn at random, were written by fresh AI agents with the manual, example programs, assembler, reference model, judge and decoder source ([stranger test](../stranger/README.md#results-of-test-2)).
- Each program is tested against a device model that enforces the protocol's rules, and many are also judged by sigrok's decoders.
- Type in the box below to filter the full list.

Every program Chronium runs, with its size, and what the protocols added after
the hardware was frozen taught us. Each engine holds 512 instructions, and
three programs can run at once, one per engine. Sizes are assembled
instruction counts.

## Required protocols

| Protocol | Program (instructions) | What runs | Limit |
|---|---|---|---|
| UART | [`uart_tx`](../sw/programs/uart_tx.pasm) 6, [`uart_rx`](../sw/programs/uart_rx.pasm) 11 | transmit, receive (also MIDI) | |
| SPI | [`spi_master`](../sw/programs/spi_master.pasm) 4, [`spi_device`](../sw/programs/spi_device.pasm) 19, [`spi_fast`](../sw/programs/spi_fast.pasm) 2 | controller and device; 25 MHz SCK from the RAM by DMA | |
| I2C | [`i2c_master`](../sw/programs/i2c_master.pasm) 27, [`i2c_stream`](../sw/programs/i2c_stream.pasm) 10, [`smbus_pec`](../sw/programs/smbus_pec.pasm) 32 | controller with clock stretching and timeout; a fixed-rate stream mode; SMBus PEC on chip | |
| USB | [`usb_ls_tx`](../sw/programs/usb_ls_tx.pasm) 8, [`usb_ls_rx`](../sw/programs/usb_ls_rx.pasm) 10, [`usb_fs_rx`](../sw/programs/usb_fs_rx.pasm) 36 | low speed transmit and sniff; full speed receive | USB device: enumerates as a vendor device and as a keyboard in simulation (model and RTL); from the FPGA board, the keyboard has typed text to a Mac ([`usb_ls_dev`](../sw/programs/usb_ls_dev.pasm) 346, [`usb_ls_hid`](../sw/programs/usb_ls_hid.pasm) 363) |
| Ethernet 10BASE-T | [`eth_tx_fcs`](../sw/programs/eth_tx_fcs.pasm) 31, [`eth_rx_line`](../sw/programs/eth_rx_line.pasm) 31 | transmit and receive, CRC-32 frame check made and checked on chip | half duplex; frames limited by RAM and host link |
| JTAG | [`jtag`](../sw/programs/jtag.pasm) 7 | probe; the host's command word sets each scan | |
| SWD | [`swd`](../sw/programs/swd.pasm) 13 | host: line reset, IDCODE, memory read and write | |
| PS/2 | [`ps2_host`](../sw/programs/ps2_host.pasm) 29 | keyboard host, both directions | |
| CAN | [`can_tx`](../sw/programs/can_tx.pasm) 21, [`can_rx`](../sw/programs/can_rx.pasm) 64, [`can_rx_line`](../sw/programs/can_rx_line.pasm) 45 | CAN 2.0A transmit with arbitration; receive with acknowledge | |

All nine have exchanged data with another device on the FPGA board, some after reruns and some with our own firmware on the peer. PS/2's result of record is a FAIL; it passed on a rerun that met the rerun rule only in part. From 9 to 14 December the board made 34 runs of record against real devices, 18 PASS and 16 FAIL; 26 of them were on 14 December (13 PASS, 13 FAIL), with 41 more off-record diagnostic runs that are not results ([definitions and index](../test/board/2026-12-14-lab/README.md)). The [bench page](https://jeddfadhley.github.io/protocol-emulator-asic/bench.html) gives each one's peer, rate and result, with FAILs and reruns.

27 protocols in all, as 72 programs in 73 configurations, from 2 to 64 instructions. They include CAN, 1-Wire, SWD, JTAG, LIN, DMX512 and WS2812. Two larger programs are a USB low-speed device (346 instructions) and a USB HID keyboard (363). [Every program](#every-program-with-its-size)

A program is one `.pasm` file. There are 68, plus four shorter variants found by a superoptimiser. A configuration is a program with its engine settings. The timing counts are in configurations, and 48 of the 73 write pins.

## Every program, with its size

"Written" says when: *with the hardware* (designed alongside it), *after
the first freeze* (the blind test below: no RTL change), *later firmware*
(firmware only, on the shipped hardware) or *after sign-off* (firmware
only, after the layout was signed off).

<div class="tfilter"></div>

| Program | Instructions | What it does | Written |
|---|---|---|---|
| **Protocols** |  |  |  |
| [`uart_tx`](../sw/programs/uart_tx.pasm), [`uart_rx`](../sw/programs/uart_rx.pasm) | 6, 11 | UART transmit, receive (also MIDI) | with the hardware |
| [`spi_master`](../sw/programs/spi_master.pasm) | 4 | SPI controller (2 until the read fix after sign-off; `spi_fast` below is the 2-instruction 25 MHz version) | with the hardware |
| [`spi_device`](../sw/programs/spi_device.pasm) | 20 | SPI device | with the hardware |
| [`i2c_master`](../sw/programs/i2c_master.pasm) | 27 | I2C controller, clock stretching, timeout | with the hardware |
| [`i2c_stream`](../sw/programs/i2c_stream.pasm) | 10 | I2C controller in stream mode: the host plans each transfer as fixed-rate bus symbols ([`pemu/i2c_stream.py`](../sw/pemu/i2c_stream.py)), with no branch on data; clock stretching and timeout. The timing tool flags it: it waits on SCL, which it drives from the data, so the bus's rise time can move later edges | after sign-off |
| [`ws2812`](../sw/programs/ws2812.pasm) | 4 | WS2812 LEDs | with the hardware |
| [`sd_cmd`](../sw/programs/sd_cmd.pasm) | 22 | SD card commands + CRC7 | with the hardware |
| [`usb_ls_tx`](../sw/programs/usb_ls_tx.pasm), [`usb_ls_rx`](../sw/programs/usb_ls_rx.pasm) | 8, 10 | USB low speed, transmit and sniffer | with the hardware |
| [`eth_tx`](../sw/programs/eth_tx.pasm), [`eth_rx`](../sw/programs/eth_rx.pasm) | 16, 15 | 10BASE-T Ethernet ([ethernet.md](ethernet.md)) | with the hardware |
| [`onewire`](../sw/programs/onewire.pasm) | 26 | 1-Wire (DS18B20) | after the first freeze |
| [`nec_ir`](../sw/programs/nec_ir.pasm) | 21 | NEC infrared remotes | after the first freeze |
| [`ps2_host`](../sw/programs/ps2_host.pasm) | 29 | PS/2 keyboard host, both directions | after the first freeze |
| [`swd`](../sw/programs/swd.pasm) | 13 | ARM Serial Wire Debug | after the first freeze |
| [`can_tx`](../sw/programs/can_tx.pasm) | 21 | CAN 2.0A transmit with arbitration | after the first freeze |
| [`can_rx`](../sw/programs/can_rx.pasm) | 64 | CAN receive, with acknowledge | with the hardware |
| [`quadrature`](../sw/programs/quadrature.pasm) | 37 | rotary encoder (x4 quadrature) | with the hardware |
| [`dht22`](../sw/programs/dht22.pasm) | 19 | DHT22 / AM2302 sensor | with the hardware |
| [`dmx_rx`](../sw/programs/dmx_rx.pasm) | 27 | DMX512 lighting receiver | with the hardware |
| [`lin`](../sw/programs/lin.pasm) | 30 | LIN responder (cars) | later firmware |
| [`sent_rx`](../sw/programs/sent_rx.pasm) | 5 | SENT sensors (cars) | later firmware |
| [`dali`](../sw/programs/dali.pasm) | 26 | DALI lighting controller | later firmware |
| [`wiegand`](../sw/programs/wiegand.pasm) | 13 | Wiegand card reader | later firmware |
| [`jtag`](../sw/programs/jtag.pasm) | 7 | JTAG probe | later firmware |
| [`mdio`](../sw/programs/mdio.pasm) | 25 | MDIO (Ethernet PHY registers) | later firmware |
| [`i2s`](../sw/programs/i2s.pasm) | 12 | I2S audio out | later firmware |
| [`pdm_mic`](../sw/programs/pdm_mic.pasm) | 3 | PDM microphone | later firmware |
| [`sbus_rx`](../sw/programs/sbus_rx.pasm) | 21 | S.BUS radio-control receiver | later firmware |
| [`dshot`](../sw/programs/dshot.pasm) | 7 | DShot600 drone motor control | later firmware |
| [`irda_tx`](../sw/programs/irda_tx.pasm), [`irda_rx`](../sw/programs/irda_rx.pasm) | 8, 16 | IrDA infrared | later firmware |
| [`hdlc_tx`](../sw/programs/hdlc_tx.pasm), [`hdlc_rx`](../sw/programs/hdlc_rx.pasm) | 42, 23 | HDLC with FCS | later firmware |
| [`usb_fs_rx`](../sw/programs/usb_fs_rx.pasm) | 36 | USB full-speed (12 Mbit/s) receiver, using the line decoder (NRZI, unstuffing, clock recovery) | with the hardware |
| [`eth_tx_fcs`](../sw/programs/eth_tx_fcs.pasm), [`eth_rx_fcs`](../sw/programs/eth_rx_fcs.pasm) | 31, 28 | 10BASE-T with the frame check sequence (CRC-32) made and checked on the chip | with the hardware |
| [`eth_rx_line`](../sw/programs/eth_rx_line.pasm) | 31 | 10BASE-T receiver using the line decoder (Manchester, clock recovery), FCS checked on chip | with the hardware |
| [`can_rx_line`](../sw/programs/can_rx_line.pasm) | 45 | CAN receiver with acknowledge, bit timing and destuffing in the line decoder | with the hardware |
| [`smbus_pec`](../sw/programs/smbus_pec.pasm) | 32 | SMBus controller with Packet Error Checking (CRC-8 on the chip) | later firmware |
| [`spi_fast`](../sw/programs/spi_fast.pasm) | 2 | SPI controller at 25 MHz SCK (CLKDIV 0) | later firmware |
| [`qspi_read`](../sw/programs/qspi_read.pasm) | 13 | Quad-SPI flash read (0x6B) at 25 MHz SCK, tested on a flash model only; no real flash read captured yet | later firmware |
| [`autobaud`](../sw/programs/autobaud.pasm) | 56 | UART receiver for an unknown baud rate, locked on a 0x55 sync byte | later firmware |
| [`usb_ls_dev`](../sw/programs/usb_ls_dev.pasm) | 346 | USB low-speed device, endpoint 0; enumerates in simulation (model and RTL; [usb-device.md](usb-device.md)), not yet on real hardware | later firmware |
| [`usb_ls_hid`](../sw/programs/usb_ls_hid.pasm) | 363 | USB low-speed HID keyboard: `usb_ls_dev` plus interrupt endpoint 1; enumerates and types in simulation ([usb-device.md](usb-device.md#hid-keyboard)); from the FPGA board it typed to a Mac on 10 Dec 2026 ([records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)) | later firmware |
| **Beyond protocols** |  |  |  |
| [`reflex`](../sw/programs/reflex.pasm) | 5 | pin-to-pin reflex, used by the latency proof and the board probe | later firmware |
| [`dmx_bridge_rx`](../sw/programs/dmx_bridge_rx.pasm), [`ws2812_bridge`](../sw/programs/ws2812_bridge.pasm) | 64, 20 | DMX512 in, WS2812 out, engine to engine through the packet RAM ([bridge.md](bridge.md)) | later firmware |
| [`edge_stamp`](../sw/programs/edge_stamp.pasm) | 4 | edge timestamps (a logic analyser) | with the hardware |
| [`record`](../sw/programs/record.pasm), [`replay`](../sw/programs/replay.pasm), [`replay_ir`](../sw/programs/replay_ir.pasm) | 12, 11, 15 | record any signal and play it back; learning IR remote | later firmware |
| [`eth_trigger`](../sw/programs/eth_trigger.pasm) | 21 | Ethernet trigger: a pre-staged reply at a fixed time | later firmware |
| [`vga_sync`](../sw/programs/vga_sync.pasm), [`vga_pixels`](../sw/programs/vga_pixels.pasm), [`vga_plasma`](../sw/programs/vga_plasma.pasm), [`vga_scene`](../sw/programs/vga_scene.pasm), [`vga_car`](../sw/programs/vga_car.pasm) | 64, 30, 21, 101, 118 | 640×480 VGA video, 64 colours | after sign-off |
| [`conductor`](../sw/programs/conductor.pasm), [`tone`](../sw/programs/tone.pasm) | 6, 13 | music box | after sign-off |
| [`synth`](../sw/programs/synth.pasm) | 16 | MIDI synthesizer voice | after sign-off |
| [`edges`](../sw/programs/edges.pasm), [`drums`](../sw/programs/drums.pasm) | 3, 224 | the band: pin player for engines 0 and 1, drum machine on engine 2 | after sign-off |
| [`dac`](../sw/programs/dac.pasm) | 1 | 1-bit sigma-delta DAC streamed from the packet RAM (the sound card) | after sign-off |
| **Instruments** ([instruments.md](instruments.md)) |  |  |  |
| [`prbs_tx`](../sw/programs/prbs_tx.pasm), [`bert_rx`](../sw/programs/bert_rx.pasm) | 3, 14 | bit-error-rate tester: PRBS generator, self-synchronising checker | later firmware |
| [`pulse_bits`](../sw/programs/pulse_bits.pasm) | 7 | pulse-width bit receiver (DShot, WS2812), loaded by protocol autodetect | later firmware |
| `replay` + `record` or `uart_rx` | (above) | timing X-ray: no new program | later firmware |

Shorter versions found with the superoptimiser
([verification.md](verification-details.md#6-shortest-programs-the-superoptimiser-toolssuperopt)).
The shipped programs are unchanged; none of these has a complete
correctness proof (bounded solver checks and tests only):

| Program | Instructions | Shipped | Made by |
|---|---:|---:|---|
| [`edge_stamp_min`](../sw/programs/edge_stamp_min.pasm) | 3 | 4 | the solver, which showed 2 is impossible; same output for clean signals (edges at least 3 ticks apart), but a 1-2 tick glitch can flip its rising/falling parity |
| [`edge_stamp_any_min`](../sw/programs/edge_stamp_any_min.pasm) | 2 | - | the solver (a variant that may stamp an initial falling edge) |
| [`uart_tx_min`](../sw/programs/uart_tx_min.pasm) | 5 | 6 | by hand, then checked by the tool |
| [`irda_tx_min`](../sw/programs/irda_tx_min.pasm) | 7 | 8 | by hand, then checked by the tool |

## SPI modes 1 to 3 and an I2C target

The competition brief asks for SPI modes 0 to 3 and for both controller and target roles. `spi_master` covers mode 0 only, and no program made the chip an I²C target. Five programs close both gaps. They are firmware only and were written on 15 Dec 2026, after the counted runs. The counts on this page leave them out, and they live in `sw/programs/added/`.

| Program | Instructions | What it does | Timing tool |
|---|---|---|---|
| [`spi_master_mode1`](../sw/programs/added/spi_master_mode1.pasm) | 7 | SPI controller, mode 1 | not flagged |
| [`spi_master_mode2`](../sw/programs/added/spi_master_mode2.pasm) | 4 | SPI controller, mode 2: `spi_master` with SCK inverted | not flagged |
| [`spi_master_mode3`](../sw/programs/added/spi_master_mode3.pasm) | 7 | SPI controller, mode 3: `spi_master_mode1` with SCK inverted | not flagged |
| [`spi_device_modes`](../sw/programs/added/spi_device_modes.pasm) | 19 | SPI device in any mode. Y sets the phase, and the clock polarity needs no setting | flagged |
| [`i2c_target`](../sw/programs/added/i2c_target.pasm) | 63 | I²C target with a 7-bit address. It ACKs, takes written bytes and answers reads from the TX FIFO | flagged |

Each program runs on the Python model and on the RTL against a device or controller model. sigrok's decoder reads the same bytes from the pins ([`scenarios_brief.py`](../sw/pemu/scenarios_brief.py)). The controllers run at SCK of a quarter, an eighth and a sixteenth of the clock. The device runs at a sixteenth and a thirty-second. The I²C target answers at 100 and 400 kHz and never stretches the clock. The [spec audit](spec-audit.md#spi-controller-modes-1-to-3-added-programs) checks the pins against the W25Q128JV flash and the [I²C specification](spec-audit.md#i2c-target-added-program).

The two flagged programs follow a clock from outside, so the bus decides when they act. `spi_device` and `i2c_master` are flagged too.

The limits are in each program's header. A mode 1 or mode 3 controller reads a device that answers within 4 × (CLKDIV + 1) − 2 clocks, as `spi_master` does. The SPI device needs at least 8 clocks between clock edges. With CPHA 0 it drops the reply byte due after a frame's last byte, as `spi_device` does. All five passed [gate-level simulation](../test/gl-added/RESULTS.md) on the signed-off netlist at all three corners, clock for clock with the model. None is in the end-to-end proof.

### SpaceWire

Chronium sends SpaceWire Data-Strobe signalling at a set rate from 2 to 50 Mb/s ([1-word program](../sw/programs/added/spw_tx.pasm)), and receives it at 10 Mb/s ([24 words](../sw/programs/added/spw_rx.pasm)), from the packet RAM, [checked clock for clock against the RTL in simulation](../test/spacewire/RESULTS.md). The host builds and decodes the characters, and the link handshake and LVDS pads are not on chip.

## Five protocols after the first freeze

The competition's main question is flexibility: can the chip be
reprogrammed for protocols it was not designed for? As a first test,
we froze the hardware and added five protocols that played no part in that
first design, using only firmware, host code and test models. We wrote
these ourselves, with our own device models, so this is not a blind test;
the blind tests are in [stranger/](../stranger/README.md). The shipped chip
includes the changes these five prompted (see [History](#history)). This
and the following sections record what fitted, what needed a workaround,
and what did not fit.

| Protocol | Program | Instructions | Uses | Host's share |
|----------|---------|-------------:|------|--------------|
| 1-Wire (DS18B20 sensors) | [`onewire.pasm`](../sw/programs/onewire.pasm) | 26 | open drain, µs timing | CRC-8 check |
| NEC infrared remotes | [`nec_ir.pasm`](../sw/programs/nec_ir.pasm) | 21 | wait timeout + trap, `jmp pin` | none |
| PS/2 keyboard, both directions | [`ps2_host.pasm`](../sw/programs/ps2_host.pasm) | 29 | device-driven clock, timeout + trap, `pull noblock` | parity |
| ARM Serial Wire Debug | [`swd.pasm`](../sw/programs/swd.pasm) | 13 | side-set clock, autopush/autopull, turnaround | packets, parity ([`swdhost.py`](../sw/pemu/swdhost.py)) |
| CAN 2.0A transmit with arbitration | [`can_tx.pasm`](../sw/programs/can_tx.pasm) | 21 | bus read-back, timeout as idle detector, packet RAM + DMA, event flag | CRC-15, bit stuffing ([`can.py`](../sw/pemu/can.py)) |

## How the first five are tested

Each protocol has a device model that behaves like the real part and checks
the protocol's timing rules: a DS18B20 with ROM codes and a scratchpad, an IR
receiver module fed by a remote, a PS/2 keyboard that answers commands, an
ARM debug port with a memory port, and CAN nodes that destuff, check the CRC,
acknowledge and arbitrate. They are in
[`sw/pemu/periph_ext.py`](../sw/pemu/periph_ext.py) and the scenarios in
[`sw/pemu/scenarios_ext.py`](../sw/pemu/scenarios_ext.py).

The scenarios run on the Python model (`cd sw && python -m pytest tests`)
and on the RTL through the chip's SPI host port (`cd test && make`), like the
original protocols, and CI also runs them on the gate-level netlist.

To check that the tests can fail, we broke each program on purpose (wrong
pulse lengths, a sample point moved, arbitration ignored, a bit time 4% off,
the timeout disabled) and the scenarios caught each break. This was done by hand; no list of the breaks is published.

Running on the RTL found two bugs the Python model had missed. That was not
because the RTL behaves differently (the two are checked against each other
cycle by cycle). On the RTL every register access goes over SPI and takes
about 200 clocks (204 on the RTL bench), so the host is as slow as a real one, and devices kept
talking while the chip was being set up. Both bugs are described below, and
each now has a scenario that fails on the old firmware.

| Scenario | What it shows |
|----------|---------------|
| `onewire` | READ ROM, SKIP ROM + CONVERT T, MATCH ROM + READ SCRATCHPAD, temperature and both CRC-8s, a ROM code no device matches |
| `onewire_absent` | the presence bit on an empty bus |
| `nec_ir`, `nec_ir_tolerance`, `nec_ir_fast` | frames and repeat codes, noise ignored, a cut-off frame dropped by the timeout trap; remote clock 8% slow and fast |
| `nec_ir_midframe` | the receiver starts in the middle of a frame: no false leader or repeat |
| `ps2` | scan codes in; set LEDs and identify out, each acknowledged |
| `ps2_busy` | a command queued mid-frame waits for the frame to finish; nothing lost |
| `ps2_glitch` | a keyboard unplugged mid-byte: the timeout drops the half frame |
| `swd` | line reset, IDCODE, power-up handshake, AP IDR, memory write and read back through the MEM-AP |
| `swd_errors` | no answer before IDCODE is read; a bad-parity write makes later requests FAULT until ABORT clears it |
| `can_tx` | three frames at 1 Mbit/s, acknowledged by another node, including one full of stuff bits |
| `can_arbitration` | a higher-priority node starts at the same moment: the chip backs off at once, the winner's frame is intact, the retry succeeds |
| `can_busy` | the bus is busy when the chip gets a frame: it waits for the other frame and 11 idle bits |

## What we learned, protocol by protocol

**1-Wire fitted directly.** A read slot is a write-1 slot whose level the
master samples, so one 6-instruction slot loop both reads and writes. The
host writes `0xFF` to read a byte.

**NEC infrared needed a different way to measure time.** There is no timer
compare, so the firmware samples the line 1.4 units after each burst ends: low
means the next burst has started (a 0), high means a long space (a 1).

- The first version went back to wait for the next burst after sampling a 0.
  With the remote's clock 8% fast, that burst had already ended, so a bit was
  lost. Branching on the sampled level instead fixed it.
- Repeat codes are now found by polling for a burst over 3 units, not by one
  sample in a 1-unit window.
- Found on the RTL: the leader check sampled the line once, 4.6 ms after a
  burst started. A chip that starts in the middle of a frame can land on a
  data burst that happens to be low at that moment. It then took data for a
  leader and reported repeat codes that never happened. Checking the line
  continuously for the whole 4.5 ms fixed it, with no extra instructions.
- The decoder works with the remote's clock anywhere from 12% fast to 12% slow
  (measured; real remotes are within a few percent).
- The wait timeout drops a frame that stops halfway. Without it, the next
  frame decodes as garbage (we checked by turning it off).

**PS/2 fitted, with polling.** The engine cannot wait for "the keyboard
starts a frame *or* the host has data", so the idle loop polls both: `jmp pin`
on the clock, and `pull noblock` with X = 0 as the "nothing to send" value.
The loop takes 4 µs, well inside the keyboard's 30-50 µs clock-low time.

- First bug: after the 11th bit the firmware went back to idle while the
  clock was still low and took that as a new frame. Waiting for the clock to
  rise fixed it.
- Because sends start only between frames, the host never interrupts the
  keyboard.

**SWD became a general shifter.** The firmware only clocks N bits out or in
and releases the data line for reads. The host builds requests, turnarounds,
ACKs and parity from those shifts, so the same 13 instructions also drive
3-wire SPI and similar buses.

- First bug: reads were sampled half a clock after the target's edge. That is
  too soon once the chip's 2-flop input synchronizer is counted. Sampling on
  the next rising edge, a full period later (as the Raspberry Pi debug probe
  does), fixed it.
- SWCLK runs at 6.25 MHz (CLKDIV = 1), or 12.5 MHz in simulation.

**CAN fitted only partly.** This is where the missing ALU shows.

- **Transmit works.** The host adds the CRC and the stuff bits and puts the
  frame in the packet RAM. DMA feeds the engine. The firmware keeps the bit
  timing, reads the bus back at the sample point, and on a lost arbitration
  stops driving within the same bit, raises a flag and keeps sampling.
- Found on the RTL: the first version started its frame at once, even with
  another node mid-frame. CAN requires waiting for 11 recessive bits. The fix
  reuses the wait timeout as an idle detector: `wait 0 pin 0 timeout` with
  TIMEOUT = 11 bits traps only when the bus has been quiet that long, and the
  trap handler is the start of the frame. Any dominant bit restarts the wait.
- **A full receiver does not fit.** A receiver must drive the ACK slot, whose
  position depends on the data length and on how many stuff bits arrived.
  Finding it needs counting and comparing in real time, which the engines
  cannot do, and the host is too far away to answer within one bit. Raw
  capture with host-side decoding (as the USB sniffer does) would work for
  listen-only use, but we have not written it.
- **A hardware finding:** the dedicated outputs (`uo_out`) reset to 0. On a
  CAN transceiver's TXD that means "dominant", which would block the bus from
  power-up until the chip is configured. The workaround is to put TXD on a
  bidirectional pin, which floats at reset (the transceiver's pull-up keeps
  the bus recessive), and to enable the output only after setting it high.

## The CAN receiver without the line decoder: 64 instructions

With add and compare, [`can_rx.pasm`](../sw/programs/can_rx.pasm) is a
full CAN 2.0A receiver in exactly 64 instructions. Per bit it re-syncs on
falling edges, removes stuff bits, feeds the data bits to the CRC unit and
counts them. When the DLC arrives it computes where the CRC ends
(8 × min(DLC, 8) + 15 bits, with three `mov x, x + x` and one `skip x<y`),
checks that the CRC register is 0 and the CRC delimiter recessive, and then
drives the ACK slot itself. The host only collects the bits (by DMA into the
packet RAM) and a status word per frame.

![CAN bus around the ACK slot: the sender stays recessive, Chronium's TXD goes dominant for exactly one bit, and the bus shows the acknowledgement](figures/can-ack.svg)

Two things made it fit. First, the OSR's bit count works as a second
counter: the program never shifts data through the OSR, so `out null, 1`
counts a run of equal bits and `jmp !osre` (with `PULL_THRESH = 4`) asks
"fewer than 5?". Second, because a skipped instruction still takes its
tick, every path through a bit takes the same time, which is what keeps
the sample point and the ACK edge on the bit grid.

| Scenario | What it shows |
|----------|---------------|
| `can_rx` | six frames at 1 Mbit/s (0-8 data bytes, heavy stuffing, all-ones and all-zeros), each acknowledged by the chip; the sender checks that the ACK edge lands within 2 clocks of its bit grid |
| `can_rx_bad_crc` | a frame with one wrong CRC bit is reported as an error and not acknowledged; the next frame is received normally |

**Waiting for either of two events** is the other gap the blind test found, and the clearest
use is an SPI *device*: [`spi_device.pasm`](../sw/programs/spi_device.pasm)
lets the chip play the part an SPI controller talks to, such as an emulated
sensor. Every wait for a clock edge is preceded by `wake pin` (JMP_PIN =
chip select), so if the controller deselects in the middle of a byte the
wait ends at once, the half byte is dropped and the next transfer starts
aligned. The scenarios `spi_device` (replies from the TX FIFO, then 0xFF)
and `spi_device_abort` (a transfer cut off after 12 bits) cover it; with
the `wake` lines removed, `spi_device_abort` fails.

## More protocols

Three more were written, each with a device model that follows the
real part's timing:

| Protocol | Program | Instructions | Uses | Scenarios |
|----------|---------|-------------:|------|-----------|
| Rotary encoder (x4 quadrature) | [`quadrature.pasm`](../sw/programs/quadrature.pasm) | 37 | `wake` on the other input, add to count up and down | `encoder` (turned both ways), `encoder_fast` (an edge every 12 clocks) |
| DHT22 / AM2302 sensor | [`dht22.pasm`](../sw/programs/dht22.pasm) | 19 | pulse timing with TIME and add, `skip x>=y` / `skip x<y` to pick the bit, timeout trap | `dht22` (two readings, negative temperature), `dht22_absent` (no sensor, then one) |
| DMX512 fixture | [`dmx_rx.pasm`](../sw/programs/dmx_rx.pasm) | 27 | break found by a timeout or a low stop bit, address filtering | `dmx_rx` (channels 5-8 from two frames) |

With the `wake` lines removed, the encoder scenarios fail; with the `skip`
lines removed, `dht22` fails. DMX needed nothing new: it is here because it
is a protocol people ask a protocol emulator for.

CAN receiver limits: it acknowledges standard data frames. Remote and extended frames
have a different layout; their CRC check fails, so they are reported as
errors and never acknowledged (any other node on the bus acknowledges them).
It does not send error frames.

## Twelve more, firmware only

A further test of the frozen hardware: twelve more protocols from industries
the design never considered (cars, lighting, access control, drones, audio,
debug), each with firmware, a device model written from that protocol's own
specification, and scenarios that include at least one error case. No RTL
changed. Each program was also broken on purpose (a tick too long, a sample
point moved, a check removed: about 40 breaks in all) and every break was
caught by a scenario. This was done by hand; no list of the breaks is
published.

| Protocol | Program | Instr. | What the chip does | Host's share |
|----------|---------|-------:|--------------------|--------------|
| LIN 2.x responder (car body networks) | [`lin.pasm`](../sw/programs/lin.pasm) | 30 | finds the break (timeout trap), matches sync + protected ID in one compare, answers its own ID from the packet RAM 1 bit after the header, stays silent otherwise; open drain | enhanced checksum, stored with the response |
| DALI controller (lighting, IEC 62386) | [`dali.pasm`](../sw/programs/dali.pasm) | 26 | Manchester forward frame at 1200 baud, then listens 7-22 Te for the backward frame, re-locking on every edge; answer / no answer / broken answer | none |
| Wiegand reader (door access) | [`wiegand.pasm`](../sw/programs/wiegand.pasm) | 13 | a pulse on either of two lines (`wake`), any length; the frame ends on a 25 ms timeout | parity, facility and card number |
| JTAG probe (IEEE 1149.1) | [`jtag.pasm`](../sw/programs/jtag.pasm) | 7 | TCK with TMS/TDI set up before the rising edge, TDO sampled after the falling edge, 6.25 MHz | TAP state tracking |
| MDIO manager (Ethernet PHYs, clause 22) | [`mdio.pasm`](../sw/programs/mdio.pasm) | 25 | the whole frame: preamble, header, write data or turnaround + read, at 2.5 MHz | none |
| I2S audio out | [`i2s.pasm`](../sw/programs/i2s.pasm) | 12 | 16-bit stereo from the packet RAM by ring DMA, word select one bit early, 48.8 kHz with no host | refilling the ring for long sounds |
| S.BUS receiver (radio control) | [`sbus_rx.pasm`](../sw/programs/sbus_rx.pasm) | 21 | inverted 100 kbaud 8E2; even parity checked on chip by the CRC unit as a 1-bit CRC; frame start found by the idle gap | unpacking 16 × 11-bit channels |
| DShot600 (drone motor controllers) | [`dshot.pasm`](../sw/programs/dshot.pasm) | 7 | 16-bit frames from DMA, 1.66 µs bits, 37.5% / 75% pulses; DShot300/150 by CLKDIV | 4-bit CRC |
| PDM microphone | [`pdm_mic.pasm`](../sw/programs/pdm_mic.pasm) | 3 | 2.5 MHz clock, data sampled on the rising edge, 2,048 bits into the packet RAM | decimation filter (sinc³) |
| IrDA SIR (infrared data) | [`irda_tx.pasm`](../sw/programs/irda_tx.pasm), [`irda_rx.pasm`](../sw/programs/irda_rx.pasm) | 8 + 16 | 3/16-bit flashes; the receiver re-times on every flash and flags framing errors | none |
| HDLC (ISO 13239, X.25 FCS) | [`hdlc_tx.pasm`](../sw/programs/hdlc_tx.pasm), [`hdlc_rx.pasm`](../sw/programs/hdlc_rx.pasm) | 42 + 23 | flags, bit stuffing and the FCS from the CRC unit (bit-reversed for LSB-first); the receiver removes stuffing and finds flags and aborts | receiver: assembling bytes, FCS check |
| SENT sensors (SAE J2716, cars) | [`sent_rx.pasm`](../sw/programs/sent_rx.pasm) | 5 | every falling-edge interval measured exactly, no gaps, into the packet RAM by DMA | tick from the sync pulse, nibbles, CRC-4 |

All of them fit in one engine except IrDA and HDLC loopback, which use one
engine per direction. The modules are in [`sw/pemu/more/`](../sw/pemu/more/)
(one file per protocol: device model, helpers, scenarios), 33 scenarios in
all. Run one protocol's scenarios with `cd sw && python3 -m pemu.more lin`.

**What they show.** None needed a workaround. The add, compare and wake instructions did real work
again: `wake` (Wiegand: a pulse on either line), compare (LIN: sync and ID
in one `x != y`), add (SENT: gap-free interval measurement), and
`skip` (HDLC: the bit time stays constant through stuff bits). The CRC unit
was used for things it was not built for: a 1-bit CRC is an even-parity
checker (S.BUS), and bit reversal turns it into the LSB-first X.25 FCS
(HDLC). Timing tolerance was tested where the standard has one: LIN with the
commander's clock ±1.6%, DALI with the gear's ±10%, IrDA ±2.5%, SENT with a
sensor 15% slow.

**Honest limits.**
- LIN: the host computes the checksum when it loads a response (as a LIN
  driver on a microcontroller does); there is no collision readback and no
  auto-baud.
- DALI: no collision detection (needed only with several controllers).
- Wiegand: no glitch filter; any low pulse the input sees is a bit.
- JTAG: the target's TCK-to-TDO delay must be under 40 ns at 6.25 MHz
  (about 100 ns at 4.17 MHz).
- PDM: one capture is 128 words (0.8 ms); continuous capture needs a host
  that keeps up with a ring.
- HDLC transmit: a frame must be fed without gaps (from the packet RAM);
  the receiver hands the host 2-bit symbols, and the host assembles bytes
  and checks the FCS.
- SENT: nibble decoding and the CRC are on the host (the chip cannot
  divide); the slow serial channel is not decoded.
- Bidirectional DShot and an I2S receiver were not attempted.

## Record and replay: protocols nobody wrote

Every protocol above needed someone to write firmware for it. These three
programs remove that step. The chip **hears a signal once and can then
speak it**, with no host in the loop and no new firmware.

| Program | Instr. | What it does |
|---------|-------:|--------------|
| [`record.pasm`](../sw/programs/record.pasm) | 12 | captures any digital signal into the packet RAM, edge by edge: the level after the first edge, then each edge's time since the last, exact to the tick (race-free even when the signal is already running) |
| [`replay.pasm`](../sw/programs/replay.pasm) | 11 | plays it back from the RAM by DMA, every edge on its recorded tick |
| [`replay_ir.pasm`](../sw/programs/replay_ir.pasm) | 15 | a learning infrared remote: plays a recording made from an IR receiver module through an IR LED, adding the 38 kHz carrier during each burst |

Recording uses engine 0 and playback uses engine 1. The host only points
both DMA channels at the same RAM words; it never reads or moves the
recording. Up to 127 edges fit, at least 6 ticks apart and at most 65,535
apart, and CLKDIV sets the tick: at 50 MHz one recording can span from
about 30 µs to more than 2 s per edge.

The scenarios are in [`sw/pemu/more/replay.py`](../sw/pemu/more/replay.py):

- `replay`: a random signal nobody has seen (100 edges, gaps of 6-400
  clocks) comes back with **every interval exact to the clock**.
- `replay_min_gap`: edges every 6, 7 and 8 clocks, the tightest it takes.
- `replay_slow`: one tick is 10 clocks; edges on arbitrary clocks stay
  within one tick, and the error does not build up over 40 edges.
- `replay_ir`: an NEC remote's button press and repeat code are recorded.
  Engine 0 then switches to the NEC receiver program, and engine 1 replays
  the recording through an LED into a receiver module facing it. The chip's
  own NEC decoder reads back the same address and command, and every
  carrier period is exactly two ticks (38.0 kHz at CLKDIV 657).

All four pass on the model and on the RTL. The timing tool flags `replay`
and `replay_ir`, as it must: the recorded intervals are data, and they set
the edge times ([timing-table.md](timing-table.md)).

## After sign-off: video, music and MIDI

These were written after the layout was signed off, so like the first five
they are a test of the frozen hardware, and they are further from what it was
designed for.

| Program | Instructions | What it shows | Scenarios |
|---------|-------------:|---------------|-----------|
| [`vga_sync.pasm`](../sw/programs/vga_sync.pasm) | 64 | VGA 640×480 at 60 Hz: 1600 clocks per line, 525 lines, both syncs, and a background colour for every line from a 480-line table in the packet RAM (240 words, two lines per word, streamed by a ring DMA). Flags tell the other engines when a line, a picture row and a frame begin and when a line is about to end | `vga` (45 lines + 20 lines of the pattern, every pixel), `sw/tests/test_vga.py` (whole frames), `test_vga_frame` on the RTL (one whole frame) |
| [`vga_pixels.pasm`](../sw/programs/vga_pixels.pasm) | 30 | a 64×32 picture streamed from the packet RAM by a ring DMA; each 4-word row is kept in X, Y, CRC and ISR for its 15 lines; it adds one colour wire (the ink) to the background | same |
| [`vga_plasma.pasm`](../sw/programs/vga_plasma.pasm) | 21 | a moving 64-colour pattern, no RAM: two engines run it, one per 3-wire colour group; each pixel shows a counter's top bits and adds a step to it | same |
| [`vga_scene.pasm`](../sw/programs/vga_scene.pasm) | 101 | a synthwave scene from one record per line: a striped sun with its own colour gradient, a road with a dashed centre line, and ground grid lines that move toward the viewer with the host idle. The size is for the default scene (`sw/designs/synthwave.json`); scenes with kerbs are larger | `sw/tests/test_vga.py`, `test_vga_frame` |
| [`vga_car.pasm`](../sw/programs/vga_car.pasm) | 118 | engine 2 over `vga_scene`: a car seen from behind, 2 x 22 mirrored cells of 4 pixels a line, black or a light colour, its rows read from the packet RAM through the MAC unit (`mac.bias`, a row record every 4 lines) | `sw/tests/test_vga.py`, `test_vga_frame` |
| [`tone.pasm`](../sw/programs/tone.pasm) | 13 | a square-wave instrument: each half wave is exactly (value + 4) ticks, with a short gap between notes | `music_box`, `midi_synth` |
| [`conductor.pasm`](../sw/programs/conductor.pasm) | 6 | times each note of a song in the packet RAM and moves `tone` on with a flag | `music_box` |
| [`synth.pasm`](../sw/programs/synth.pasm) | 16 | the MIDI synth's voice: the whole MIDI range (8 Hz to 12.5 kHz) by repeating the count up to 16 times for low notes; each half wave is exactly (M + 1) × (X + 3) + 3 ticks | `midi_synth`, `sw/tests/test_music.py` |

**VGA.** The chip has no video hardware. One tick of `vga_sync` is 8 pixels
and one tick of `vga_pixels` is one pixel (2 clocks, a 25 MHz pixel clock),
so the sync engine's line is 100 ticks, written as instructions whose delays
add up to exactly 100. A picture pixel is 10 screen pixels: `out pins, 1 [8]`
and `jmp !osre` take 10 ticks. The 16th pixel of each word would take an
extra tick to load the next word, so `PULL_THRESH` is 15: the loop ends one
pixel early, and the last pixel's own `out` absorbs the load. The scenario
decodes the pins the way a monitor does (from each HSYNC edge, mid-pixel) and
checks every pixel, the black blanking and the sync timing. Frames of the
default designs: [figures/vga-sunset.png](figures/vga-sunset.png) and
[figures/vga-synthwave.png](figures/vga-synthwave.png) (rendered by the
playground's model; `test_vga_frame` checks that the RTL's frame has the
same SHA-256).

**64 colours.** `vga_sync` writes all 8 wires at the start of each visible
line with `out pins, 8` (autopull: one table word is two lines) and blanks
them with `mov pins, isr` (ISR holds the blanking byte). Its DMA ring covers
the whole 1,024-word RAM, so it must read exactly 1,024 words a frame: the
table is 240, and the back porch drops the other 784 with `out null, 16`
(16 in its first line, 24 in each of the other 32), so every frame starts
at the table again with no help from the host. The default table is a
sunset from deep blue to orange, dithered over 4 lines (a Bayer pattern, as
Tiny Tapeout's demoscene entries dither to these 64 colours). The picture's
ink adds the G1 wire, so the background uses the 32 colours with G1 off.

`vga_plasma` runs on engines 1 and 2 at CLKDIV 0: `mov pins, ::x` (the top
3 bits of X, bit-reversed onto R, G, B) and `mov x, x + y` per pixel, plus
`skip !flag END` and `jmp`, so a pixel is 4 clocks (320 across). It leaves
the loop when `vga_sync` raises END and draws the last 3 pixels unrolled.
After each line the start value grows by the step and the step by a
constant; at each frame the step starts again, so the pattern moves on by a
fixed amount per frame. Nothing depends on `TIME` or on the host's speed:
all three engines restart on one `CTRL` write, so the same design always
gives the same frames.

**Scene.** `vga_scene` reads one record per line from the packet RAM
(sky: 1 word; sun or ground: 2 words) and writes all 8 wires at 2 clocks a
pixel. A sun line is the sky colour, then the sun's colour from pixel
left + 2L for 2W + 3 pixels, then the sky again: two counted loops of 4
clocks (2 pixels) a step. Stripes are lines without sun. A ground line is
the ground colour with the road in the middle (its edges in the grid
colour); it is a grid line when 4 bits of depth + `TIME` are 0, and the
road's 2-pixel centre line is on when the top one of those bits is 0, so
the dashes move with the grid. A third engine, `vga_car`, draws a car
over the road: engine 2 wins the clocks it writes in, and pins hold their
value, so each cell is written once at its start, clear cells put the road
colour back, and the cells over the centre line are written again in the
centre line's clocks. The car stays inside the road on every line, so
nothing else changes colour under it. Its rows come from the packet RAM
through the MAC unit, which reads any address, so one row record serves
four lines. `TIME` moves
on by 840,000 clocks a frame, so the lines move toward the viewer every
frame with no host traffic; the host folds `TIME`'s step per line into the
stored depth, which is the per-line road table of pseudo-3D racing games
(after OutRun and Lou's Pseudo 3D Page, extentofthejam.com/pseudo). This
engine writes each line's first pixel in the same clock as `vga_sync`'s
`out pins, 8` and wins it, so `vga_sync`'s ring can read the scene's
records as its line table: the scene uses 841 of the 1,024 words.

**Designs.** [`sw/pemu/video.py`](../sw/pemu/video.py) builds a demo from a
small JSON file ([`sw/designs/`](../sw/designs/)): colour stops for the
background, a 64×32 picture (text, rows of `#`, or a PNG) and its ink, or a
pattern (curve, tilt, speed). `python3 -m pemu.video sw/designs/sunset.json`
checks the colours (only the 64 the PMOD shows; not the ink's wire),
prints the budget (RAM words, instruction words, clocks per pixel, engines),
renders frames through the playground's JavaScript model and writes a PNG
(and a GIF for a pattern). The design file stores the frames' SHA-256;
`sw/tests/test_vga.py` checks that the JavaScript model, `model.py` and the
design agree, and `VGA_DESIGN=... make TESTCASE=test_vga_frame` checks one
RTL frame against the same hash.

**Music box.** Both DMA channels stream the same song from the packet RAM,
one word per note: a length (4 bits) and a half period (12 bits). `conductor`
counts the length and sets flag 0; `tone` checks the flag once per wave
period with `skip !flag 0` + `jmp`, which takes the same time either way, so
the pitch stays exact until the note changes. With 1 µs ticks notes are in
tune to within 2 cents up to C6.

**MIDI synth.** MIDI is a UART at 31,250 baud, so `uart_rx` receives it
unchanged (CLKDIV 199). The host turns note-on and note-off messages
(with running status and real-time bytes) into words for `synth`.

`synth` covers a whole piano and more. With `tone`'s 12-bit count of 1 µs
ticks the lowest note is B2 (122 Hz); `synth` takes 4 more bits, M, and
repeats the count M + 1 times, so a half wave reaches 65 ms (8 Hz). The host
picks the M and X closest to each note: high notes use M = 0 and single
ticks, so every key from A0 to C8 is within 7 cents. The note changes only
at the end of a whole wave, and the host writes a new word only once
`synth` has taken the last one (flag 0 clear), so the FIFO never holds an
old note.

**Chords on one voice.** Each engine makes one tone, and engine 0 is busy
receiving MIDI, so the chip can't sound two notes at once. With several
keys held, the host plays them in turn, lowest first, 25 ms each (40 notes a
second): the arpeggio that 8-bit computers and game consoles used for
chords, which the ear hears as a shimmering chord. The `midi_synth`
scenario sends a note, a note low enough to need M > 0, a three-key chord
and releases through the chip's input pin, and checks every half wave that
comes out, and that the chord's notes take turns in order.

## Running them on real hardware

Divide the clock for real time: 1-Wire and PS/2 use 1 µs ticks
(CLKDIV = 49 at 50 MHz), NEC uses 70.3 µs ticks (CLKDIV = 3514), SWD CLKDIV =
1, and CAN CLKDIV = 1 / 3 / 7 / 15 for 1 Mbit/s / 500 / 250 / 125 kbit/s
(`can_rx`: 0 / 1 / 3 / 7). The
tests run 1-Wire, NEC and PS/2 faster than real time (each program's timing
is in ticks, so this scales cleanly) to keep simulations short.

Open-drain buses (1-Wire, PS/2) need external pull-ups on the `uio` pins:
4.7 kΩ for 1-Wire, and 5 V-tolerant level shifting for PS/2. CAN needs a
3.3 V transceiver (e.g. SN65HVD230). An IR receiver module (TSOP38238) can
connect to `ui_in` directly. On the FPGA board, 1-Wire, NEC and CAN output
was captured from the pins on 9 Dec with no device attached. On 14 Dec, PS/2
ran through the board's own PS/2 bridge (result of record FAIL; it passed on
a rerun that met the rerun rule only in part), CAN ran against real
controllers on an off-spec logic-level bus without transceivers, and SWD
read a Pico's debug ports ([lab record](lab-2026-12-14.md)). The wiring
above (pull-ups, level shifting, a transceiver, an IR receiver) has not been
tried, and none of these has run on silicon.

## History

The five protocols added after the first freeze were written against an earlier revision of
the hardware with no RTL change. The gaps they found (add and compare, a
wait on either of two events, a reset strap for the dedicated outputs, more
program memory) are all in the shipped chip.
