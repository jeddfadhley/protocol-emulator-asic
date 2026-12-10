# Chronium

Chronium is one chip that speaks many hardware protocols. Each protocol is a short program, so a new protocol costs a new program, not a new chip.

Most protocols are defined by their timing. Ordinary firmware tests each bit and branches, so the data moves the edges. In Chronium the program fixes the instants at which a pin can change. The data only chooses whether it does.

*Clock-correct. The data can't move an edge.*

- **It runs protocols nobody planned for.** Fresh AI agents each wrote a transmitter blind, one for each of sigrok's 68 logic-level decoders. The decoders accepted 67.
- **The timing is proved, then measured.** A proof on the whole chip's design backs the timing claim. On an FPGA board, the measured spread was one clock wide.
- **Real devices answered.** On the same board, an audio codec, an I²C target and a network stack each answered Chronium.

The timing guarantee has a condition. The program's branches and waits must not depend on the data. A tool in the assembler checks each program, and it passes 18 of the 48 shipped programs that drive pins. The blind tests were transmit only, judged in simulation. There is no silicon yet. [Limits](#limits)

A Tiny Tapeout chip (IHP 130 nm, 8 × 4 tiles) with no UART, SPI or Ethernet block (the receivers share a line decoder for NRZI, Manchester and bit unstuffing): three small engines switch and sample pins on counted ticks, each from its own 512-word program SRAM, and a host loads programs and data over SPI. The RTL is that of lock commit `05ab685`.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](docs/figures/v5-block-diagram.svg)

[Write-up](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html) · [Check it yourself](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html#check-it-yourself) · [Verification](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html) · [Results](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Demos](https://jeddfadhley.github.io/protocol-emulator-asic/demos.html) · [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html) · [Reference](https://jeddfadhley.github.io/protocol-emulator-asic/reference.html)

## Pin timing is fixed by the program

Every instruction takes exactly 1 + delay ticks, plus any ticks spent waiting (a host write into an engine's program memory adds one clock); a proof checks one engine's RTL against a spec written from the manual, tick by tick ([ISA conformance](formal/isa.sh)). A separate proof by induction on the chip's top level (SPI slave, memories, MAC and line decoders cut to free inputs), at the pads and to the half clock (10 ns at 50 MHz), shows that data cannot add a pin-change instant, for runs of any length, under Theorem P's assumption that every value a branch or wait reads is equal in both copies; 48 deliberately broken versions must each fail (in a reduced harness: one step per clock, engines 1 and 2 off, no host reads). So, for programs that meet the condition above, the instants at which a program can change a pin can be worked out from its listing before it runs; the data only chooses which of those changes happen. [Proof and its limits](docs/verification-details.md#at-the-pads-on-the-whole-chip-formalni_padsh)

Of the 48 shipped pin-writing configurations, 18 qualify for the all-data guarantee and 30 are flagged by the timing tool ([table](docs/timing-table.md)). That split comes from the tool, not from the proof, and only `uart_tx` is proved end to end. UART transmit, the SPI controller and `ws2812` qualify; `ws2812` sends every bit in 11 ticks and meets the WS2812B V5 limits ([spec audit](docs/spec-audit.md)). `ws2812_bridge` is flagged: its 1 bit is one tick longer than its 0. The flagged required protocols, and why; for JTAG and SWD the host's command chooses read or write and the cycle count, and the gaps between commands are whole bits:

| Protocol | Why the tool flags it |
|---|---|
| I²C (`i2c_master`) | START and STOP flags in each host word decide which bus condition is written next; `i2c_stream`, which takes the transfer as fixed-rate bus symbols planned by the host, qualifies |
| USB (`usb_ls_tx`) | packet length is data: bit stuffing makes it depend on the bytes, and the end-of-packet marker ends the loop |
| Ethernet (`eth_tx_fcs`) | the frame length comes in the host's word, so where the frame ends is data |
| CAN (`can_tx`) | the transmitter reads the bus back for arbitration and ACK and stops driving when it loses, as CAN requires |
| JTAG (`jtag`) | the firmware takes the cycle count (1 to 64) from the host's command word, so where a scan ends is data |
| SWD (`swd`) | the firmware's command word sets each phase's bit count and direction (read or write) |

## Required protocols

| Protocol | Program (instructions) | What runs | Limit |
|---|---|---|---|
| UART | [`uart_tx`](sw/programs/uart_tx.pasm) 6, [`uart_rx`](sw/programs/uart_rx.pasm) 11 | transmit, receive (also MIDI) | |
| SPI | [`spi_master`](sw/programs/spi_master.pasm) 4, [`spi_device`](sw/programs/spi_device.pasm) 19, [`spi_fast`](sw/programs/spi_fast.pasm) 2 | controller and device; 25 MHz SCK from the RAM by DMA | |
| I2C | [`i2c_master`](sw/programs/i2c_master.pasm) 27, [`i2c_stream`](sw/programs/i2c_stream.pasm) 10, [`smbus_pec`](sw/programs/smbus_pec.pasm) 32 | controller with clock stretching and timeout; a fixed-rate stream mode whose timing no data can move; SMBus PEC on chip | |
| USB | [`usb_ls_tx`](sw/programs/usb_ls_tx.pasm) 8, [`usb_ls_rx`](sw/programs/usb_ls_rx.pasm) 10, [`usb_fs_rx`](sw/programs/usb_fs_rx.pasm) 36 | low speed transmit and sniff; full speed receive | USB device: enumerates as a vendor device and as a keyboard in simulation (model and RTL); not yet on real hardware ([`usb_ls_dev`](sw/programs/usb_ls_dev.pasm) 346, [`usb_ls_hid`](sw/programs/usb_ls_hid.pasm) 363) |
| Ethernet 10BASE-T | [`eth_tx_fcs`](sw/programs/eth_tx_fcs.pasm) 31, [`eth_rx_line`](sw/programs/eth_rx_line.pasm) 31 | transmit and receive, CRC-32 frame check made and checked on chip | half duplex; frames limited by RAM and host link |

27 protocols in all, as 72 programs (one `.pasm` file each: 68 plus four shorter variants found by a superoptimiser) in 73 configurations (a program with its engine settings; the timing counts are in configurations, and 48 of the 73 write pins), from 2 to 64 instructions, including CAN, 1-Wire, SWD, JTAG, LIN, DMX512 and WS2812, plus a USB low-speed device (346 instructions) and a USB HID keyboard (363). [Every program](docs/new-protocols.md)

## Claims, evidence, rerun

| Claim | Evidence | Rerun |
|---|---|---|
| Layout passes the Tiny Tapeout flow | GDS, precheck, DRC, LVS, antenna clean; passes the template STA at 66 MHz (generic I/O constraints, one RC corner), setup +0.617 ns slow; zero-delay gate level 181 of 184 (3 skipped). [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) · [Sign-off table](docs/v5-layout-notes.md#lock-layout-sign-off) | `gds` workflow |
| The routed netlist runs the chip tests with timing | Cell delays from the sign-off SDF, 50 MHz: 178 of 178 tests pass at the slow, typical and fast corners; at 66 MHz, 181 of 181 at all three (a later test list, with three more tests). The SRAM macros are untimed, and there are no wire (interconnect) delays and no setup/hold checks, so a pass shows the logic is right with cell delays, not that the layout meets a clock speed. [48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) · [48442610619](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619) (66 MHz) | `gl-timed` workflow |
| The routed netlist equals the RTL | Sequential equivalence, 2,813 comparison points (registers matched, SRAMs as black boxes); a planted fault caught. [48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) | `gates-eq` workflow |
| Data cannot add a pin-change instant | Inductive proof on the whole-chip RTL at the pads, assuming every decision input is equal in both copies; 48 of 48 broken versions fail. [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) | `./reproduce.sh --only pads -j4` |
| One engine does what the manual says | ISA conformance, from any reachable state; 15 of 15 planted mutations caught (9 in the spec, 6 in a copy of the RTL). [48385506852](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) (the `formal-pads` workflow name, run on branch `formal-isa-ci`, same `src/`) · [Scope](docs/verification.md#1-verification-matrix) | `formal/isa.sh` |
| RTL and reference model agree | Lockstep co-simulation every clock: 150 random programs x 3,000 clocks in every CI run, 20 million random clocks in the long run. [48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) | `cd test && make TB=core` |
| Firmware works on the whole chip through the real SPI pins | 183 of 184 chip tests pass (1 optional, skipped) against separately written device models. [48342849103](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849103) | `./reproduce.sh --only chip -j4` |
| The tests catch bugs nobody planted | Yosys `mutate`, 300 mutants: 271 killed in the pre-declared run on an earlier commit ([47550608043](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043)), 282 on the lock commit ([48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)). Of the 18 survivors, 12 proved and 3 argued equivalent, 3 test gaps now covered. [Table](docs/verification.md#4a-the-tool-chosen-mutants-that-survived) | `test/mutate_auto.py` |
| Protocols not chosen by us run from the documentation | **67 of 68**: sigrok logic-level decoders accept a transmitter written blind by a fresh AI agent: 60 of 68 at the first attempt, 67 with retries; the 68th passed in a labelled follow-up (ir_irmp, after a rig fix). Transmitters only, judged in simulation; the agents could read the decoder source. The 68 are 61 protocols and 7 measurement decoders. On the RTL through SPI, 65 of 68 decode and the RTL equals the model on every clock ([48439202059](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059)). sigrok-cli: [48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) (the 60), [48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499) (Round 4). [Every round](docs/verification.md#blind-tests-rounds-and-counts) · [Rules](stranger/README.md) | `python3 test/stranger_rtl.py test2` |

## Clock

Run Chronium at **50 MHz**. The competition FAQ ("What clock frequency should I target?") says "Tiny Tapeout has confirmed 60 MHz is OK" ([FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/)). Our own timing constraints pass at 50 MHz (worst setup slack +1.399 ns over every corner, pad delay and duty cycle); at 66 MHz they pass with 4 ns pad delays and miss by up to 0.8 ns with 5 ns pads (falling-edge-to-pad paths). At 60 MHz, which Tiny Tapeout confirmed is OK for the demo board, they pass with 5 ns pads at a 50% duty cycle (+0.733 ns) and miss by 0.10 ns only if the clock is high for 55% of the period. Gate-level simulation passes at 50 MHz and at 66 MHz on all three corners with cell delays from the sign-off SDF, SRAM macros untimed, no wire (interconnect) delays, no setup/hold checks: it shows the logic is right with cell delays, not that the layout meets a clock speed; speed rests on the static timing above. The layout passes the template STA at 66 MHz (generic I/O constraints, one RC corner), setup +0.617 ns slow. Inputs: hold slack is negative (-1.37 ns slow) if an input may change right at the clock edge; every `ui_in`/`uio_in` pin enters a two-flop synchroniser, so this only moves a change by one clock; `rst_n` is not synchronised ([sign-off checks](docs/signoff-extra.md#what-the-negative-input-hold-means), [48443093657](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657)). Firmware and docs assume 50 MHz. Power, estimated by the flow without activity at 66 MHz: 17.9 mW typical, 22.3 mW at the fast corner; about 13 mW at 50 MHz from gate-level activity ([power](docs/power.md)). IR drop with 26 voltage sources per net at the strap tops: worst 10.9 mV (1.01%) at 1.08 V with the Ethernet loopback workload, 9.6 mV without it.

## First five minutes

1. In the browser, no install: the [playground's UART example](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#uart).
2. On a laptop with Python 3 only: `cd sw && python3 -m pemu.asm programs/uart_tx.pasm` prints the 6 program words; `python3 hello_uart.py` runs them on the cycle-exact model and decodes `Hi` from `uo_out[4]` ([sw/hello_uart.py](sw/hello_uart.py)).
3. On the Tiny Tapeout demo board: [docs/tt-demoboard.md](docs/tt-demoboard.md), then `import chronium; chronium.hello()`.

## Reproduce

From a fresh clone (macOS or Ubuntu 24.04), or in a [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1):

```bash
python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt && ./reproduce.sh -j4
```

The quick run takes 30–45 minutes on four cores. Native tools, `--full`, `--pads` and single checks: [test/README.md](test/README.md#running-the-checks-locally). Pins and electrical use: [datasheet](docs/info.md). Manual: [docs/isa.md](docs/isa.md).

## Limits

- No silicon. The same RTL runs on a Basys 3 FPGA board. An XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (cause not found) leave that witness a FAIL. An SGTL5000 audio codec and an RP2040's I²C block have answered over I²C; no SPI or USB device has answered yet.
- The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits do not depend on the data. Which shipped programs qualify comes from the tested, unproved timing tool (18 of the 48 pin-writing configurations), and only uart_tx is proved end to end.
- The blind tests were transmitters judged in simulation; the agents could read the decoder source.
- Through SPI a register write takes about 220 clocks, so FlexRay and LFAST cannot be fed fast enough.

[All limits](docs/verification.md#4-known-limits) · [AI usage](docs/ai-usage.md) · License: Apache 2.0.
