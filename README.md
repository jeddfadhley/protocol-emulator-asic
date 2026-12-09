[![test](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/test.yaml/badge.svg?branch=v5-final)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/test.yaml?query=branch%3Av5-final) [![formal-pads](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/formal-pads.yaml/badge.svg?branch=v5-final)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/formal-pads.yaml?query=branch%3Av5-final) [![lockstep-long](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/lockstep-long.yaml/badge.svg?branch=v5-final)](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/lockstep-long.yaml?query=branch%3Av5-final)

# PEMU: a programmable protocol emulator chip

**PEMU is a chip that speaks hardware protocols in firmware.** It has no UART block, no SPI block, no Ethernet block. It has three small engines that switch and sample pins on exact clock ticks, and every protocol is a short program: 6 instructions for a UART transmitter, 64 for a CAN receiver that acknowledges frames. A host loads the programs and moves data over SPI.

It is a design submitted for Tiny Tapeout on IHP 130 nm, in an 8 × 4 tile slot. There is no silicon yet: every result below is simulation, formal proof or layout analysis.

![Block diagram: a host talks SPI to the chip; three identical engine slices, each with an instruction SRAM, an engine, a CRC unit, two FIFOs and a line decoder, share the pin registers, a DMA, the packet RAM and a multiply-accumulate unit](docs/figures/block-diagram.svg)

[Project website](https://jeddfadhley.github.io/protocol-emulator-asic/) · [Write-up](docs/writeup.md) · [Try it in the browser](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html) · [Manual](docs/isa.md)

## Why it is different

**Timing is exact, and that is proven on the RTL.** Data decides whether a pin changes, never when (except through a branch or wait the program makes on it). This is proven by induction on the whole chip's RTL, at the pads, to the half clock, for runs of any length. A second check compares the RTL with a separately written Python model on every clock. [Proof and its limits](docs/verification.md#at-the-pads-on-the-whole-chip-formalni_padsh) · [Pad assertions](formal/ni_pad_chip.vh) · [Assumptions](formal/ni_pad.v)

**It was reprogrammed blind.** After the hardware and the rules were frozen, a public random beacon drew protocols from the sigrok decoder catalogue. Each went to a fresh AI agent that had the manual and no project history. The sigrok decoder for that protocol judged the pins. [Rules, transcripts and grades](stranger/README.md)

<!-- draw-summary -->

Outside AI programmers wrote ten transmitters chosen by public draw after the hardware froze. In pre-silicon tests, sigrok decoded **10/10 on the reference model**. The project’s decoder harness accepted **9/10 through SPI in full-chip simulation**. [Model verdicts](https://github.com/jeddfadhley/protocol-emulator-asic/blob/6053262/stranger/results2/results.md) · [RTL verdicts](https://github.com/jeddfadhley/protocol-emulator-asic/blob/6053262/stranger/README.md#rule-8-reruns-on-the-rtl)

<!-- /draw-summary -->

FlexRay is the failure: its host could not keep the FIFO supplied through SPI. [Analysis](stranger/README.md#rule-8-reruns-on-the-rtl)

A later sweep gave each of the 28 sigrok logic decoders that were left (21 protocols and 7 measurement decoders) to its own fresh agent under the same rules. **[PENDING APPROVAL: 27 of 28 pass the judges on the reference model; 26 of 27 decode on the RTL.]** [Pre-registered rules](stranger/SWEEP.md)

## Where the evidence is

| Claim | Evidence | Rerun |
|---|---|---|
| Data cannot move a pin edge | Inductive proof on the whole-chip RTL at the pads. [Proof and limits](docs/verification-details.md#at-the-pads-on-the-whole-chip-formalni_padsh) | `bash formal/ni_pad.sh` |
| RTL and reference model agree | Randomised co-simulation compares engine state and pins each clock, and every packet-RAM address at the end of each seed. [Checker](test/test_cosim.py) | `cd test && make TB=core` |
| Unseen protocols run from the manual alone | Public draw, agent transcripts, sigrok verdicts, RTL reruns. [Stranger test](stranger/README.md) | `python3 test/stranger_rtl.py test1 test2` |
| 27 protocols ship as firmware of 2 to 64 instructions | [Inventory](docs/new-protocols.md#every-program-with-its-size) | `cd sw && python -m pytest -q tests` |
| Eight shipped programs meet their protocol specs | Bounded proofs. [Method](docs/verification-details.md#a-shipped-program-against-its-protocols-spec-formalprogrunsh) | `formal/prog/run.sh` |
| Tests written by another vendor's AI from the spec alone | 164 of 180 pass on the RTL. The other 16 test behaviour that changed by design after the spec they were written for; 11 of them are one change to the RAM pointer. [Results](docs/verification-details.md#5-outside-tests-written-from-the-spec-alone-sealed) | [`sealed/run.py`](sealed/README.md) |
| The layout | Three 512-word instruction SRAMs and one 1,024-word packet RAM in an 8 × 4 tile slot. **[PENDING: GDS, precheck and gate-level run on the submitted commit.]** [Layout notes](docs/v5-layout-notes.md) | `gds` workflow |

`./reproduce.sh` runs the quick suite in one command.

For submission results, open the **evidence** workflow in GitHub Actions
and enter the submitted commit SHA as `ref`. Its `EVIDENCE` artifact contains
the dated table. Missing results appear as `UNAVAILABLE`, including physical
verification when the repository has no `gds.yaml` run for that SHA.
To rebuild the table offline, download the same run’s `evidence-inputs`
artifact into an empty directory and use the command below.
[Workflow](.github/workflows/evidence.yaml) · [Table builder](tools/evidence_table.py)

```bash
python3 tools/evidence_table.py inputs --sha "$SUBMITTED_SHA" -o EVIDENCE.md
```

## Quick start

Install the native tools first, or open the repository in its dev container or a GitHub Codespace for a preinstalled environment.

- **macOS (Homebrew)** — `brew install python@3.12 icarus-verilog yosys yices2 node sigrok-cli`.
- **Ubuntu 24.04** — `sudo apt install python3-venv python3-pip python3-dev build-essential git iverilog nodejs sigrok-cli`. For the formal proofs, unpack OSS CAD Suite and append its `bin` directory to `PATH` for `yosys`, `yosys-smtbmc` and `yices-smt2`. [OSS CAD Suite downloads](https://github.com/YosysHQ/oss-cad-suite-build/releases)

Create the Python 3.12 environment and start the quick run from the repository root.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r test/requirements.txt
./reproduce.sh -j4
```

Allow about **30–45 minutes on four cores** for the quick run (40 co-simulation seeds and a sample of 12 mutations). A busy shared machine can take longer. `./reproduce.sh --full -j4` runs 150 seeds, every mutation and the program proofs. A recorded four-core run took about **4.6 hours**. Add `--pads` to either command for the whole-chip pad proof and its negative checks, or run just those with `./reproduce.sh --only pads -j4`. Allow roughly another hour for the pads.

You can also run individual checks from the repository root.

```bash
(cd sw && python -m pytest -q tests)           # model, assembler, firmware
(cd sw && python -m pemu.asm programs/uart_tx.pasm)
./reproduce.sh --only chip -j4                 # chip-level RTL tests over SPI
(cd test && make TB=core)                      # RTL vs model co-simulation
./formal/run.sh                                # RTL module proofs
./reproduce.sh --only ni                       # engine timing proof and sanity checks
python3 stranger/judge.py maple_bus            # one stranger verdict on the model
```

Substitute another protocol name for `maple_bus` to rerun its verdict. Allow at least 30 minutes for the ten-protocol command in the [judge guide](docs/judges.md#verify-it-yourself). For direct cocotb `make` commands use a project path without spaces. The reproduce script handles spaces automatically.

On the Tiny Tapeout demo board, copy `sw/board/pemu_board.py` to the
RP2040 and run `import pemu_board; pemu_board.selftest()`. To run on an
FPGA board from Windows, macOS or Linux (tested on a Basys 3; ULX3S and
Tang Nano 20K ports are built in CI but untested), see
[docs/fpga.md](docs/fpga.md).

## Documentation

[write-up](docs/writeup.md) ·
[spec](docs/isa.md) · [tutorial](docs/programming.md) ·
[programs](docs/new-protocols.md) · [instruments](docs/instruments.md) ·
[verification](docs/verification.md) · [Ethernet](docs/ethernet.md) ·
[FPGA](docs/fpga.md) · [datasheet](docs/info.md) · [AI usage](docs/ai-usage.md)

## Documentation

[Write-up](docs/writeup.md) · [ten-minute tour](docs/judges.md) ·
[manual](docs/isa.md) · [tutorial](docs/programming.md) ·
[programs](docs/new-protocols.md) · [verification](docs/verification.md) ·
[instruments](docs/instruments.md) · [Ethernet](docs/ethernet.md) ·
[FPGA](docs/fpga.md) · [datasheet](docs/info.md) · [AI usage](docs/ai-usage.md)

## Limitations

- **No silicon.** The chip is fabricated only if the entry places top 4.
- The blind-written programs are transmitters. Their verdicts come from simulation.
- USB cannot enumerate: low speed sniffs and injects; full speed receives only.
- Ethernet is half duplex.
- Arithmetic is add, compare, CRC (up to 32 bits) and the shared multiply-accumulate unit; IP
  checksums run on the host.
- Memories start undefined at power-up: the host writes before use.
- Not yet tried with outside equipment (a real laptop, sensors), and the
  MicroPython board driver has run only against the model.

## License

Apache 2.0.
