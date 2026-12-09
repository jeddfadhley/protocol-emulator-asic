![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# PEMU: a programmable protocol emulator ASIC

PEMU v5 is a programmable protocol emulator submitted for Tiny Tapeout on IHP 130 nm. Its three engines drive pins from firmware. With matched programs, host accesses, timing settings and control decisions, different data values have the same permitted pin-edge times for runs of any length. [Pad assertions](formal/ni_pad_chip.vh) · [Assumptions](formal/ni_pad.v)

[Project website](https://jeddfadhley.github.io/protocol-emulator-asic/) · [Write-up](docs/writeup.md) · [Assembly playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html)

<!-- draw-summary -->

Outside AI programmers wrote ten transmitters chosen by public draw after the hardware froze. In pre-silicon tests, sigrok decoded **10/10 on the reference model**. The project’s decoder harness accepted **9/10 through SPI in full-chip simulation**. [Model verdicts](https://github.com/jeddfadhley/protocol-emulator-asic/blob/6053262/stranger/results2/results.md) · [RTL verdicts](https://github.com/jeddfadhley/protocol-emulator-asic/blob/6053262/stranger/README.md#rule-8-reruns-on-the-rtl)

<!-- /draw-summary -->

The Maple Bus transmitter uses 42 instructions. Setting its CRC polynomial to x⁸ + 1 computes the XOR checksum. Its six frames gave 24/24 payload bytes on the simulated chip. FlexRay’s host could not keep its FIFO supplied through SPI. [Maple firmware](stranger/maple_bus/maple_tx.pasm) · [Maple RTL](stranger/results-rule8/test2/maple_bus.rtl.json) · [FlexRay analysis](stranger/README.md#rule-8-reruns-on-the-rtl)

## Hardware and verification

- Three 512-word instruction SRAMs and one 1,024-word packet RAM fit in an 8 × 4 tile slot. The routed design meets 50 MHz at the slow corner with +2.13 ns setup slack. [Manual](docs/isa.md) · [Layout notes](docs/v5-layout-notes.md)
- The inventory includes 27 protocols implemented in firmware. The SPI controller uses four instructions. [Inventory](docs/new-protocols.md#every-program-with-its-size)
- Eight shipped programs have bounded protocol proofs. Randomised co-simulation compares engine state and pins each clock, one rotating packet-RAM address per clock and every address at the end of each seed. [Proof runner](formal/prog/run.sh) · [Checker](test/test_cosim.py)
- An outside agent wrote 60 blind tests and 120 coverage-guided tests. In the local v5 rerun, RTL passed 164 and failed 16. The model passed 162, failed 16 and skipped two raw-SPI tests. [Results](docs/verification.md#outside-tests-written-from-the-spec-alone-sealed)
- The shipped recogniser vote answered on 51.2% of 293 selection wires, with 98.7% correct among answers. The sealed evaluation is pending in the recorded results. [Selection results](sw/pemu/nn/ROUND7.md#part-b-listening-rules-r6_ft) · [Shipped vote](docs/verification.md#L1231-L1241)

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

```bash
./reproduce.sh                               # quick suite, 40 random seeds
pip install -r test/requirements.txt         # cocotb, pytest; needs Icarus Verilog
cd sw && python -m pytest -q tests           # model, assembler, firmware
python -m pemu.asm programs/uart_tx.pasm     # assemble a program
cd ../test && make                           # chip-level tests on the RTL
make TB=core                                 # RTL vs model co-simulation
../formal/run.sh                             # formal proofs (yosys + yices)
../formal/ni_run.sh                          # timing non-interference proof
```

`./reproduce.sh --full` runs at CI scale; the dev container in
`.devcontainer/` (or a GitHub Codespace) has every tool it needs. cocotb
cannot handle a space in the project path; run from a path without one
(`./reproduce.sh` works around it).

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

## Limitations

- **No silicon.** Everything is simulation, formal proof or layout
  analysis; the chip is fabricated only if the entry places top 4.
- USB cannot enumerate: low speed sniffs and injects; full speed receives only.
- Ethernet is half duplex.
- Arithmetic is add, compare, CRC (up to 32 bits) and the shared MAC; IP
  checksums run on the host.
- Memories start undefined at power-up: the host writes before use.
- The recogniser figures above come from the set used to select the vote rule.
- Not yet tried with outside equipment (a real laptop, sensors), and the
  MicroPython board driver has run only against the model.

## License

Apache 2.0.
