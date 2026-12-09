[![gds](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/gds.yaml/badge.svg?branch=main)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) [![test](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/test.yaml/badge.svg?branch=main)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849103) [![formal-pads](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/formal-pads.yaml/badge.svg?branch=main)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) [![lockstep-long](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/lockstep-long.yaml/badge.svg?branch=main)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550)

# Chronium

Chronium is a Tiny Tapeout chip (IHP 130 nm, 8 × 4 tiles) that runs hardware protocols as firmware. It has no UART, SPI or Ethernet block. Three small engines switch and sample pins on exact clock ticks, each from its own 512-instruction SRAM, and share a DMA, a 1,024-word packet RAM, a CRC unit per engine (up to 32 bits) and a multiply-accumulate unit. A host loads programs and moves data over SPI. A UART transmitter is 6 instructions; a CAN receiver that acknowledges frames is 42 (`can_rx_line`, using the line decoder; 64 without it, `can_rx`). The chip RTL is that of lock commit `05ab685`.

![Block diagram: a host talks SPI to the chip; three engine slices, each with an instruction SRAM, an engine, a CRC unit, two FIFOs and a line decoder, share the pin registers, a DMA, the packet RAM and a multiply-accumulate unit](docs/figures/block-diagram.svg)

[Write-up](https://jeddfadhley.github.io/protocol-emulator-asic/index.html) · [Verification](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html) · [Results](https://jeddfadhley.github.io/protocol-emulator-asic/index.html#protocol-draw-results) · [Demos](https://jeddfadhley.github.io/protocol-emulator-asic/extras.html) · [Reference](https://jeddfadhley.github.io/protocol-emulator-asic/reference.html) · [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html)

## Pin timing is fixed by the program

Every instruction takes exactly 1 + delay clocks, and each pin edge lands on a 10 ns grid. Data decides whether a pin changes, never when, except through a branch or wait the program makes on it. This is proven by induction on the whole chip's RTL, at the pads, to the half clock, for runs of any length; negative checks confirm the proof fails when the property is broken. So the edge times of a program can be worked out from its listing before it runs. [Proof and its limits](docs/verification-details.md#at-the-pads-on-the-whole-chip-formalni_padsh) · [Pad assertions](formal/ni_pad_chip.vh) · [Assumptions](formal/ni_pad.v)

## Required protocols

| Protocol | Program (instructions) | What runs | Limit |
|---|---|---|---|
| UART | [`uart_tx`](sw/programs/uart_tx.pasm) 6, [`uart_rx`](sw/programs/uart_rx.pasm) 11 | transmit, receive (also MIDI) | |
| SPI | [`spi_master`](sw/programs/spi_master.pasm) 4, [`spi_device`](sw/programs/spi_device.pasm) 19, [`spi_fast`](sw/programs/spi_fast.pasm) 2 | controller and device; 25 MHz SCK from the RAM by DMA | reads arrive 2 periods late (input synchronizer); firmware accounts for it |
| I2C | [`i2c_master`](sw/programs/i2c_master.pasm) 27, [`smbus_pec`](sw/programs/smbus_pec.pasm) 32 | controller with clock stretching and timeout; SMBus PEC on chip | Fm+ 20 mA sink not characterised: use a buffer |
| USB | [`usb_ls_tx`](sw/programs/usb_ls_tx.pasm) 8, [`usb_ls_rx`](sw/programs/usb_ls_rx.pasm) 10, [`usb_fs_rx`](sw/programs/usb_fs_rx.pasm) 36 | low speed transmit and sniff; full speed receive | USB device: enumerates as a vendor device and as a keyboard in simulation (model and RTL); not yet on real hardware ([`usb_ls_dev`](sw/programs/usb_ls_dev.pasm) 346, [`usb_ls_hid`](sw/programs/usb_ls_hid.pasm) 363) |
| Ethernet 10BASE-T | [`eth_tx_fcs`](sw/programs/eth_tx_fcs.pasm) 31, [`eth_rx_line`](sw/programs/eth_rx_line.pasm) 31 | transmit and receive, CRC-32 frame check made and checked on chip | half duplex; frames limited by RAM and host link |

27 protocols in all, from 2 to 64 instructions, including CAN, 1-Wire, SWD, JTAG, LIN, DMX512 and WS2812, plus a USB low-speed device (346 instructions) and a USB HID keyboard (363). [Every program](docs/new-protocols.md)

## Claims, evidence, rerun

| Claim | Evidence | Rerun |
|---|---|---|
| Layout passes the Tiny Tapeout flow at 66 MHz | Setup +0.617 ns slow (1.08 V, 125 °C), +1.80 typical, +2.27 fast; hold +0.110 ns fast; DRC, LVS, antenna, precheck and zero-delay gate-level green. [Run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918) (commit f9978367; its `src/*.v` differ from the lock commit's only in one comment line); GDS and precheck on the lock commit: [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016). [Layout notes](docs/v5-layout-notes.md) | `gds` workflow |
| The routed netlist runs the chip tests with real gate delays | Timed (SDF) gate-level simulation at 66 MHz: 178 of 178 tests pass at the slow, typical and fast corners. The three long bit-error-rate tests are left out. [48363499661](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48363499661) | `gl-timed` workflow |
| Every pin write's tick is listed per program | A timing tool (`python3 -m pemu.asm --timing`) lists every pin write's tick for all 72 shipped program configurations (71 programs); on the model with random data, 210,234 edges all fell on a listed tick (0 mismatches). Of the 72, 25 write no output pin, 18 write pins on fixed ticks for all data, and 29 are flagged: a data decision (a length, duration or received bit) can move a write, and the tool names it. This is a test with random data, not a proof. [Table](docs/timing-table.md) | `cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm` |
| Data cannot move a pin edge | Inductive proof on the whole-chip RTL at the pads. [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) | `./reproduce.sh --only pads -j4` |
| RTL and reference model agree | Co-simulation compares engine state and pins every clock, and the packet RAM at the end of each seed. [48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) · [Checker](test/test_cosim.py) | `cd test && make TB=core` |
| Firmware works on the whole chip through the real SPI pins | cocotb chip tests against separately written device models. [48342849103](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849103) | `./reproduce.sh --only chip -j4` |
| Eight shipped programs meet their protocol specs | Bounded proofs. [Method](docs/verification-details.md#a-shipped-program-against-its-protocols-spec-formalprogrunsh) | `formal/prog/run.sh` |
| Protocols not chosen by us run from the documentation | Fresh AI agents had the manual, the example programs, the assembler, the reference model, the judge and the sigrok decoder's source, and no project history; it is not a hidden test. They wrote transmitters for decoders from the sigrok catalogue, drawn or listed in advance against a public random beacon; sigrok judged the pins. 60 of sigrok's 68 logic decoders pass on the model (54 protocols and 6 measurement decoders; 36 of the protocols and all 6 measurement decoders were new to the chip). Every attempt's trace also decodes the same in `sigrok-cli` ([48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842)). The 20 drawn in draws 1 and 2 were rerun through SPI on the RTL of `65634bd`, before the last pad fix: 18 of 20 decode ([48221258774](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48221258774)). [Rules and transcripts](stranger/README.md) · [Round 3](stranger/ROUND3-RESULTS.md) · [Sweep](stranger/SWEEP-RESULTS.md) | `python3 test/stranger_rtl.py test2` |
| Tests written by another vendor's AI from the spec alone | 164 of 180 pass; the other 16 test behaviour changed by design after that spec. [Results](docs/verification-details.md#5-outside-tests-written-from-the-spec-alone-sealed) | [`sealed/run.py`](sealed/README.md) |

LFAST and FlexRay fail on the RTL: the host cannot keep the transmit FIFO supplied through SPI. [Analysis](stranger/README.md#rule-8-reruns-on-the-rtl)

## Clock

Run Chronium at **50 MHz**. The layout is constrained and signed off at 66 MHz (15.15 ns, [src/config.json](src/config.json)), so 50 MHz has that margin. Firmware, docs and the host SPI rate (clk/8) assume 50 MHz.

## First five minutes

1. In the browser, no install: the [playground's UART example](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#uart).
2. On a laptop with Python 3 only: `cd sw && python3 -m pemu.asm programs/uart_tx.pasm` prints the 6 program words; `python3 hello_uart.py` runs them on the cycle-exact model and decodes `Hi` from `uo_out[4]` ([sw/hello_uart.py](sw/hello_uart.py)).
3. On the Tiny Tapeout demo board: [docs/tt-demoboard.md](docs/tt-demoboard.md), then `import chronium; chronium.hello()`.

## Reproduce

One command, from a fresh clone (macOS or Ubuntu 24.04; or open the dev container / a Codespace):

```bash
python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt && ./reproduce.sh -j4
export PYTHONPATH=$PWD/sw          # so `from pemu import ...` works from any folder
```

Native tools first: macOS `brew install python@3.12 icarus-verilog yosys yices2 node`; Ubuntu `sudo apt install python3-venv python3-pip python3-dev build-essential git iverilog nodejs`, plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) on `PATH` for the proofs. `sigrok-cli` is optional (`brew install sigrok-cli` pulls about 50 Homebrew formulae; `apt install sigrok-cli` is quick): without it the `sigrok-cli` stage reports SKIP, and every verdict comes from sigrok's decoders run in-process by the stand-in. CI runs the real `sigrok-cli` on every push.

The quick run takes 30–45 minutes on four cores (40 co-simulation seeds, 12 sampled mutations). `--full` adds 150 seeds, every mutation and the program proofs (about 2 hours in CI, [48274160339](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274160339)). `--pads` adds the whole-chip pad proof (28 and 19 minutes for its two jobs in CI, [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770)).

Single checks:

```bash
(cd sw && python -m pytest -q -n 4 tests)      # model, assembler, firmware: 28 min on one core in CI, -n 4 splits it
(cd sw && python -m pemu.asm programs/uart_tx.pasm)
python3 stranger/judge.py maple_bus            # one blind-draw verdict on the model
```

`stranger/judge.py` judges with sigrok's decoders run in-process by the stand-in (`sw/pemu/sigrok.py`); the real `sigrok-cli` judges only the traces it exports with `--export OUT` (see the docstring at the top of `stranger/judge.py`). It takes protocol names only.

For direct cocotb `make` commands, use a path without spaces; `reproduce.sh` handles spaces itself.

## Using the chip

| Pins | Use |
|---|---|
| `uio[7:0]` | engine pins 0–7, bidirectional (open-drain capable) |
| `uo_out[6:0]` | engine pins 8–14, outputs |
| `ui_in[3:0]`, `ui_in[7]` | engine inputs; `ui_in[7]` is also a reset strap for `uo_out[6:0]` |
| `ui_in[4:6]`, `uo_out[7]` | host SPI: CS_N, SCK, MOSI, MISO |

On the Tiny Tapeout demo board (RP2350), see [docs/tt-demoboard.md](docs/tt-demoboard.md): copy `sw/ttboard/chronium.py` and `sw/ttboard/chronium_programs.py` to the board and run `import chronium; chronium.hello()`. FPGA builds (Basys 3, ULX3S, Tang Nano 20K) are in [docs/fpga.md](docs/fpga.md). Datasheet: [docs/info.md](docs/info.md). Manual: [docs/isa.md](docs/isa.md). Tutorial: [docs/programming.md](docs/programming.md).

## Limits

- **No silicon.** Every result is simulation, formal proof or layout analysis. The chip is fabricated only if the entry places in the top 4.
- **One FPGA board, not the chip, and no second device.** On a Basys 3 the reflex band and the bridge latency were measured with a 5 ns sampled probe (not a scope), and ten protocol captures, each one pin in loopback or replay with no device answering, decode in `sigrok-cli` ([board-probe.md](docs/board-probe.md), [captures](test/board/2026-12-09-capture/); each board run is a witness folder under [test/board/](test/board/) that `python3 tools/check_witness.py` re-checks). The FPGA's pads and clock are not the chip's. The Tiny Tapeout demo-board driver has run only against the model.
- Timed gate level leaves out the three long bit-error-rate tests.
- The blind-draw programs are transmitters, judged in simulation.
- USB: enumerates as a vendor device and as a keyboard in simulation (model and RTL); not yet on real hardware; the keyboard uses VID:PID 1209:0002, a pid.codes test PID for private testing, not an allocated product ID; full speed receives only. Ethernet is half duplex. IP checksums run on the host.
- Arithmetic is add, compare, CRC and the shared multiply-accumulate; no divide.
- Memories are undefined at power-up; the host writes before use. Keep the clock running while reset is held (outputs reach reset values within 2 clocks).

[AI usage](docs/ai-usage.md) · License: Apache 2.0.
