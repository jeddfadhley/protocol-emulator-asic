# Firmware clock rates on the 60 MHz demo board

The 60 MHz Ethernet image and its board loader are described in [Ethernet](ethernet.md). The following is a conversion table for the other shipped programs in `sw/programs`. The existing FPGA presets, protocol simulation fixtures, and recorded measurements generally use 50 MHz. A value suggested below for another protocol is a calculation unless a test is identified.

At 60 MHz a core clock is 16⅔ ns, a falling-edge write has 8⅓ ns resolution, and a two-clock input synchronizer takes 33⅓ ns. With register value D = CLKDIV, one engine tick lasts (D + 1)/60 µs. At the same D and the same instruction counts, multiply every 50 MHz rate by 1.2 and every duration by 5/6. To keep a tick duration, choose D60 = round(1.2 × (D50 + 1)) − 1 and check the actual rate. The host SPI limit of core/8 becomes 7.5 MHz. It is separate from the programmable SPI master.

## Asynchronous serial

`uart_tx`, `uart_tx_min` and `uart_rx` use eight ticks per bit. The table gives the integer divider and resulting baud. The 50 MHz board image at D=53 would give 138,889 baud at 60 MHz. The lab host's `uart_divider(baud, hz)` already takes the clock as an argument.

| Target baud | D at 50 MHz | D at 60 MHz | Actual baud at 60 MHz |
|---:|---:|---:|---:|
| 1,200 | 5207 | 6249 | 1,200 |
| 2,400 | 2603 | 3124 | 2,400 |
| 4,800 | 1301 | 1561 | 4,801.54 |
| 9,600 | 650 | 780 | 9,603.07 |
| 19,200 | 325 | 390 | 19,181.59 |
| 31,250 (MIDI) | 199 | 239 | 31,250 |
| 38,400 | 162 | 194 | 38,461.54 |
| 57,600 | 108 | 129 | 57,692.31 |
| 115,200 | 53 | 64 | 115,384.62 (+0.16%) |
| 230,400 | 26 | 32 | 227,272.73 |
| 460,800 | 13 | 15 | 468,750 |
| 921,600 | 6 | 7 | 937,500 |

## Per-program timing

| Programs | Timing at 60 MHz |
|---|---|
| `i2c_master`, `smbus_pec` | With the synchronized SCL wait, budget at least 10 ticks per data bit. D=59 for ~100 kHz, D=14 for ~400 kHz, D=5 for ~1 MHz. Old D=49 gives ~120 kHz. Stretching and byte boundaries add time. CRC-8 is independent of SCL. |
| `spi_master`, `spi_fast`, `spi_device` | Master SCK = 15 MHz/(D+1), including 15, 7.5 and 3.75 MHz at D=0,1,3. D=14 gives 1 MHz. Fast master SCK = 30 MHz/(D+1). Peripheral's documented SCK ceiling of core/16 is 3.75 MHz. Master's D=0 MISO delay budget of two clocks is 33.3 ns. |
| `qspi_read`, `sd_cmd` | Quad read at D=0 is 30 MHz SCK, 120 Mbit/s during data. SD SPI data bits take five ticks, up to 12 MHz within bytes at D=0, with additional setup ticks between bytes. CRC7 is unchanged. |
| `jtag`, `swd`, `mdio` | Four ticks per clock. JTAG/SWD D=1 gives 7.5 MHz and D=2 gives 5 MHz. MDIO D=5 gives 2.5 MHz, 25.6 µs for 64 bits. Old MDIO D=4 gives 3 MHz. Check external turnaround against the new tick. |
| `sbus_rx`, `dmx_rx`, `lin` | S.BUS 100 kbaud (10 ticks/bit) uses D=59. DMX 250 kbaud (8 ticks/bit) uses D=29. LIN 19,200 (16 ticks/bit) uses D=194 for 19,230.77 baud. |
| `onewire`, `dht22`, `ps2_host`, `wiegand` | Change D=49 to 59 for 1 µs ticks. This preserves the 70 µs 1-Wire slot, DHT22 pulse threshold, 161 µs PS/2 inhibit and 25 ms Wiegand timeout. PS/2's external device still supplies its own clock. |
| `nec_ir`, `replay_ir` | NEC consumes a demodulated envelope. D=4218 gives 70.3167 µs/tick and 562.53 µs/unit. Carrier replay alternates the pin every tick. D=788 gives 38,022.81 Hz, and old D=657 gives 45,592.71 Hz. Record and replay with the same tick. |
| `irda_tx`, `irda_tx_min`, `irda_rx` | 16 ticks/bit, three ticks of light. For 9,600/19,200/38,400/57,600 baud use D=390/194/97/64 (9,590.79/19,230.77/38,265.31/57,692.31). At 115,200, D=32 gives 113,636.36 (−1.36%) and D=31 gives 117,187.5 (+1.73%). Both exceed the documented 0.87% tolerance. |
| `dali`, `sent_rx` | DALI D=1561 or 1562, 16 ticks per half-bit, gives 416.53 or 416.80 µs. SENT measures external intervals and calibrates on sync. At D=2 a 3 µs SENT tick is 60 engine ticks at 50 ns resolution. The 768-tick pause at +20% takes 55,296 ticks and fits TIME. |
| `can_tx`, `can_rx`, `can_rx_line` | 25-tick TX and 50-tick raw RX tables for 1 M/500 k/250 k/125 k become 1.2 M/600 k/300 k/150 k at the original dividers. For 1 Mbit/s both loops need retiming (e.g. 30 TX ticks at D=1 and 60 RX clocks at D=0). The line receiver uses BITINC 1092 for 1 Mbit/s and SAMPLE 0xC0. Check its firmware ACK timing separately. |
| `hdlc_tx`, `hdlc_rx`, `prbs_tx`, `bert_rx` | HDLC TX uses 20 ticks/bit, so D=0/4/38/2603 gives 3 M/600 k/76.923 k/1.152 kbit/s respectively. The raw RX envelope of 5 Mbit/s tested at 50 MHz scales to 6 Mbit/s. PRBS and BERT both use 11 ticks/bit, up to 5.45455 Mbit/s at D=0. |
| `dshot`, `ws2812`, `pulse_bits` | DShot's 83-clock bit becomes 1.3833 µs (722.9 kbit/s), with 0/1 highs of 516.7/1033.3 ns. A DShot600 image needs 100 clocks per cell and about 38/75 high. WS2812's 10-tick cell at D=6 or 7 gives 857.14 or 750 kbit/s (D=5 gives 1 Mbit/s). Exact 800 kbit/s needs 75 clocks per cell. `pulse_bits` samples X+3 ticks after the edge, with X and the gap set from measured widths. |
| `usb_ls_tx`, `usb_ls_rx`, `usb_fs_rx` | LS needs 40 core clocks per bit. The three-tick TX at its old D=10 sends at 1.81818 Mbit/s. Closest D=12 gives 1.53846 Mbit/s (+2.56%), outside ±1.5%. Retiming the loop is necessary. LS RX needs a 20-clock midpoint and 40-clock no-edge sample interval (edge delay 18, TIMEOUT 36, in place of 14 and 29). FS line RX needs BITINC 13107 for 12 Mbit/s (5 clocks/bit), SAMPLE 0x80 in the shipped setup. |
| `record`, `replay`, `edges`, `edge_stamp`, `edge_stamp_min`, `edge_stamp_any_min`, `quadrature` | D=0 timestamps are in 16.67 ns units, 16-bit wrap in 1.09227 ms. Six-clock replay spacing is 100 ns, three-clock spacing is 50 ns. Use D=59 for 1 µs recorded ticks. `edges` holds each level X+3 ticks. Twelve clocks per quadrature edge give 5 million edges/s. |
| `vga_sync`, `vga_pixels` | Old D=15/1 gives 30 MHz pixels, 1,600 clocks/line, 37.5 kHz horizontal, 840,000 clocks/frame and 71.4286 Hz vertical. Original was 25 MHz, 31.25 kHz and 59.5238 Hz. Reproducing those periods requires 1,920 clocks/line and 1,008,000/frame; a uniform pixel would need 2.4 clocks. Sync and pixel timing must be designed together. |
| `conductor`, `tone`, `synth`, `edges`, `drums` | D=599 for 10 µs tempo ticks, D=59 for 1 µs pitch, edge and drum ticks, D=119 for a 2 µs voice. A half-period of X+4 ticks then preserves the note tables. Without retuning, A440 becomes 528 Hz, 120 BPM becomes 144 BPM and a nominal 8 kHz drum rate becomes 9.6 kHz. |
| `dac`, `i2s`, `pdm_mic` | DAC D=63 gives 937,500 bit/s (117,187.5 bytes/s); D=76 gives 779,221 bit/s near the original 781,250. Regenerate the stream for the actual bit rate. I²S D=15 gives BCLK 1.875 MHz and 58.59375 kHz stereo (32 bits/frame). For 48 kHz, D=19 gives 46.875 kHz; D=18 gives 49.3421 kHz. PDM's 20-tick period gives 3 or 1.5 MHz at D=0 or 1. |

## Additional firmware and documentation

The independent `stranger/<protocol>/` experiments have their own PASM, host setup, decoder sample rates and `NOTES.md`. Their original judge transcripts are 50 MHz fixtures. The following numbers are what their original settings produce at 60 MHz unless a new D is specified.

| Experiment directory | 60 MHz conversion |
|---|---|
| `example_uart`, `microwire`, `sda2506`, `aud` | UART uses the table above. Microwire 28 clocks/bit gives 2.143 MHz (D=7 gives 1.875 MHz). SDA2506 8 ticks at D=9 gives 750 kbit/s (D=11 restores 625 kbit/s). AUD data nibbles at 3 ticks, D=1, give 10 MHz AUDCK within a burst. |
| `cec`, `dsi`, `sle44xx`, `swim` | Use D=5999 for 100 µs CEC ticks, D=3124 for DSI's 833⅓ µs half-bit, D=59 for 50 kHz SLE44xx. SWIM entry D=299 keeps 5 µs ticks. Its D=5 data clock becomes 10 MHz and each 22-tick bit takes 2.2 µs. |
| `ir_rc6`, `ir_sirc`, `rc_encode`, `morse` | RC6 envelope D=1666 gives T=444.53 µs. SIRC D=1199 keeps a 600 µs unit. RC encode D=5 keeps the 0.8 µs accelerated unit. The test Morse unit of 128 clocks becomes 2.1333 µs. |
| `em4305`, `t55xx`, `flexray`, `lfast` | EM4305 field D=23 and T55xx D=239 preserve 125 kHz. The companion EM4305 encoder feeds symbols. FlexRay's 5-clock TX gives 12 Mbit/s and needs six clocks for 10 Mbit/s; the header CRC calculation is bit based. LFAST D=5 preserves 5 Mbit/s. |
| `maple_bus`, `xy2-100`, `tdm_audio`, `usb_power_delivery`, `seven_segment` | Maple at D=4 takes about 333–417 ns/bit (4–5 ticks). XY2's 24-clock bit gives 2.5 MHz. TDM BCLK becomes 7.5 MHz (17 periods/frame). USB PD's 40 ticks at D=3 give 375 kbit/s; D=4 gives 300 kbit/s. The symbol feeder follows the BMC transmitter. Seven-segment 32/8-clock display/separator holds become 533.3/133.3 ns. |

**Host configurations and rates.** `sw/board/gen_demos.py` and its generated `pemu_demos.py` supply the preassembled images. The Ethernet loader selects the 60 MHz profile for the TT transport. The TT transport also adjusts the UART, I²C, WS2812 and music-box dividers. For the existing VGA and low-speed USB demos select a 50 MHz board clock explicitly. DAC playback takes the core clock and bitstream encoding chosen by the caller. The FPGA bridge has its own UART and communicates its core clock. `sw/pemu/lab.py` takes that clock for UART/I²C/SPI. Other 50 MHz defaults occur in `scenarios*.py`, `periph*.py`, `more/*.py`, `music.py`, `arrange.py`, `band.py`, `dac.py`, `vga.py`, `fpga.py`, `instruments.py`, `xray_cli.py`, `autodetect.py`, `independent.py`, `sigrok*.py`, `realcaptures.py` and `nn/` training/capture tools. Pass the actual sample frequency when converting elapsed clocks to seconds or importing/exporting logic traces. The autonomous decoder selects the five- or six-tick raw Ethernet loop from the measured bit period. Its recorder still requires six ticks between captured edges, so it cannot record every 50 ns transition of full-speed Ethernet.

**Manuals and examples.** The pin resolution and timing examples in `docs/isa.md`, `programming.md`, `info.md`, `fpga.md`, `lab-wiring.md`, `new-protocols.md`, `instruments.md`, `bench-plan.md`, `band.md`, `listen.md` and `media/README.md` use the clock of the described setup or recording. The browser playground, X-ray explorer, MIDI/audio material, media trace generators and scope captures also have that timebase. FPGA bitstreams and the bridge in `fpga/` keep their board-specific clocks.

**Historical results.** `README.md`, `docs/{HANDOVER,ai-usage,engineering-log,extras,judges,v5-plan,v5-stage-designs,v5-layout-notes,verification,writeup,writeup-v4}.md`, `docs/drafts/{submission-answers,video-script,writeup-v5-outline}.md`, and the generated site/figures describe earlier frequencies, instruction counts, performance and physical timing. In particular the 485 clocks, 9.70 µs, 5-clock CRC cadence and 10 ns formal monitor refer to the 50 MHz binary. The proofs in `formal/prog/`, the `sealed/{kit,kit1b}/{API.md,spec/isa.md,spec/programming.md}` snapshots, `stranger/{PREDICTION,PREDICTION2,RECEIVE-PLAN,SWEEP}.md`, and `sw/pemu/nn/{R6_DATA,R7_DATA,ROUND3,ROUND4}.md` describe their original experiment. The checked-in `info.yaml` clock metadata and FPGA clock constraints describe the original 50 MHz target. A count of C core clocks takes C/60 µs on this board. Setup/hold slack, jitter distributions, trained data and measured FPGA/ASIC limits require their own measurements at the new clock.
