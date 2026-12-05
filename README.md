![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# PEMU: a programmable protocol emulator ASIC

**For judges: [a ten-minute tour](docs/judges.md)**
([on the web](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html)):
three demos in the browser, every check with the run that proves it, the
limits, and `./reproduce.sh`, one command that reruns the checks.

PEMU is an open-source chip that speaks hardware protocols in firmware. Two
small engines run programs that drive and sample pins with timing exact to
the clock, and a new protocol needs no new silicon. Built for the
[Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/)
on IHP 130 nm through [Tiny Tapeout](https://tinytapeout.com), in an 8x4-tile
slot.

**Start with the [write-up](docs/writeup.md)** (also
[on the web](https://jeddfadhley.github.io/protocol-emulator-asic/)), or
**try it in your browser:** [docs/playground/index.html](docs/playground/index.html)
runs programs and shows the pins clock by clock.

![PEMU block diagram](docs/figures/block-diagram.svg)

## The one promise: data cannot move an edge

The clock on which a pin changes is fixed by the program. Data can alter
it only where the program explicitly branches on that data: two runs on
different data that take the same branches change every pin on the same
clock. This is proven for every program and every input, by k-induction on
the taped-out RTL ([formal/ni_timing.v](formal/ni_timing.v)). The RP2040's
PIO and TI's PRU offer no such proof.

## Flexibility

- **27 protocols** in 2 to 64 instructions each: SPI controller 2, WS2812 4,
  UART transmit 6, 10BASE-T Ethernet transmit 16, I2C 27, CAN receive with
  acknowledge 64, and more ([every program and its size](docs/new-protocols.md#every-program-with-its-size)).
  17 were written for hardware already frozen.
- **Checked by code we did not write:** sigrok's open-source decoders agree
  with PEMU in 26 cross-checks covering 21 protocols, and the real
  sigrok-cli matches our runner on every CI run (33 of 33 decoder runs).
- **Beyond protocols:** 640×480 VGA video, a music box and a MIDI
  synthesizer, with no video or audio hardware.
- **Record and replay** any signal with every edge on its recorded clock.
- **Ethernet** with no Ethernet hardware: in simulation PEMU answers ARP
  and ping from a laptop model and sends a pre-staged reply 9.70 µs after a
  matching frame; on the FPGA its Ethernet self-test passes in on-chip
  loopback ([docs/ethernet.md](docs/ethernet.md)).

## Instruments ([docs/instruments.md](docs/instruments.md))

- **Timing X-ray:** sends another chip precisely damaged signals and
  infers how its receiver is built from where it stops understanding.
- **Bit-error-rate tester:** checks every bit of a PRBS-7 or PRBS-15 at up
  to 4.5 Mbit/s, with no shared seed.
- **"What is this wire?":** names an unknown signal among 18 protocols and
  loads its decoder. Right on 99.2% of clean simulated signals, but on
  real logic-analyser captures only 46.1% (72% when it answers, which is
  64% of the time).

The X-ray and the bit-error-rate tester are tested in simulation only.

## Verification ([docs/verification.md](docs/verification.md))

- **Formal proofs:** timing non-interference, cycle exactness, FIFO
  safety, traps, DMA; two shipped programs against their specs.
- **Lockstep co-simulation** against an independent Python model, every
  register every clock.
- **129 chip tests** of real firmware against device models, through the
  chip's SPI pins. 126 also pass on the routed netlist with cell delays at
  three corners (the other 3, long bit-error-rate runs, on the RTL only);
  that simulation leaves out wire delays and setup checks.
- **Mutation testing:** 59 hand-planted RTL bugs; the outside AI's 180
  tests catch 56 (95%). An earlier "60 of 60" for our own suites was
  wrong (one bug listed twice, three never run); the script is fixed and
  a corrected re-run and an automated 300-bug campaign are pending.
- **Outside tests:** OpenAI's ChatGPT agent wrote 180 tests from the
  public spec alone; run unmodified, all pass on the RTL, and its
  questions led to 14 spec clarifications ([sealed/](sealed/README.md)).
- **FPGA:** on a Basys 3 board the self-tests pass, and the FPGA matches
  the model register for register over 18,000 single-stepped ticks.
- **Sign-off:** DRC, LVS, antenna and precheck clean.

## Quick start

```bash
./reproduce.sh                               # every check below, with a summary table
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

- **Ethernet needs exactly 50 MHz**, but static timing gives about
  49.5 MHz at the slow corner (1.08 V, 125 °C), so Ethernet needs typical
  conditions; the other protocols run at 45 MHz with the clock divider
  recomputed.
- USB is low speed only and cannot enumerate (it sniffs and injects).
- Ethernet is half duplex, frames up to 124 bytes in and 117 out.
- Arithmetic is add and compare; CRC-32 and IP checksums run on the host.
- Not yet tried with outside equipment (a real laptop, sensors), and the
  MicroPython board driver has run only against the model.

## License

Apache 2.0.
