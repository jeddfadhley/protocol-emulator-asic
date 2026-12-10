[![gds](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/gds.yaml/badge.svg?branch=main)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) [![test](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/test.yaml/badge.svg?branch=main)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849103) [![formal-pads](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/formal-pads.yaml/badge.svg?branch=main)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) [![lockstep-long](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/lockstep-long.yaml/badge.svg?branch=main)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550)

# Chronium

**Clock-correct.** The data can't move an edge.
*For programs that don't branch or wait on data. A checker tells you which ones.*

Chronium runs hardware protocols as firmware. The program fixes the instants at which a pin can change; the data only chooses whether it does. This holds for programs whose branches and waits do not depend on the data. A timing tool flags programs that fail this; it is tested, not proved.

A Tiny Tapeout chip (IHP 130 nm, 8 × 4 tiles) with no UART, SPI or Ethernet block: three small engines switch and sample pins on counted ticks, each from its own 512-word program SRAM, and a host loads programs and data over SPI. The RTL is that of lock commit `05ab685`.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](docs/figures/v5-block-diagram.svg)

[Write-up](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html) · [Check it yourself](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html#check-it-yourself) · [Verification](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html) · [Results](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Demos](https://jeddfadhley.github.io/protocol-emulator-asic/demos.html) · [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html) · [Reference](https://jeddfadhley.github.io/protocol-emulator-asic/reference.html)

## Pin timing is fixed by the program

Every instruction takes exactly 1 + delay ticks, plus any ticks spent waiting (a host write into an engine's program memory adds one clock); a proof checks one engine's RTL against a spec written from the manual, tick by tick ([ISA conformance](formal/isa.sh)). A separate proof by induction on the chip's top level (SPI slave, memories, MAC and line decoders cut to free inputs), at the pads and to the half clock (10 ns at 50 MHz), shows that data cannot add a pin-change instant, for runs of any length; 48 deliberately broken versions must each fail (in a reduced harness: one step per clock, engines 1 and 2 off, no host reads). So, for programs that meet the condition above, the instants at which a program can change a pin can be worked out from its listing before it runs; the data only chooses which of those changes happen. [Proof and its limits](docs/verification-details.md#at-the-pads-on-the-whole-chip-formalni_padsh)

Of the 47 shipped pin-writing configurations, 18 qualify for the all-data guarantee and 29 are flagged by the timing tool ([table](docs/timing-table.md)). That split comes from the tested, unproved tool, not from the proof: two of the 18 (`ws2812`, `ws2812_bridge`) branch on a data bit along equal-length arms, which the proof does not cover, and only `uart_tx` is proved end to end. UART transmit and the SPI controller qualify. The flagged required protocols, each for a reason the protocol itself imposes:

| Protocol | Why the tool flags it |
|---|---|
| I²C (`i2c_master`) | START and STOP flags in each host word decide which bus condition is written next |
| USB (`usb_ls_tx`) | packet length is data: bit stuffing makes it depend on the bytes, and the end-of-packet marker ends the loop |
| Ethernet (`eth_tx_fcs`) | the frame length comes in the host's word, so where the frame ends is data |
| CAN (`can_tx`) | the transmitter reads the bus back for arbitration and ACK and stops driving when it loses, as CAN requires |
| JTAG (`jtag`) | the cycle count (1 to 64) is in the command word, so where a scan ends is data |
| SWD (`swd`) | the command word sets each phase's bit count and direction (read or write) |

## Required protocols

| Protocol | Program (instructions) | What runs | Limit |
|---|---|---|---|
| UART | [`uart_tx`](sw/programs/uart_tx.pasm) 6, [`uart_rx`](sw/programs/uart_rx.pasm) 11 | transmit, receive (also MIDI) | |
| SPI | [`spi_master`](sw/programs/spi_master.pasm) 4, [`spi_device`](sw/programs/spi_device.pasm) 19, [`spi_fast`](sw/programs/spi_fast.pasm) 2 | controller and device; 25 MHz SCK from the RAM by DMA | |
| I2C | [`i2c_master`](sw/programs/i2c_master.pasm) 27, [`smbus_pec`](sw/programs/smbus_pec.pasm) 32 | controller with clock stretching and timeout; SMBus PEC on chip | |
| USB | [`usb_ls_tx`](sw/programs/usb_ls_tx.pasm) 8, [`usb_ls_rx`](sw/programs/usb_ls_rx.pasm) 10, [`usb_fs_rx`](sw/programs/usb_fs_rx.pasm) 36 | low speed transmit and sniff; full speed receive | USB device: enumerates as a vendor device and as a keyboard in simulation (model and RTL); not yet on real hardware ([`usb_ls_dev`](sw/programs/usb_ls_dev.pasm) 346, [`usb_ls_hid`](sw/programs/usb_ls_hid.pasm) 363) |
| Ethernet 10BASE-T | [`eth_tx_fcs`](sw/programs/eth_tx_fcs.pasm) 31, [`eth_rx_line`](sw/programs/eth_rx_line.pasm) 31 | transmit and receive, CRC-32 frame check made and checked on chip | half duplex; frames limited by RAM and host link |

27 protocols in all, from 2 to 64 instructions, including CAN, 1-Wire, SWD, JTAG, LIN, DMX512 and WS2812, plus a USB low-speed device (346 instructions) and a USB HID keyboard (363). [Every program](docs/new-protocols.md)

## Claims, evidence, rerun

| Claim | Evidence | Rerun |
|---|---|---|
| Layout passes the Tiny Tapeout flow; static timing at 66 MHz | Static timing only. 4 ns input and output delay (the template's value at 50 MHz, kept at 66 MHz by a project setting, [src/config.json:35](src/config.json)) and a 6 fF load; there is no project SDC. Setup +0.617 ns slow (1.08 V, 125 °C), +1.80 typical, +2.27 fast; hold +0.110 ns (register to register, fast corner); half-cycle paths (launched on the falling clock edge) get half a period: worst internal one +0.759 ns slow (SPI clock synchroniser to the packet RAM's write enable), worst pad path +0.975 ns, both assuming a 50% duty cycle; no simulation ran above 50 MHz; DRC, LVS, antenna 0. On the lock commit: GDS, precheck and zero-delay gate level (181 of 184 tests, 3 skipped) in [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016); the same GDS as the first sign-off run, apart from timestamps. | `gds` workflow |
| The routed netlist runs the chip tests with cell delays from the sign-off SDF; wire delays, setup/hold checks and SRAM timing not included | Timed (SDF) gate-level simulation at 50 MHz (20 ns clock): 178 of 178 tests pass at the slow, typical and fast corners (the three long bit-error-rate tests are left out). [48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) | `gl-timed` workflow |
| The routed netlist equals the RTL | Sequential equivalence, 2,813 comparison points, a planted fault caught. [48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) | `gates-eq` workflow |
| Data cannot add a pin-change instant | Inductive proof on the whole-chip RTL at the pads; 48 of 48 broken versions fail. [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) | `./reproduce.sh --only pads -j4` |
| One engine does what the manual says | ISA conformance: One engine's RTL matches a spec written from docs/isa.md, tick by tick from any reachable state, for any instruction word; excluded: clocks where the host or DMA touches that engine, when ticks happen, and pe_core arbitration, packet RAM, DMA and MAC. all 15 planted mutations caught. [48385506852](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) (the `formal-pads` workflow name, run on branch `formal-isa-ci`, same `src/`) | `formal/isa.sh` |
| RTL and reference model agree | Lockstep co-simulation every clock: 150 random programs x 3,000 clocks in every CI run, 20 million random clocks in the long run. [48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) | `cd test && make TB=core` |
| Firmware works on the whole chip through the real SPI pins | 183 of 184 chip tests pass (1 optional, skipped) against separately written device models. [48342849103](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849103) | `./reproduce.sh --only chip -j4` |
| The tests catch bugs nobody planted | A Yosys `mutate` campaign of 300 sampled mutants: 271 of 300 killed in the pre-declared run ([47550608043](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043)); 282 of 300 on the lock commit, after 5 tests were written against the first survivors ([48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)). The 18 survivors were examined after the score was fixed: 15 equivalent, 3 test gaps now covered by new tests. · [Table](docs/verification.md#4a-the-tool-chosen-mutants-that-survived) | `test/mutate_auto.py` |
| Protocols not chosen by us run from the documentation | **67 of 68**: sigrok logic-level decoders accept a transmitter written blind by a fresh AI agent; the 68th passed in a labelled follow-up (ir_irmp, after a rig fix). Counted under the rules fixed before Round 3: 60 by the end of Round 3 (tests 1 and 2, the sweep and Round 3, each at its first attempt; draw 1's nine were written for the earlier v4 manual and pass unchanged on this chip's model) and 7 in Round 4 (second attempts by fresh agents: five after an access breach, two after a harness fault or a failed first attempt). Two counted passes use host help (morse, usb_power_delivery). Judged by sigrok on the reference model, transmitters only. Tallies as published: 60 strict and 65 raw after Round 3 ([results](stranger/ROUND3-RESULTS.md)); Round 4, 7 of 8 ([48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499)); ir_irmp's follow-up is reported separately ([48418378555](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418378555)). The 68 are 61 protocols and 7 measurement decoders; 43 of the protocols and all 7 measurement decoders were new to the chip. The transmitters were written by fresh AI agents; not a hidden test ([access rules](stranger/README.md)); the sweep's attempts were committed after its seed ([SWEEP-RESULTS.md](stranger/SWEEP-RESULTS.md)). Every counted trace also decodes the same in `sigrok-cli` ([48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842)). On the RTL through SPI, the 60 counted through Round 3: 57 of 60 decode ([48399534695](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48399534695)); FlexRay and LFAST need data faster than SPI supplies, and dcf77 misses its first minute marker. Round 4's seven have not been rerun on the RTL. The private container replays pre-registered for Rounds 3 and 4 have not run. [Every round](docs/verification.md#blind-tests-rounds-and-counts) | `python3 test/stranger_rtl.py test2` |

## Clock

Run Chronium at **50 MHz**. The competition FAQ ("What clock frequency should I target?") says "Tiny Tapeout has confirmed 60 MHz is OK" ([FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/)). The layout is signed off at 66 MHz (setup slack +0.617 ns at the slow corner, [src/config.json](src/config.json)) by static timing analysis only, under the template's I/O constraints (4 ns input and output delay, 6 fF output load; no project SDC). Half-cycle paths, launched on the falling clock edge, get half a period: the worst internal one is +0.759 ns and the worst pad path +0.975 ns at the slow corner, both assuming a 50% duty cycle. Timed gate-level simulation ran at 50 MHz only. Firmware and docs assume 50 MHz.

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

- No silicon. The same RTL runs on a Basys 3 FPGA board. An XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (cause not found) leave that witness a FAIL. No I²C, SPI or USB device has answered yet.
- The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits do not depend on the data. Which shipped programs qualify comes from the tested, unproved timing tool (18 of the 47 pin-writing configurations); two of those 18 (ws2812, ws2812_bridge) branch on data with equal-length arms, outside the proof, and only uart_tx is proved end to end.
- The blind tests were transmitters judged in simulation; the agents could read the decoder source.
- Through SPI a register write takes about 220 clocks, so FlexRay and LFAST cannot be fed fast enough.

[All limits](docs/verification.md#4-known-limits) · [AI usage](docs/ai-usage.md) · License: Apache 2.0.
