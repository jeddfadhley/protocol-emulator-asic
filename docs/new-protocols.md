# Protocols and programs

## At a glance

- **27 protocols** run as programs of 2 to 64 instructions; 17 were written after the hardware was frozen.
- Ten more, drawn at random, were written by fresh AI agents from the manual alone ([stranger test](../stranger/README.md#results-of-test-2)).
- Each program is tested against a device model that enforces the protocol's rules, and many are also judged by sigrok's decoders.
- Type in the box below to filter the full list.

Every program PEMU runs, with its size, and what the protocols added after
the hardware was frozen taught us. Each engine holds 512 instructions, and
three programs can run at once, one per engine. Sizes are assembled
instruction counts.

## Every program, with its size

"Written" says when: *with the hardware* (designed alongside it), *after
the first freeze* (the blind test below: no RTL change), *v4* (with the
last hardware change), *final chip* or *after sign-off* (on the final v4
chip, firmware only).

<div class="tfilter"></div>

| Program | Instructions | What it does | Written |
|---|---|---|---|
| **Protocols** |  |  |  |
| [`uart_tx`](../sw/programs/uart_tx.pasm), [`uart_rx`](../sw/programs/uart_rx.pasm) | 6, 11 | UART transmit, receive (also MIDI) | with the hardware |
| [`spi_master`](../sw/programs/spi_master.pasm) | 4 | SPI controller (2 until the read fix after sign-off, see SPI at 25 MHz below) | with the hardware |
| [`spi_device`](../sw/programs/spi_device.pasm) | 19 | SPI device | v4 |
| [`i2c_master`](../sw/programs/i2c_master.pasm) | 27 | I2C controller, clock stretching, timeout | with the hardware |
| [`ws2812`](../sw/programs/ws2812.pasm) | 4 | WS2812 LEDs | with the hardware |
| [`sd_cmd`](../sw/programs/sd_cmd.pasm) | 15 | SD card commands + CRC7 | with the hardware |
| [`usb_ls_tx`](../sw/programs/usb_ls_tx.pasm), [`usb_ls_rx`](../sw/programs/usb_ls_rx.pasm) | 8, 10 | USB low speed, transmit and sniffer | with the hardware |
| [`eth_tx`](../sw/programs/eth_tx.pasm), [`eth_rx`](../sw/programs/eth_rx.pasm) | 16, 15 | 10BASE-T Ethernet ([ethernet.md](ethernet.md)) | with the hardware |
| [`onewire`](../sw/programs/onewire.pasm) | 18 | 1-Wire (DS18B20) | after the first freeze |
| [`nec_ir`](../sw/programs/nec_ir.pasm) | 21 | NEC infrared remotes | after the first freeze |
| [`ps2_host`](../sw/programs/ps2_host.pasm) | 29 | PS/2 keyboard host, both directions | after the first freeze |
| [`swd`](../sw/programs/swd.pasm) | 13 | ARM Serial Wire Debug | after the first freeze |
| [`can_tx`](../sw/programs/can_tx.pasm) | 21 | CAN 2.0A transmit with arbitration | after the first freeze |
| [`can_rx`](../sw/programs/can_rx.pasm) | 64 | CAN receive, with acknowledge | v4 |
| [`quadrature`](../sw/programs/quadrature.pasm) | 37 | rotary encoder (x4 quadrature) | v4 |
| [`dht22`](../sw/programs/dht22.pasm) | 19 | DHT22 / AM2302 sensor | v4 |
| [`dmx_rx`](../sw/programs/dmx_rx.pasm) | 27 | DMX512 lighting receiver | v4 |
| [`lin`](../sw/programs/lin.pasm) | 30 | LIN responder (cars) | final chip |
| [`sent_rx`](../sw/programs/sent_rx.pasm) | 5 | SENT sensors (cars) | final chip |
| [`dali`](../sw/programs/dali.pasm) | 26 | DALI lighting controller | final chip |
| [`wiegand`](../sw/programs/wiegand.pasm) | 13 | Wiegand card reader | final chip |
| [`jtag`](../sw/programs/jtag.pasm) | 7 | JTAG probe | final chip |
| [`mdio`](../sw/programs/mdio.pasm) | 25 | MDIO (Ethernet PHY registers) | final chip |
| [`i2s`](../sw/programs/i2s.pasm) | 12 | I2S audio out | final chip |
| [`pdm_mic`](../sw/programs/pdm_mic.pasm) | 3 | PDM microphone | final chip |
| [`sbus_rx`](../sw/programs/sbus_rx.pasm) | 21 | S.BUS radio-control receiver | final chip |
| [`dshot`](../sw/programs/dshot.pasm) | 7 | DShot600 drone motor control | final chip |
| [`irda_tx`](../sw/programs/irda_tx.pasm), [`irda_rx`](../sw/programs/irda_rx.pasm) | 8, 16 | IrDA infrared | final chip |
| [`hdlc_tx`](../sw/programs/hdlc_tx.pasm), [`hdlc_rx`](../sw/programs/hdlc_rx.pasm) | 42, 23 | HDLC with FCS | final chip |
| [`usb_fs_rx`](../sw/programs/usb_fs_rx.pasm) | 36 | USB full-speed (12 Mbit/s) receiver, using the line decoder (NRZI, unstuffing, clock recovery) | v5 |
| [`eth_tx_fcs`](../sw/programs/eth_tx_fcs.pasm), [`eth_rx_fcs`](../sw/programs/eth_rx_fcs.pasm) | 31, 28 | 10BASE-T with the frame check sequence (CRC-32) made and checked on the chip | v5 |
| [`eth_rx_line`](../sw/programs/eth_rx_line.pasm) | 31 | 10BASE-T receiver using the line decoder (Manchester, clock recovery), FCS checked on chip | v5 |
| [`can_rx_line`](../sw/programs/can_rx_line.pasm) | 42 | CAN receiver with acknowledge, bit timing and destuffing in the line decoder | v5 |
| **Beyond protocols** |  |  |  |
| [`edge_stamp`](../sw/programs/edge_stamp.pasm) | 4 | edge timestamps (a logic analyser) | with the hardware |
| [`record`](../sw/programs/record.pasm), [`replay`](../sw/programs/replay.pasm), [`replay_ir`](../sw/programs/replay_ir.pasm) | 12, 11, 15 | record any signal and play it back; learning IR remote | final chip |
| [`eth_trigger`](../sw/programs/eth_trigger.pasm) | 21 | Ethernet trigger: a pre-staged reply at a fixed time | final chip |
| [`vga_sync`](../sw/programs/vga_sync.pasm), [`vga_pixels`](../sw/programs/vga_pixels.pasm) | 50, 30 | 640×480 VGA video | after sign-off |
| [`conductor`](../sw/programs/conductor.pasm), [`tone`](../sw/programs/tone.pasm) | 6, 13 | music box | after sign-off |
| [`synth`](../sw/programs/synth.pasm) | 16 | MIDI synthesizer voice | after sign-off |
| **Instruments** ([instruments.md](instruments.md)) |  |  |  |
| [`prbs_tx`](../sw/programs/prbs_tx.pasm), [`bert_rx`](../sw/programs/bert_rx.pasm) | 3, 14 | bit-error-rate tester: PRBS generator, self-synchronising checker | final chip |
| [`pulse_bits`](../sw/programs/pulse_bits.pasm) | 7 | pulse-width bit receiver (DShot, WS2812), loaded by protocol autodetect | final chip |
| `replay` + `record` or `uart_rx` | (above) | timing X-ray: no new program | final chip |

Shorter versions found with the superoptimiser
([verification.md](verification.md#shortest-programs-the-superoptimiser-toolssuperopt)).
The shipped programs are unchanged; none of these has a complete
correctness proof (bounded solver checks and tests only):

| Program | Instructions | Shipped | Made by |
|---|---:|---:|---|
| [`edge_stamp_min`](../sw/programs/edge_stamp_min.pasm) | 3 | 4 | the solver, which showed 2 is impossible; same output for clean signals (edges at least 3 ticks apart), but a 1-2 tick glitch can flip its rising/falling parity |
| [`edge_stamp_any_min`](../sw/programs/edge_stamp_any_min.pasm) | 2 | - | the solver (a variant that may stamp an initial falling edge) |
| [`uart_tx_min`](../sw/programs/uart_tx_min.pasm) | 5 | 6 | by hand, then checked by the tool |
| [`irda_tx_min`](../sw/programs/irda_tx_min.pasm) | 7 | 8 | by hand, then checked by the tool |

## What does not fit, and why

A list of protocols that fit means more next to a list of those that don't.

Every row is worked out from the shipping chip's numbers below: three
engines of 512 instructions, a 1,024-word packet RAM that engines can also
read and write through the MAC unit, and a CRC unit of up to 32 bits
([isa.md](isa.md)).
The table below takes the protocols a reviewer is most likely to ask
about and works out, from the chip's fixed numbers, which limit stops each
one. Where a row says **fits** and no program existed, we wrote one and
tested it at the limit (on the Python model and the RTL). Rows marked
*untested* are worked out on paper and have not been run.

**The fixed numbers.** Every row below comes back to one of these.

| Resource | Limit | What it means |
|---|---|---|
| Clock | 50 MHz (20 ns) | one instruction per clock per engine |
| Output edges | one pin write per instruction, placed on a 10 ns grid (`late`) | the fastest square wave is 25 MHz; an edge can be off its ideal time by up to 5 ns |
| Input | 2-flop synchronizer, sampled every 20 ns | the engine sees a pin 2 clocks after it changes. A device's reply comes back late by a fixed amount, and firmware has to account for it |
| Program | 512 instructions per engine, 3 engines | the largest receiver, `can_rx`, is 64; with the line decoder, `can_rx_line` is 42. No row below is limited by program size |
| Arithmetic | add, compare, a CRC unit of up to 32 bits, one shared 16×16 multiply-accumulate | the CRC unit is the only XOR on the chip. No divide or popcount |
| Packet RAM | 1,024 × 16 bits = 16,384 bits | DMA moves up to one word per clock. On the model, an engine streams 4 bits per clock to or from the RAM with no stalls. Engines can also read and write single words through the MAC unit (`RD`, `WR`: 2 clocks each) |
| Host link | SPI at clk/8 = 6.25 Mbit/s at most; about 5 µs per register access | anything faster than 6.25 Mbit/s sustained has to fit in the RAM. A reply that needs the host takes microseconds, not clocks |
| Pins | 20 usable after the host SPI: 8 bidirectional, 7 output, 5 input | no wide parallel buses |
| Analog | none: digital pads only | line drivers, comparators, 3-level or CML signalling and bus power are external |

**The table.** *Fits*: shown by a program and scenarios. *Fits with host
help*: the chip keeps the timing and the host does the arithmetic.
*Should fit (untested)*: worked out on paper, not run. *Partial*: some
roles or modes fit and others don't. *Does not fit*: no firmware can make
it work on this chip.

| Protocol | Verdict | Binding limit | The numbers |
|---|---|---|---|
| **USB full speed** (12 Mbit/s) | receive fits (`usb_fs_rx`, line decoder); transmit and device replies do not fit | bit rate vs clock | A bit is 4.17 clocks. Transmit: edges fall on a 10 ns grid, so the best placement (80/90/80 ns bits) is up to 3.3 ns off, and USB allows 3.5 ns of jitter in total (TDJ1), which leaves 0.2 ns for everything else. A device reply is a transmit, so it fails on the same jitter, whatever the reply logic. Receive: the line decoder does NRZI, destuffing and SE0, and `usb_fs_rx` checks the CRC-16 on chip (scenarios `usb_fs_rx`, `usb_fs_rx_slow`: 64-byte DATA packets, ±0.25% clock). Raw capture at one sample per clock fills the RAM in 16,384 / 50 MHz = 328 µs, about 3,900 USB bits |
| **USB low speed, as a device (enumeration)** | should fit (untested); no program | none found on paper | Transmit and sniffing work (`usb_ls_tx`, `usb_ls_rx`). A device must start its reply within 6.5 bit times (4.3 µs, 216 clocks) of the host's packet ending, and one host register access takes about 5 µs, so the reply must be decided on the chip. On paper it can be: the line decoder does NRZI, destuffing and SE0 at 1.5 Mbit/s as `usb_fs_rx` does at 12; CRC-5 and CRC-16 fit the CRC unit; `skip x == y` compares PID and address; the ACK after SETUP is a fixed packet; and an IN is answered with DATA the host staged in the RAM in advance, or with NAK (which USB allows) until it has. `usb_ls_tx` (8) and `usb_fs_rx` (36) together use under a tenth of one engine. Data toggles and descriptors stay on the host. As a USB *host* (to a keyboard), the only reply with a time limit is a fixed ACK, staged as `eth_trigger` does: should fit (untested) |
| **100BASE-TX** (line side) | does not fit | symbol rate vs clock | 125 Mbaud MLT-3 is 2.5 symbols per clock, and an engine changes a pin at most once per clock. The three levels themselves exist (`DIFF`, plus releasing both wires, as 10BASE-T idle does), but not at that rate. The 4B5B coding and scrambler would also need XOR |
| **100 Mbit/s through an external PHY** (RMII) | partial, should fit (untested) for frames up to 1,518 bytes in one direction | RAM + host link | RMII is 2 bits per 50 MHz clock, so the chip must be clocked from the PHY's reference clock. On the model, a 1-instruction `out pins, 2` / `in pins, 2` loop streams to and from the RAM with no stalls. The RAM holds 2,048 bytes (164 µs at 100 Mbit/s), so a full frame with its preamble (1,526 bytes, 763 words) fits with no help from the host; both directions at full size at once (about 1,530 words) do not, and the host refills at 6.25 Mbit/s at most. The FCS is computed on the host (the CRC unit takes 1 bit per instruction, and this loop moves 2), and the host also finds where a frame ends: a 1-instruction loop cannot watch CRS_DV |
| **1000BASE-T** | does not fit | everything | 4 pairs × 125 Mbaud PAM-5 with echo cancellation: 20 bits per clock, plus analog signal processing |
| **10BASE-T full duplex** | should fit (untested) | none found | The engines already transmit and receive independently. What is missing is announcing full duplex: auto-negotiation's Fast Link Pulse burst (a 16-bit code word sent as pulses 62.5 µs apart, every 16 ms) in place of `eth_tx`'s single link pulse; `eth_tx` uses 16 of its 512 words. With the RAM split 512/512 between directions, frames of about 1,000 bytes fit each way; a full-size frame both ways at once (763 + 764 words) needs the host to drain or refill mid-frame. The ping demo's host code (`sw/pemu/ethhost.py`) still uses two 64-word halves, so its frames stay at 124 / 117 bytes |
| **10BASE-T full-size frames** (1,518 bytes) | receive fits; transmit should fit (untested) | RAM | 1,518 bytes is 12,144 bits, 759 words, in a 1,024-word RAM, so no host draining is needed. Scenario `eth_rx_fcs_full` (`sw/pemu/scenarios_v5.py`): a 1,518-byte frame into 763 words, FCS checked on chip. Transmit: `eth_tx_fcs` takes preamble, SFD and frame from the RAM, 3 + 761 = 764 words for a 1,514-byte frame (the chip adds the FCS); its scenario sends frames up to 142 bytes, not a full-size one |
| **Ethernet ARP + ping with no host** | should fit on paper (untested; a staged reply fits) | the transmitter fetching its own words | The FCS (CRC-32) is made and checked on chip (`eth_tx_fcs`, `eth_rx_fcs`). Engines read and write the RAM through the MAC unit (`RD`, `WR`), so a frame received by DMA can be checked and a reply built in place. The checksums need little arithmetic: swapping the IP addresses leaves the IP header checksum unchanged, and an echo reply changes only the ICMP type (8 to 0), so its checksum takes one ones'-complement addition of 0x0800 (RFC 1624). What is missing is a transmitter that fetches its words through the MAC unit (one `RD` per 16 bits, 80 clocks at 10 Mbit/s), because only the host starts a DMA. Shown so far: [`eth_trigger`](ethernet.md#trigger-a-reply-at-a-fixed-time-with-no-host), a reply the host staged, FCS included, sent 9.70 µs after a matching frame every time |
| **CAN FD** | partial | data-phase bit time; stuff bits in the CRC | CRC-17 and CRC-21 fit the 32-bit CRC unit, and program size is no limit (`can_rx_line` is 42 of 512 words). But CAN FD's CRC also covers the dynamic stuff bits, which the line decoder removes before the CRC unit sees them, so an acknowledging receiver would destuff in firmware, as `can_rx` does, at up to 10 clocks per data-phase bit (5 Mbit/s): not shown to keep up. Transmit with the frame built on the host (CRC, stuff count, fixed stuff bits), switching to a data phase of up to 5 Mbit/s: should fit (untested), but without the data-phase bit checking (transmitter delay compensation). 8 Mbit/s is 6.25 clocks per bit, which can't be built from 10 ns steps |
| **FlexRay** (10 Mbit/s) | partial: transmit shown on the model; receive does not fit | sampling rate; arithmetic | Transmit: a [stranger-test](../stranger/README.md) agent wrote it (`stranger/flexray`, 80 + 14 instructions on two engines, 24-bit frame CRC and 11-bit header CRC on chip, sigrok's decoder agrees). Its host feeds the TX FIFO faster than the real SPI port allows, so it fails on the RTL; a full frame (254 bytes, 10 bits per byte, about 2,600 bits) fits the RAM, so a DMA would remove that limit (untested). Receive: the standard samples 8 times per bit (80 MHz) and takes a majority vote; the chip can sample 5 times. Clock synchronisation needs a fault-tolerant midpoint (sorting and dividing) |
| **SPI at 25 MHz** | fits | the clock: one pin write per clock | [`spi_fast`](../sw/programs/spi_fast.pasm), 2 instructions. Scenario `limits.spi_25mhz`: 256 bytes from the RAM by DMA with no gaps, every SCK period exactly 2 clocks, 20 ns of MOSI setup and hold. 25 MHz is the ceiling. Reads arrive 2 periods late (the synchronizer); see QSPI. Found while writing this table: the original `spi_master` (2 instructions) sampled MISO on the rising edge, which the synchronizer turns into the value from 2 clocks earlier. It read correctly only up to 6.25 MHz (CLKDIV 1), and there only with a device answering within 40 ns. At 12.5 MHz (CLKDIV 0) every bit read was the one before. Fixed after sign-off, firmware only: `spi_master` (now 4 instructions) samples MISO on the falling edge that ends each bit, a full SCK period after the device was asked for it, and holds SCK high while the RX FIFO is full, because a stalled `in` samples again later and must not stall after the falling edge. Same config, 4 ticks per SCK period, writes unchanged except that MOSI now changes 1 tick before the rising edge instead of 2. Reads are right at every CLKDIV with a device answering within 4 (CLKDIV + 1) - 2 clocks of SCK falling: 40 ns at 12.5 MHz, 120 ns at 6.25 MHz. Scenarios `spi_master_fast_read`, `spi_master_read_6mhz`, `spi_master_read_3mhz` (8 bytes each way, the RX FIFO left full mid-transfer), `spi_master_read_limit` (a slower device is caught one bit late), and `spi_master_v4_read` (the old program, failing at CLKDIV 0) |
| **Quad SPI flash** | fits, at 25 MHz | the clock; RAM | [`qspi_read`](../sw/programs/qspi_read.pasm), 13 instructions: command 0x6B (Fast Read Quad Output), 25 MHz SCK, 100 Mbit/s into the RAM. The 2-period input lag is fixed, so two extra samples after the last clock absorb it. Scenarios: `limits.qspi` (255 and 7 bytes; the flash's output valid up to 40 ns after SCK falls; no contention on the IO lines) and `limits.qspi_too_slow` (output after 40-60 ns: the data comes back half a byte off, as predicted). The scenarios use a 128-word DMA window (255 bytes); the RAM holds 2,048 bytes, so up to 2,047 bytes per command should fit with the full-RAM DMA registers (untested). Sustained reads run at the host's speed. DTR and QPI modes were not tried |
| **I2C Fast-mode Plus** (1 MHz) | fits (logic) | pad drive, not logic | `i2c_master` takes 10 ticks per bit, so CLKDIV 4 gives 1 MHz. The scenarios already run it at 2.5 MHz against the target model. Fm+ requires 20 mA of sink current; we have not characterised the pads, so plan on an external Fm+ buffer |
| **I2C High-speed mode** (3.4 MHz) | partial (untested) | bit timing; electrical | With 10-tick bits the choices are 5 MHz (too fast) or 2.5 MHz, which HS mode allows. HS mode also needs an active (current-source) pull-up on SCL from the controller and a speed change after the master code (a host write while SCL is held low). Neither has been written |
| **SMBus with PEC** | fits | none: CRC-8 fits the CRC unit | [`smbus_pec`](../sw/programs/smbus_pec.pasm), 32 instructions: `i2c_master` with the PEC computed on the chip from every data bit on SDA, in both directions. ACK bits are sampled 2 bits wide, so they stay out of the CRC. Scenarios: `limits.smbus_pec` (Write Word and Read Word with PEC to a target that requires it) and `limits.smbus_pec_errors` (a wrong PEC is NACKed and the write discarded; a bit flipped on a read is caught). For a write, the host reads the PEC from the CRC register while SCL is held low, and sends it as the last byte |
| **SD card, 4-bit bus** | fits with host help (untested) | CRC count | Each of the 4 data lines carries its own CRC-16, and there is one CRC unit per engine, so the host checks them. A 512-byte block plus its four CRCs (4,160 bits, 260 words) fits the RAM whole, so the transfer runs at 25 MHz SCK with no mid-block wait; sustained throughput is the host's (6.25 Mbit/s at most). 25 MHz SCK itself is reachable (QSPI above). The command line already works (`sd_cmd`, CRC-7 on the chip) |
| **DVI / HDMI (TMDS), MIPI D-PHY** | does not fit | bit rate; encoding; signalling | 640×480 TMDS is 252 Mbit/s per lane × 3 lanes: 5 times the clock per lane. TMDS coding needs XOR and popcount, and the signalling is CML. D-PHY is at least 80 Mbit/s per lane, with separate low-power and high-speed levels. What does fit is analog VGA at a 25 MHz pixel clock (`vga_sync`, `vga_pixels`) |
| **PCIe, SATA** | does not fit | bit rate | 2.5 and 1.5 Gbit/s are 50 and 30 times the clock, with a SerDes, clock recovery and 8b/10b coding |
| **JTAG at speed** | fits at 6.25 MHz; 12.5 MHz should fit (untested) | input synchronizer; host link | `jtag` at CLKDIV 1. At 12.5 MHz the shipped program samples TDO before it has passed the synchronizer. Sampling with a fixed lag (as `qspi_read` does) would fix it. TMS and TDI are 2 bits per TCK from the host, so long scans average at most about 3 MHz |
| **SWD at speed** | fits at 6.25 MHz (12.5 MHz in simulation) | host round trips | `swd` samples a full period after the target's edge. The host builds each packet and checks each ACK, so throughput depends on SPI round trips (about 5 µs per register access), not on SWCLK |
| **I3C** | partial (untested) | double-data-rate sampling | SDR at 12.5 MHz push-pull: the clock fits, and reads need fixed-lag sampling (the target's output delay is at most 12 ns). The parity bit can come from the CRC unit (a 1-bit CRC, as `sbus_rx` uses). Dynamic address assignment (64-bit open-drain arbitration) could be host-driven shifts, as in `swd`, and in-band interrupts could use `wake`. Program size is no limit at 512 words; HDR-DDR (data on both edges) needs sampling at fixed lags on both edges, not worked out |
| **DALI-2** | partial | multi-controller collision detection not written | DALI forward and backward frames work (`dali`). DALI-2's 24-bit frames for input devices are a different loop count: should fit (untested). A system with several controllers needs collision detection: per-bit read-back and back-off, which `can_tx` does for CAN but nobody has written for DALI. Bus power and isolation are external |
| **Manchester at 20 Mbit/s** | does not fit | clock; instructions per bit | A half bit is 25 ns (1.25 clocks), so edges land up to 5 ns off (20% of a half bit). `eth_tx` needs 4 instructions per bit and `eth_rx` about 5 clocks per bit, and a bit here is 2.5 clocks. Shown: 10 Mbit/s (10BASE-T). Exactly 25 Mbit/s can be sent from half bits encoded in advance, one per clock from the RAM: 16,384 half bits, up to 1,024 bytes per burst (transmit only, untested) |
| **RS-485 with collision detection** | should fit (untested) | the transceiver, not the chip | The driver enable comes from side-set, and the per-bit read-back with back-off is what `can_tx` does. RS-485 drivers are push-pull, though: two drivers fighting give an undefined level, so detection is only reliable with dominant/recessive wiring (drive only 0s, bias resistors for idle). That makes it CAN-like |
| **PS/2, device side** | should fit (untested) | none found | The device makes the clock (10-16.7 kHz), checks before each pulse whether the host is holding the clock low (`jmp pin`), and clocks in host commands with the ACK bit. That is about the size of `ps2_host` (29 words). Microsecond timing is easy |
| **CRC-32 framing on the chip** (also CRC-17/21/24) | fits | none: the CRC unit is 32 bits | Any width up to 32, left-justified ([isa.md](isa.md) 2.3). Shown: the Ethernet FCS made and checked on chip (`eth_tx_fcs`, `eth_rx_fcs`), CRC-24/OpenPGP on the model (`sw/tests/test_crc32.py`), and FlexRay's 24-bit frame CRC in the stranger test. Each engine has one CRC unit with one polynomial, so a protocol with two CRCs over different fields (FlexRay's header and frame) uses two engines |
| **Wide parallel buses** (SDRAM, parallel SRAM/NOR, RGB LCD) | does not fit | pin count | 20 usable pins. SDRAM needs about 39 and an RGB panel about 28. An 8-bit 8080-style LCD (8 data and 4 control lines) fits the pins (untested) |

**What the table says.** Two limits account for almost every "no":

- The clock: one pin write per clock means a 25 MHz ceiling and a 10 ns grid.
- The packet RAM behind a 6.25 Mbit/s host link: bursts are fast, but
  sustained throughput is the host's. The RAM holds a full 1,518-byte
  Ethernet frame, so the limit bites only beyond one frame.

Two rows (USB low speed as a device, ping with no host) work on paper but
have no program yet. Program space limits no row. The input synchronizer
looks like a limit at 25 MHz,
but it costs a fixed delay that firmware can absorb (`qspi_read`), so it is
not one. Analog front ends (10BASE-T receive, CAN, RS-485, DALI) are outside
the chip by design.

The three new programs were written after sign-off for this table. Their
scenarios are in [`sw/pemu/more/limits.py`](../sw/pemu/more/limits.py)
(`cd sw && python3 -m pemu.more limits`) and pass on the model and the RTL.


## The blind test: five protocols after the first freeze

The competition's main question is flexibility: can the chip be
reprogrammed for protocols it was not designed for? To test that honestly,
we froze the hardware and added five protocols that played no part in the
design, using only firmware, host code and test models. This and the
following sections record what fitted, what needed a workaround, and what
did not fit.

| Protocol | Program | Instructions | Uses | Host's share |
|----------|---------|-------------:|------|--------------|
| 1-Wire (DS18B20 sensors) | [`onewire.pasm`](../sw/programs/onewire.pasm) | 18 | open drain, µs timing | CRC-8 check |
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
the timeout disabled) and confirmed the scenarios caught every one.

Running on the RTL found two bugs the Python model had missed. That was not
because the RTL behaves differently (the two are checked against each other
cycle by cycle). On the RTL every register access goes over SPI and takes
about 250 clocks, so the host is as slow as a real one, and devices kept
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

## v4: the CAN receiver that did not fit

With v4's instructions, [`can_rx.pasm`](../sw/programs/can_rx.pasm) is a
full CAN 2.0A receiver in exactly 64 instructions. Per bit it re-syncs on
falling edges, removes stuff bits, feeds the data bits to the CRC unit and
counts them. When the DLC arrives it computes where the CRC ends
(8 × min(DLC, 8) + 15 bits, with three `mov x, x + x` and one `skip x<y`),
checks that the CRC register is 0 and the CRC delimiter recessive, and then
drives the ACK slot itself. The host only collects the bits (by DMA into the
packet RAM) and a status word per frame.

![CAN bus around the ACK slot: the sender stays recessive, PEMU's TXD goes dominant for exactly one bit, and the bus shows the acknowledgement](figures/can-ack.svg)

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

**Waiting for either of two events** is the other v4 gap, and the clearest
use is an SPI *device*: [`spi_device.pasm`](../sw/programs/spi_device.pasm)
lets the chip play the part an SPI controller talks to, such as an emulated
sensor. Every wait for a clock edge is preceded by `wake pin` (JMP_PIN =
chip select), so if the controller deselects in the middle of a byte the
wait ends at once, the half byte is dropped and the next transfer starts
aligned. The scenarios `spi_device` (replies from the TX FIFO, then 0xFF)
and `spi_device_abort` (a transfer cut off after 12 bits) cover it; with
the `wake` lines removed, `spi_device_abort` fails.

## v4: more protocols

Three more were written for v4, each with a device model that follows the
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

## December: twelve more, on the final chip

The final test of the frozen v4 chip: twelve more protocols from industries
the design never considered (cars, lighting, access control, drones, audio,
debug), each with firmware, a device model written from that protocol's own
specification, and scenarios that include at least one error case. No RTL
changed. Each program was also broken on purpose (a tick too long, a sample
point moved, a check removed: about 40 breaks in all) and every break was
caught by a scenario.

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

**What they show.** None needed a workaround. The v4 additions did real work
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
- PDM: the scenario captures 128 words (2,048 bits, 0.8 ms at 2.5 MHz);
  the whole RAM holds 16,384 bits (6.5 ms) with the full-RAM DMA registers
  (untested). Continuous capture needs a host that keeps up with a ring.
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

All four pass on the model and on the RTL. The timing proof
(`formal/ni_run.sh`, in [verification.md](verification.md)) explains why
the playback is exact: the countdown loop's timing cannot depend on the
recorded values, only on the count, so each edge lands where the
arithmetic says.

## After sign-off: video, music and MIDI

These were written after the v4 layout was signed off, so like the first five
they are a test of the frozen hardware, and they are further from what it was
designed for.

| Program | Instructions | What it shows | Scenarios |
|---------|-------------:|---------------|-----------|
| [`vga_sync.pasm`](../sw/programs/vga_sync.pasm) | 50 | VGA 640×480 at 60 Hz: 1600 clocks per line, 525 lines, both syncs, and the background colour. Flags tell the other engine when a line and a picture row begin | `vga` (45 lines, every pixel), `sw/tests/test_vga.py` (two whole frames), `test_vga_frame` on the RTL (one whole frame) |
| [`vga_pixels.pasm`](../sw/programs/vga_pixels.pasm) | 30 | a 64×32 picture streamed from the packet RAM by a ring DMA; each 4-word row is kept in X, Y, CRC and ISR for its 15 lines | same |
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
checks every pixel, the black blanking and the sync timing. One frame from
the RTL is in [figures/vga-frame.png](figures/vga-frame.png).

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
connect to `ui_in` directly. None of these has been tried on the FPGA board or
silicon yet.

## History

- **First freeze.** The five blind-test protocols were written against the
  RTL as of commit `f8aba2f` (the 8x4 layout), with no RTL change. Every
  one fitted in the 32 instructions an engine could then address, so any
  two could run at once.
- **v3** gave each engine its own 64-word program memory.
- **v4** added add, compare (`skip <cond>`), wait-for-either (`wake`) and a
  reset strap for the dedicated outputs, to close the gaps the blind test
  found (next section), and the CAN receiver, SPI device, rotary encoder, DHT22
  and DMX512 programs were written with it. The FPGA self-tests passed on
  v4 on 2026-11-22.
- **Final chip.** v4 is the submitted design. Everything written since
  (the twelve December protocols, record and replay, the Ethernet trigger,
  VGA, music, MIDI and the instruments) is firmware and host code only.

### What the blind test said about the hardware

Four of the five protocols fitted with no workaround beyond ordinary firmware
design. That supports the main claim: the engines are general enough for
protocols nobody planned for. The gaps are specific, and they point to the
next hardware changes:

1. **A small add/compare unit** would let firmware count stuff bits and
   field lengths (a CAN receiver), check parity on the chip, and compare
   times. *Done in v4:* `mov x, x + src` adds, and `skip <cond>` compares
   (`x<y`, `x==y`, sign, odd, FIFO levels, any flag). See the CAN receiver
   above.
2. **Waiting on either of two conditions** would remove the PS/2 polling
   loop and cut its reaction time to one tick. *Done in v4:* `wake txdata`
   before a `wait` ends it on either event; `ps2_host` now uses it.
3. **A configurable reset level for `uo_out`** would make every output pin
   safe for buses that must idle high. *Done in v4:* `ui_in[7]` held high
   during reset starts `uo_out[6:0]` high.
4. **More program memory**: the PS/2 host already uses 29 of the 32 words one
   engine can have. *Done in v3:* each engine now has its own 64-word memory
   and programs can be 64 instructions long.

