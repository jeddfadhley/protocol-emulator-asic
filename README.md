![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# PEMU: a programmable protocol emulator ASIC

**For judges: [a ten-minute tour](docs/judges.md)**
([on the web](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html)):
three demos in the browser, every check with the run that proves it, the
limits, and `./reproduce.sh`, one command that reruns the checks.

PEMU is an open-source chip design that speaks hardware protocols in
firmware. Three small engines run programs that drive and sample pins with
timing exact to the clock, and a new protocol needs no new silicon. Built for the
[Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/)
on IHP 130 nm through [Tiny Tapeout](https://tinytapeout.com), in an 8x4-tile
slot. It is a design submitted for fabrication, not a manufactured chip:
it is made only if the entry places in the top 4.

**This is v5** (the submission). Compared with v4 (tag `v4-final`), it has:

- **three engines**, each with a **512-word instruction SRAM** (v4: two
  engines, 64 words each), and a 1,024-word packet RAM;
- a **shared multiply-accumulate unit** with a constant-time proof
  (`formal/mac_run.sh`), used by an **on-chip neural protocol recogniser**
  that runs as engine firmware;
- **CRC-32** in the CRC unit, so the Ethernet frame check sequence is made
  and checked on the chip (`eth_tx_fcs`, `eth_rx_fcs`);
- **receive line decoding with clock recovery** (NRZ, NRZI, Manchester,
  biphase-mark, bit destuffing) used by USB full-speed, 10BASE-T and CAN
  receivers (simulation and RTL; not tried on hardware);
- **50 MHz at the slow corner** (1.08 V, 125 °C) after full routing, +2.13 ns
  setup slack ([docs/v5-layout-notes.md](docs/v5-layout-notes.md)); Tiny
  Tapeout's own GDS, precheck and gate-level test pass
  ([run 47723215536](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)).

Every v4 program runs on v5 unchanged and passes its v4 tests. Results
below marked **(v4)** were measured on v4 and have not yet been rerun on v5.

**Start with the [write-up](docs/writeup.md)** (also
[on the web](https://jeddfadhley.github.io/protocol-emulator-asic/)), or
**try it in your browser:** [docs/playground/index.html](docs/playground/index.html)
runs programs and shows the pins clock by clock.

![PEMU v5 block diagram: a host talks SPI to the chip; three engines, each with its own 512 by 16 instruction SRAM, CRC-32 and a line decoder for USB full speed, 10BASE-T and CAN receive, share a 16 by 16 multiply-accumulate unit and a 1,024 by 16 packet RAM with DMA, and drive the pins. What v5 added over v4 is shaded pink.](docs/figures/v5-block-diagram.svg)

*v5 block diagram. The engine slice is drawn once and repeated three times; its pe_line decoder reads USB full speed, 10BASE-T and CAN receive. Pink marks what v5 added over v4: the third engine, 512-word instruction SRAMs, CRC-32, the line decoders, the shared MAC and the larger packet RAM.*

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

- **27 protocols** (v4's set, all also run on v5) in 2 to 64 instructions each: SPI controller 2, WS2812 4,
  UART transmit 6, 10BASE-T Ethernet transmit 16, I2C 27, CAN receive with
  acknowledge 64, and more ([every program and its size](docs/new-protocols.md#every-program-with-its-size)).
  17 were written for hardware already frozen.
- **Checked by code we did not write (v4):** sigrok's open-source decoders agree
  with PEMU in 26 cross-checks covering 21 protocols, and the real
  sigrok-cli matches our runner on every CI run (33 of 33 decoder runs).
- **The stranger test:** ten protocols drawn at random (drand round
  34613812) were given to AI agents with only the manual. Official run
  (v4): 9 of 10 pass every required judge including real sigrok-cli (USB
  PD with the host computing its CRC-32); swim not judged, as the stand-in
  judge crashes on its decoder (harness bug). Separate v5 run: also 9 of 10
  on every required judge, USB PD with no host help (v5's CRC-32).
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
- **"What is this wire?" (v4, rule-based, host side):** names an unknown signal among 18 protocols and
  loads its decoder. Right on 99.2% of clean simulated signals, but on
  real logic-analyser captures only 46.1% (72% when it answers, which is
  64% of the time).
- **On-chip neural recogniser (v5):** the shipped network (`r6_ft`) is
  right about 98% of the time when it answers, but on messy real captures
  it answers for only about half of the wires: coverage .444, or .512 with
  the vote rule v5 ships (`sw/pemu/nn/ROUND7.md`, set SEL7, which was also
  used to choose the rule, so these figures are optimistic). The final
  locked test on unseen captures has not been run yet.

The X-ray and the bit-error-rate tester are tested in simulation only.

## Verification ([docs/verification.md](docs/verification.md))

- **Formal proofs:** timing non-interference, cycle exactness, FIFO
  safety, traps, DMA; two shipped programs against their specs.
- **Lockstep co-simulation** against an independent Python model, every
  register every clock, including 100 million clocks on a second
  simulator (Verilator).
- **Chip tests** of real firmware against device models, through the
  chip's SPI pins (v4: 144; v5 adds tests for its new units). On v4, 126 also pass on the routed netlist with cell delays at
  three corners (the other 3, long bit-error-rate runs, on the RTL only);
  that simulation leaves out wire delays and setup checks.
- **Mutation testing (v4):** our checks catch all 59 hand-planted RTL bugs,
  and the outside AI's 180 tests catch 56 of them. A pre-declared blind run
  caught 271 of 300 bugs chosen by a tool (90.3%); 5 tests added
  afterwards raise that to 93.0%, and every bug left is equivalent
  ([docs/verification.md](docs/verification.md#5-mutation-testing-testmutatepy)).
  An earlier "60 of 60" was wrong (one bug listed twice, three never run).
- **Outside tests:** OpenAI's ChatGPT agent wrote 180 tests from the
  public spec alone; run unmodified, all pass on the RTL, and its
  questions led to 14 spec clarifications ([sealed/](sealed/README.md)).
- **FPGA (v4):** on a Basys 3 board the self-tests pass, and the FPGA matches
  the model register for register over 18,000 single-stepped ticks.
- **Sign-off (v5):** DRC, LVS and Tiny Tapeout precheck pass; 50 MHz at
  the slow corner.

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

- **No silicon.** Everything is simulation, formal proof, FPGA (v4) or
  layout analysis; the chip is fabricated only if the entry places top 4.
- USB cannot enumerate: low speed sniffs and injects; full speed (v5) receives only.
- Ethernet is half duplex (v4: frames up to 124 bytes in and 117 out).
- Arithmetic is add, compare, CRC (up to 32 bits) and the shared MAC; IP
  checksums run on the host.
- v5's memories start undefined at power-up: the host writes before use.
- The neural recogniser answers for only about half of real wires (above).
- Not yet tried with outside equipment (a real laptop, sensors), and the
  MicroPython board driver has run only against the model.

## License

Apache 2.0.
