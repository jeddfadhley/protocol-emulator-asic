# Chronium

Chronium is one chip that speaks many hardware protocols. Each protocol is a short program, so a new protocol costs a new program, not a new chip.

Most protocols are defined by their timing. The other end reads the wire at set moments. Ordinary firmware can take longer to send a 1 than a 0, so edges drift and the other end reads a wrong bit. In Chronium the program fixes when a pin can change. The data only chooses whether it does.

*Clock-correct. The data can't move an edge.*

<!-- scorecard:start -->
<!-- scorecard: generated from docs/site/sitenums.py SCORECARD by tools/check_numbers.py --write; do not edit -->
| | Result | Basis |
|---|---|---|
| **65 of 68** | Round 5, closed book. Fresh AI agents, working from a one-page task sheet and the manual, wrote transmitters for all 68 sigrok logic decoders. 65 passed every judge. | Model, sigrok and RTL judges, public random seed, no host help. Three passed the RTL judge only on a rerun after a harness fault. Judging ran 3 days late. Every session was Claude Opus. Predicted 50 beforehand. [Evidence](stranger/ROUND5-RESULTS.md) |
| **67 of 68** | Earlier rounds, open book. Across five earlier rounds, 67 of sigrok's 68 logic-level decoders accepted a transmitter. Those agents could read the decoder source. | Five rounds, on the Python model. 18 already had a program. 60 passed first time, 7 on a second attempt. New decoders: 49 of 50, 46 of 50 on the RTL. The 68th needed a rig fix and is uncounted. [Evidence](docs/verification.md#blind-tests-rounds-and-counts) |
| **72 programs** | Programs shipped. The firmware covers 27 protocols. Each protocol is a program, not a circuit. | Files in sw/programs: 68 full programs and 4 shortened variants. 48 of them drive pins. [Evidence](docs/new-protocols.md#every-program-with-its-size) |
| **9 of 9** | Real devices. On an FPGA, not the chip, Chronium exchanged data with real devices in all nine competition protocols. PS/2 remains a FAIL. | PS/2's first counted run failed; its pass came on a partly allowed rerun. JTAG passed after a host-tool change. Ethernet's peer ran our firmware over logic wires. The host did CAN CRC, stuffing, USB descriptors and Ethernet framing. [Evidence](docs/lab-2026-12-14.md) |
| **17 of 48** | Timing guarantee. Of 48 programs that drive pins, 17 carry the guarantee, each with its own proof. One whole-chip proof covers every rule-following program. | A solver proves the pad rule and 17 of 17 programs, 8 in a declared follow-up. The whole-chip proof excludes pin loop-back; 43 of 43 broken versions fail. 67 of 77 accepted programs are certified, all 23 under sw/ included. [Evidence](README.md#pin-timing-is-fixed-by-the-program) |
<!-- scorecard slots, filled only when merged: board-all -->
<!-- scorecard:end -->

- **It runs protocols we never wrote.** The chip had no program for 50 of sigrok's 68 logic-level decoders. Fresh AI agents wrote a transmitter for each. On the Python model the decoders accepted 49, counting second attempts, and 46 of those also decode on the RTL. The agents could read the decoder source. The chip already had a program for the other 18. Fresh agents rewrote those too, and all 18 passed, which makes 67 of 68. A later round, [Round 5](stranger/ROUND5-RESULTS.md), gave all 68 to fresh agents: 65 of 68 passed every judge.
- **The timing rule is proved, then measured.** A proof on the whole chip's RTL shows that data cannot add a pin-change instant when a program's branches and waits ignore the data. A tool finds that 17 of the 48 shipped programs that drive pins meet that condition, and a solver proves each of the 17. On an FPGA board, the `reflex` program's response stayed in a band one clock wide.
- **Other devices answered.** On the same board, an SGTL5000 audio codec answered over I²C. An RP2040 running our own script answered as an I²C target. Another, running our firmware with the lwIP network stack, answered pings over two logic wires. A Mac took the board as a [USB keyboard](test/board/2026-12-10-usb-keyboard-mac-session/README.md).

The timing guarantee has a condition. The program's branches and waits must not depend on the data. Some protocols need the data to change the timing, so a tool in the assembler checks each program. It passes 17 of the 48 shipped programs that drive pins. The blind receive round was judged in simulation only, on the model and the RTL. There is no silicon yet. [Limits](#limits)

Chronium targets IHP's 130 nm process and fills 8 × 4 tiles of a Tiny Tapeout chip. It has no protocol peripherals, such as a UART or an Ethernet block. Its one fixed interface is the SPI port the host uses ([`src/pe_spi.v`](src/pe_spi.v)). Three small engines switch and sample pins on counted ticks. Each runs from its own 512-word program memory, and a host loads programs and data over SPI. Each engine has its own line decoder for NRZI, Manchester and bit unstuffing. The RTL is that of lock commit `05ab685`.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](docs/figures/v5-block-diagram.svg)

[Write-up](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html) · [Check it yourself](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html#check-it-yourself) · [Verification](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html) · [Results](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Demos](https://jeddfadhley.github.io/protocol-emulator-asic/demos.html) · [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html) · [Reference](https://jeddfadhley.github.io/protocol-emulator-asic/reference.html)

## Pin timing is fixed by the program

Every instruction takes exactly 1 + delay ticks, plus any ticks spent waiting. A proof checks one engine's RTL against a spec written from the manual, tick by tick ([ISA conformance](formal/isa.sh)).

A second proof covers the whole chip at the pads. It shows that data cannot add a pin-change instant, for runs of any length. Its condition is that every value a branch or wait reads is equal in both copies of the chip. So for programs that meet the condition, the listing tells you when a pin can change before the program runs. The data only chooses which of those changes happen. [Proof and its limits](docs/verification-details.md#at-the-pads-on-the-whole-chip-formalni_padsh)

Three details of that proof:

- A host write into an engine's program memory can add one clock.
- The proof cuts the SPI slave, the memories, the MAC and the line decoders to free inputs. It resolves time to the half clock, 10 ns at 50 MHz.
- 48 deliberately broken versions of the proof must each fail. They run in a reduced harness, with one step per clock, engines 1 and 2 off and no host reads. The one-engine proof that `./reproduce.sh --only ni` runs has 17 negative checks of its own: 13 weakened proofs and 4 RTL mutants.

Of the 48 shipped programs that drive pins, 17 qualify for the all-data guarantee and 31 are flagged by the timing tool ([table](docs/timing-table.md)). That split comes from the tool, not from the proof. A separate [end-to-end proof run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079) (commit `6ad9b957`) proved 9 of the 17 qualifying programs and left 8 inconclusive. A [declared follow-up](docs/ni-all2-results.md) ([run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49629359931)) proved those 8 with added helper invariants that are themselves proved, so all 17 are proved end to end. A declared run on the model gave each of the 73 configurations a checked timing class, tested and not proved. It found no data-dependent movement in the 17 on the code it reached, and it did not drive 6 of the 73 far enough to judge, one of the 17 among them ([record](sw/tests/TIMING-ALL72-RESULTS.md)).

UART transmit, the SPI controller and `ws2812` qualify. `ws2812` sends every bit in 11 ticks and meets the WS2812B V5 limits ([spec audit](docs/spec-audit.md)). `ws2812_bridge` is flagged, because its 1 bit is one tick longer than its 0. The tool flags these required protocols:

| Protocol | Why the tool flags it |
|---|---|
| I²C (`i2c_master`, `i2c_stream`) | START and STOP flags in each host word decide which bus condition is written next. `i2c_stream` plays fixed-rate symbols but drives SCL from the data and then waits for SCL, so the bus's rise time can move later edges |
| USB (`usb_ls_tx`) | packet length is data: bit stuffing makes it depend on the bytes, and the end-of-packet marker ends the loop |
| Ethernet (`eth_tx_fcs`) | the frame length comes in the host's word, so where the frame ends is data |
| CAN (`can_tx`) | the transmitter reads the bus back for arbitration and ACK and stops driving when it loses, as CAN requires |
| JTAG (`jtag`) | the firmware takes the cycle count (1 to 64) from the host's command word, so where a scan ends is data |
| SWD (`swd`) | the firmware's command word sets each phase's bit count and direction (read or write) |

For JTAG and SWD, the gaps between commands are whole bits.

## Required protocols

| Protocol | Program (instructions) | What runs | Limit |
|---|---|---|---|
| UART | [`uart_tx`](sw/programs/uart_tx.pasm) 6, [`uart_rx`](sw/programs/uart_rx.pasm) 11 | transmit, receive (also MIDI) | |
| SPI | [`spi_master`](sw/programs/spi_master.pasm) 4, [`spi_device`](sw/programs/spi_device.pasm) 19, [`spi_fast`](sw/programs/spi_fast.pasm) 2 | controller and device; 25 MHz SCK from the RAM by DMA | |
| I2C | [`i2c_master`](sw/programs/i2c_master.pasm) 27, [`i2c_stream`](sw/programs/i2c_stream.pasm) 10, [`smbus_pec`](sw/programs/smbus_pec.pasm) 32 | controller with clock stretching and timeout; a fixed-rate stream mode; SMBus PEC on chip | |
| USB | [`usb_ls_tx`](sw/programs/usb_ls_tx.pasm) 8, [`usb_ls_rx`](sw/programs/usb_ls_rx.pasm) 10, [`usb_fs_rx`](sw/programs/usb_fs_rx.pasm) 36 | low speed transmit and sniff; full speed receive | USB device: enumerates as a vendor device and as a keyboard in simulation (model and RTL); from the FPGA board, the keyboard has typed text to a Mac ([`usb_ls_dev`](sw/programs/usb_ls_dev.pasm) 346, [`usb_ls_hid`](sw/programs/usb_ls_hid.pasm) 363) |
| Ethernet 10BASE-T | [`eth_tx_fcs`](sw/programs/eth_tx_fcs.pasm) 31, [`eth_rx_line`](sw/programs/eth_rx_line.pasm) 31 | transmit and receive, CRC-32 frame check made and checked on chip | half duplex; frames limited by RAM and host link |
| JTAG | [`jtag`](sw/programs/jtag.pasm) 7 | probe; the host's command word sets each scan | |
| SWD | [`swd`](sw/programs/swd.pasm) 13 | host: line reset, IDCODE, memory read and write | |
| PS/2 | [`ps2_host`](sw/programs/ps2_host.pasm) 29 | keyboard host, both directions | |
| CAN | [`can_tx`](sw/programs/can_tx.pasm) 21, [`can_rx`](sw/programs/can_rx.pasm) 64, [`can_rx_line`](sw/programs/can_rx_line.pasm) 45 | CAN 2.0A transmit with arbitration; receive with acknowledge | |

All nine have exchanged data with another device on the FPGA board, some after reruns and some with our own firmware on the peer. PS/2's result of record is a FAIL; it passed on a rerun that met the rerun rule only in part. From 9 to 14 December the board made 34 runs of record against real devices, 18 PASS and 16 FAIL; 26 of them were on 14 December (13 PASS, 13 FAIL), with 41 more off-record diagnostic runs that are not results ([definitions and index](test/board/2026-12-14-lab/README.md)). The [bench page](https://jeddfadhley.github.io/protocol-emulator-asic/bench.html) gives each one's peer, rate and result, with FAILs and reruns.

27 protocols in all, as 72 programs in 73 configurations, from 2 to 64 instructions. They include CAN, 1-Wire, SWD, JTAG, LIN, DMX512 and WS2812. Two larger programs are a USB low-speed device (346 instructions) and a USB HID keyboard (363). [Every program](docs/new-protocols.md)

A program is one `.pasm` file. There are 68, plus four shorter variants found by a superoptimiser. A configuration is a program with its engine settings. The timing counts are in configurations, and 48 of the 73 write pins.

## Claims, evidence, rerun

| Claim | Evidence | Rerun |
|---|---|---|
| Layout passes the Tiny Tapeout flow | GDS, precheck, DRC, LVS, antenna clean; passes the template STA at 66 MHz (generic I/O constraints, one RC corner), setup +0.617 ns slow; zero-delay gate level 181 of 184 (3 skipped). [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) · [Sign-off table](docs/v5-layout-notes.md#lock-layout-sign-off) | `gds` workflow |
| The routed netlist runs the chip tests with cell delays | Cell delays from the sign-off SDF, 50 MHz: 178 of 178 tests pass at the slow, typical and fast corners; at 60 MHz and at 66 MHz, 181 of 181 at all three (a later test list, with three more tests). Those three-corner runs have no wire (interconnect) delays and no setup/hold checks. One further run, at 50 MHz and the typical corner only, added the SDF's wire delays and setup/hold checks: 181 of 181 pass ([48674232422](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422)). The SRAM macros are untimed in every run. A pass shows the logic is right with those delays, not that the layout meets a clock speed. [48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) · [48647611197](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48647611197) (60 MHz) · [48442610619](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619) (66 MHz) | `gl-timed` workflow |
| The routed netlist equals the RTL | Sequential equivalence, 2,813 comparison points (registers matched, SRAMs as black boxes); a planted fault caught. [48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) | `gates-eq` workflow |
| Data cannot add a pin-change instant | Inductive proof on the whole-chip RTL at the pads, assuming every decision input is equal in both copies; 48 of 48 broken versions fail (the one-engine check `--only ni` has 17 of its own). [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) | `./reproduce.sh --only pads -j4` |
| One engine does what the manual says | ISA conformance, from any reachable state; 15 of 15 planted mutations caught (9 in the spec, 6 in a copy of the RTL). [48385506852](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) (the `formal-pads` workflow name, run on branch `formal-isa-ci` at commit `83a9f16d`, same `src/`) · [Scope](docs/verification.md#1-verification-matrix) | `ISA_ONLY=prove formal/isa.sh` (about 3 min); `formal/isa.sh` adds the 15 mutations (about 80 min) |
| RTL and reference model agree | Lockstep co-simulation every clock: 150 random programs x 3,000 clocks in every CI run, 20 million random clocks in the long run. [48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) | `cd test && make TB=core` (38 tests, about 10 min) |
| Firmware works on the whole chip through the real SPI pins | 183 of 184 chip tests pass (1 optional, skipped) against our own device models, each written from its protocol's spec. [48342849103](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849103) | `./reproduce.sh --only chip -j4` |
| The tests catch bugs nobody planted | Yosys `mutate`, 300 mutants: 271 killed in the pre-declared run on an earlier commit ([47550608043](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043)), 282 on the lock commit ([48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)). Of the 18 survivors, 12 proved and 3 argued equivalent, 3 test gaps now covered. [Table](docs/verification.md#4a-the-tool-chosen-mutants-that-survived) | `test/mutate_auto.py` |
| Protocols not chosen by us were written by fresh agents | **67 of 68**: sigrok logic-level decoders accept a transmitter written blind by a fresh AI agent: 60 of 68 at the first attempt, 67 with retries; the 68th passed in a labelled follow-up (ir_irmp, after a rig fix). Transmitters only, judged in simulation; the agents could read the decoder source. The chip had no program for 50 of the 68; 49 of those pass. The 68 are 61 protocols and 7 measurement decoders. On the RTL through SPI, 65 of 68 decode and the RTL equals the model on every clock ([48439202059](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059)). sigrok-cli: [48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) (the 60), [48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499) (Round 4). [Every round](docs/verification.md#blind-tests-rounds-and-counts) · [Rules](stranger/README.md) | `python3 test/stranger_rtl.py test2` (Verilator; add `--sim icarus` for Icarus 12) reruns test 2's 10 attempts and exits 1, because FlexRay fails as published. All 68: the [`rtl-spi-all`](.github/workflows/rtl-spi-all.yaml) workflow |

## Clock

Run Chronium at **50 MHz**. That is the guaranteed clock, and firmware and docs assume it. Speed rests on static timing under our own constraints ([sign-off checks](docs/signoff-extra.md), [48443093657](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) (commit `e5325367`)).

At 50 MHz every setup check passes under our own timing constraints. The worst slack is +1.399 ns over every corner, pad delay and duty cycle. [What misses above 50 MHz](#limits)

The competition FAQ says "Tiny Tapeout has confirmed 60 MHz is OK" ([FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/)). The layout passes the template STA at 66 MHz (generic I/O constraints, one RC corner), setup +0.617 ns slow.

- **Gate-level simulation** passes at 50, 60 and 66 MHz on all three corners. Those runs use cell delays from the sign-off SDF, with no wire delays and no setup or hold checks. One further run added wire delays and setup and hold checks, at 50 MHz and the typical corner only, and 181 of 181 tests passed. The SRAM macros are untimed in every run. So gate-level simulation shows the logic is right with those delays, not that the layout meets a clock speed.
- **Inputs.** Hold slack is negative (-1.37 ns slow) if an input changes right at the clock edge. Every `ui_in` and `uio_in` pin enters a two-flop synchroniser, so this only moves a change by one clock ([what it means](docs/signoff-extra.md#what-the-negative-input-hold-means)).
- **Reset.** `rst_n` is not synchronised. A release near a clock edge can free some flip-flops one clock before others. Reading the RTL says that is harmless. A simulation released reset at every 0.1 ns step of the 20 ns clock, and 200 of 200 came up correctly on the RTL and on the timed gates ([`test/test_reset_release.py`](test/test_reset_release.py), [record](docs/verification.md)). Simulation cannot show metastability.
- **Power.** About 13 mW at 50 MHz, estimated from gate-level activity ([power](docs/power.md)). The flow's own estimate without activity, at 66 MHz, is 17.9 mW typical and 22.3 mW at the fast corner.
- **IR drop.** The worst drop is 10.9 mV (1.01%) at 1.08 V with the Ethernet loopback workload, and 9.6 mV without it. The model has 26 voltage sources per net at the strap tops.

## First five minutes

1. In the browser, no install: the [playground's UART example](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#uart).
2. On a laptop with Python 3 only: `(cd sw && python3 -m pemu.asm programs/uart_tx.pasm)` prints the 6 program words; `(cd sw && python3 hello_uart.py)` runs them on the cycle-exact model and decodes `Hi` from `uo_out[4]` ([sw/hello_uart.py](sw/hello_uart.py)).
3. On the Tiny Tapeout demo board: [docs/tt-demoboard.md](docs/tt-demoboard.md), then `import chronium; chronium.hello()`.
4. Six quick checks with one command each, what to expect and how long each takes (about 5 minutes in all): [Check it yourself](docs/writeup.md#check-it-yourself). One of them reruns a protocol a fresh agent wrote blind, from the repository root: `python3 stranger/judge.py maple_bus`.

## Reproduce

From a fresh clone (macOS or Ubuntu 24.04), or in a [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1):

```bash
python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt && ./reproduce.sh -j4
```

The quick run takes 30–45 minutes on four cores. The simulation stages need Icarus Verilog 12. Homebrew now ships Icarus 13, which rejects the RTL, so on macOS they run in the Codespace ([record](docs/repro-check.md)). Native tools, `--full`, `--pads` and single checks: [test/README.md](test/README.md#running-the-checks-locally). Pins and electrical use: [datasheet](docs/info.md). Manual: [docs/isa.md](docs/isa.md).

## Limits

- No silicon. The same RTL runs on a Basys 3 FPGA board. A XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (cause not found) leave that witness a FAIL. An SGTL5000 audio codec and an RP2040's I²C block have answered over I²C. A Raspberry Pi Pico's hardware SPI port exchanged data with it on 14 Dec: Chronium as device passed on its first run, and as controller it failed once and passed on the second rerun. A Mac enumerated the board as a low-speed USB keyboard and took the text it typed: two runs on one Mac, with the descriptors and key codes chosen by Python on that Mac. An lwIP network stack answered pings over two 3.3 V logic wires, with frames built by the host, not through an Ethernet transformer.
- The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits do not depend on the data. Which shipped programs qualify comes from the tested, unproved timing tool (17 of the 48 programs that drive pins), and all 17 are proved end to end: 9 in the first counted run and 8 in a declared follow-up that added helper invariants, themselves proved.
- The blind transmitters were judged in simulation, apart from 37 rerun on an FPGA board. There both judges passed 21 of 37 in Round 7c, the result of record, and 27 of 37 in the partial rerun 7d, which ran 35. Of the 26 new targets among the 37, 12 passed in 7c and 18 in 7d. Fed from packet RAM by DMA in Round 8, 36 of 37 decoded. Those 37 came from earlier rounds, whose agents could read the decoder source. Round 5's agents could not.
- The proof for every program leaves out pins that read back the chip's own outputs. A hand-written table links the toolchain's check to the proved rule. Each per-program certificate uses one pin map, clock divider 0 and one engine. Of the 77 programs the timing tool accepts, 10 are unresolved: 5 ran out of solver time and 5 proofs closed without completing their check that the program moves a pin, so they could be empty. None is refuted.
- Through SPI a register write takes 204 clocks, too slow to feed the blind FlexRay attempt and test 1's LFAST attempt as written. A later LFAST attempt that makes no host reads passes on the RTL.
- The guaranteed clock is 50 MHz. Under our own timing constraints, 60 MHz passes with 5 ns pads at a 50% duty cycle (+0.733 ns) and misses by 0.101 ns at the slow corner when the clock is high for 55% of the period (a local run, signoff/sta-60mhz-local.txt). 66 MHz passes with 4 ns pad delays and misses by up to 0.8 ns with 5 ns pads, on falling-edge-to-pad paths.

[All limits](docs/verification.md#4-known-limits) · [AI usage](docs/ai-usage.md) · License: Apache 2.0.
