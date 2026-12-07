![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# PEMU: a programmable protocol emulator ASIC

**[Read the write-up](https://jeddfadhley.github.io/protocol-emulator-asic/)**
([docs/writeup.md](docs/writeup.md)), then take
**[the ten-minute tour](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html)**
([docs/judges.md](docs/judges.md)): demos in your browser, every check with
the run that proves it, and `./reproduce.sh`, one command that reruns them.

PEMU is an open-source chip design that speaks hardware protocols in
firmware. Three small engines run programs that drive and sample pins with
timing exact to the clock, so a new protocol needs no new silicon. Built
for the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/)
on IHP 130 nm through [Tiny Tapeout](https://tinytapeout.com), in an 8x4-tile
slot. It is a design submitted for fabrication, not a manufactured chip:
it is made only if the entry places in the top 4.

- **9 of 10 random protocols, sigrok-confirmed:** a public random draw
  picked ten protocols; fresh AI agents wrote them from the manual alone
  ([stranger test](stranger/README.md#results)).
- **50 MHz signed off:** at the slow corner (1.08 V, 125 °C) after full
  routing, +2.13 ns setup slack; Tiny Tapeout's GDS, precheck and
  gate-level test pass
  ([CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)).
- **An on-chip neural network names unknown wires**, as firmware on the
  three engines and a shared multiply-accumulate unit.

Inside: three engines, each with a 512-word instruction SRAM; a 1,024-word
packet RAM with DMA; a 32-bit CRC unit per engine (the Ethernet frame check
is made and checked on the chip); receive line decoding with clock
recovery (NRZ, NRZI, Manchester, biphase-mark, bit destuffing) for USB
full-speed, 10BASE-T and CAN receivers; and a shared MAC whose run time is
proven independent of its data (`formal/mac_run.sh`).

![PEMU block diagram: a host talks SPI to the chip; three engines, each with its own 512 by 16 instruction SRAM, CRC-32 unit and line decoder, share a 16 by 16 multiply-accumulate unit and a 1,024 by 16 packet RAM with DMA, and drive the pins.](docs/figures/v5-block-diagram.svg)

## The one promise: data cannot move an edge

Data decides whether a pin changes, never when, except through a branch,
wait or FIFO check the program makes on that data. This is proven on the
RTL, at the pads, to the half clock: for every program and every input, by
k-induction on two copies of the whole chip, with both clock edges
modelled ([docs/verification.md](docs/verification.md#at-the-pads-on-the-whole-chip-formalni_padsh)).
The proof is about the RTL that was synthesised, not the gate-level netlist
or the layout; gate-level simulation and static timing cover those. The
RP2040's PIO and TI's PRU offer no such proof.

## Flexibility

- **27 protocols** in 2 to 64 instructions each: SPI controller 2, WS2812 4,
  UART transmit 6, 10BASE-T Ethernet transmit 16, I2C 27, CAN receive with
  acknowledge 64, and more ([every program and its size](docs/new-protocols.md#every-program-with-its-size)).
  17 were written for hardware already frozen.
- **The stranger test:** ten protocols drawn at random (drand round
  34613812) were given to fresh AI agents with only the manual: 9 of 10
  pass every required judge, including the real sigrok-cli. The official
  pre-registered run used the previous revision's manual; a run on v5 also
  scored 9 of 10, with USB Power Delivery fully on the chip. swim was not
  judged (our stand-in judge crashes on its decoder).
  [All results](stranger/README.md#results).
- **Beyond protocols:** 640×480 VGA video, a music box, a MIDI
  synthesizer and (v5) a three-engine [band](docs/band.md) with true chords,
  with no video or audio hardware.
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
- **"What is this wire?" (rule-based, host side):** names an unknown signal among 18 protocols and
  loads its decoder. Right on 99.2% of clean simulated signals, but on
  real logic-analyser captures only 46.1% (72% when it answers, which is
  64% of the time).
- **On-chip neural recogniser:** the shipped network (`r6_ft`) is
  right about 98% of the time when it answers, but on messy real captures
  it answers for only about half of the wires: coverage .444, or .512 with
  the vote rule the chip ships (`sw/pemu/nn/ROUND7.md`, set SEL7, which was also
  used to choose the rule, so these figures are optimistic). The final
  locked test on unseen captures has not been run yet.

- **Hear it, then repeat it** ([docs/replay.md](docs/replay.md)): the
  chip recognises an unknown wire as NRZ and records it, the host measures
  the UART's rate and framing and decodes the bytes, and the chip sends
  them again on another pin; sigrok's decoder must read back the same
  bytes. UART only; other wires are refused.

The X-ray, the bit-error-rate tester and hear-it-then-repeat-it are tested
in simulation only.

## Verification ([docs/verification.md](docs/verification.md))

- **Formal proofs:** timing non-interference, cycle exactness, FIFO
  safety, traps, DMA; two shipped programs against their specs.
- **Lockstep co-simulation** against an independent Python model, every
  register every clock, including 100 million clocks on a second
  simulator (Verilator).
- **Chip tests:** 146 tests run real firmware against device models,
  through the chip's SPI pins.
- **Sign-off:** DRC, LVS, Tiny Tapeout precheck and gate-level test pass;
  50 MHz at the slow corner.

Measured on the previous revision (tag `v4-final`) and being rerun on v5:
OpenAI's ChatGPT agent wrote 180 tests from the public spec alone, and all
pass ([sealed/](sealed/README.md)); our checks catch all 59 hand-planted
RTL bugs, and a pre-declared blind run caught 271 of 300 tool-chosen bugs
([mutation testing](docs/verification.md#5-mutation-testing-testmutatepy));
timed gate-level simulation at three corners; and on a Basys 3 FPGA the
hardware matched the model over 18,000 single-stepped ticks.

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

- **No silicon.** Everything is simulation, formal proof or layout
  analysis; the chip is fabricated only if the entry places top 4.
- USB cannot enumerate: low speed sniffs and injects; full speed receives only.
- Ethernet is half duplex.
- Arithmetic is add, compare, CRC (up to 32 bits) and the shared MAC; IP
  checksums run on the host.
- Memories start undefined at power-up: the host writes before use.
- The neural recogniser answers for only about half of real wires (above).
- Not yet tried with outside equipment (a real laptop, sensors), and the
  MicroPython board driver has run only against the model.

## License

Apache 2.0.
