# For judges: PEMU in ten minutes

*A timed path through the entry: what it is, three things to try in your
browser, every check with the run or file that proves it, the limits, and
one command to rerun the checks yourself. Nothing to install. The full
story is the [write-up](writeup.md).*

<!-- VIDEO: docs/site/build_site.py puts the video here when VIDEO_URL is set -->

## Minute 1: what it is

**PEMU is a chip that speaks hardware protocols in firmware.** Two small
engines run programs that drive and sample pins with timing exact to the
clock, so a new protocol is a new program, not new silicon. It is laid
out for IHP 130 nm in an 8x4-tile [Tiny Tapeout](https://tinytapeout.com)
slot.

**The one promise: data cannot move an edge.** The clock on which a pin
changes is fixed by the program. Data can alter it only where the program
explicitly branches on that data: two runs on different data that take
the same branches change every pin on the same clock. This is proven for
every program and every input, by k-induction on the RTL that was laid out.

| | |
|---|---|
| Protocols | 27, in 2 (SPI controller) to 64 (CAN receive) instructions; 17 written for hardware already frozen |
| Beyond protocols | 640×480 VGA video, a music box, a MIDI synthesizer, record and replay |
| Chip tests | 129, through the chip's SPI pins; 126 / 126 also on the routed netlist at three corners |
| Planted bugs caught | 60 of 60 |
| Independent decoders | sigrok agrees in 26 cross-checks covering 21 protocols |
| Layout | 29,100 cells, 0.46 mm², 4,096 latch bits, about 10 mW; DRC, LVS, antenna, precheck clean |
| Clock | 50 MHz typical (+2.13 ns slack); about 49.5 MHz at the slow corner |

## Minutes 2 to 4: try it

All three run in the browser. The playground's simulator is checked
against the reference model on every clock.

1. **The playground.** Each example runs as it opens; edit a value and
   press Run.
    - [VGA picture](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#vga):
      a 640×480 frame from two programs and no video hardware. Change the text.
    - [RGB LEDs](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#leds):
      WS2812 LEDs in a 4-instruction program. Change the colours.
    - [Serial text](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#uart):
      one engine sends a UART, the other reads it back. The **Your own
      program** tab starts from a blank square wave.
2. **The timing X-ray.** PEMU sends a receiver precisely damaged frames
   and maps where it stops understanding; the map's shape gives away how
   the receiver is built.
   [Open it on a 3-sample-vote receiver](https://jeddfadhley.github.io/protocol-emulator-asic/xray-explorer/index.html#dev=16x-3vote&tick=8&err=1.5)
   (the flat floor is the vote), then pick PEMU's own `uart_rx` and watch
   the count of cells that match the prediction from its code. Simulation
   only.
3. **The chip in 3D.** [Tiny Tapeout's viewer](https://jeddfadhley.github.io/protocol-emulator-asic/viewer.html)
   on the signed-off layout (the [write-up](writeup.md#6-the-chip) has a
   labelled picture).

## Minutes 5 to 7: the evidence

Each number below is the one in the [write-up](writeup.md#5-how-we-know-it-works)
and the [README](../README.md). The last column links the CI run or file
that shows it.

| Check | Result | What it means | Proof |
|---|---|---|---|
| Timing non-interference | proven, unbounded | Two copies of an engine run the same program on different data; when they take the same branches, every pin changes on the same clock. Removing any assumption makes the proof fail (9 weakened versions, all refuted). | [proof](../formal/ni_timing.v), [CI formal job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47508646008/job/145638604008) |
| Other RTL proofs | proven | Cycle exactness, FIFO safety, traps, DMA rules (BMC + k-induction). | [formal/run.sh](../formal/run.sh), [CI formal job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47508646008/job/145638604008) |
| Programs against their specs | proven, bounded | `uart_tx` gives an exact 8N1 frame for every byte; `eth_tx` exact Manchester code, to 10 ns, for every 18-bit frame. | [formal/prog/run.sh](../formal/prog/run.sh) (about 25 minutes; on demand) |
| Lockstep co-simulation | equal on every clock | RTL and a separate Python model agree on every register, pin and RAM word, over random programs (about 700,000 clocks per CI run). | [CI test job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47508646008/job/145638603700) |
| Chip tests | 129 pass | Real firmware against device models that enforce each protocol's rules, through the chip's real SPI pins. | [CI test job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47508646008/job/145638603700) |
| Mutation testing | 60 of 60 caught | Realistic bugs planted in the RTL one at a time; each must make a test fail. This checks the tests. | [test/mutate.py](../test/mutate.py), [CI mutation job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47508646008/job/145638604041) |
| Code we did not write | 26 of 26, 21 protocols | sigrok's open-source decoders read the pins and agree with what each test sent. The real sigrok-cli 0.7.2 (C libsigrokdecode) gives the same annotations as our runner on all 28 decoder runs behind those checks. | [sw/pemu/independent.py](../sw/pemu/independent.py), [CI sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47516794077) |
| Timed gate-level | 126 of 126 at three corners | 126 of the 129 tests pass on the routed netlist with cell delays at the typical, fast and slow corners at 50 MHz, none failing; the other 3 (long bit-error-rate runs) ran on the RTL only. No wire delays or setup checks. | [verification.md](verification.md#timed-gate-level-simulation-testsdfmk), [test/sdf.mk](../test/sdf.mk) |
| Layout sign-off | clean | DRC, LVS, antenna and Tiny Tapeout precheck; CI's gate-level test (zero delays) passes on the routed netlist. | [CI gds run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/46779093346) |
| Static timing | +2.13 ns typical | Setup slack at 50 MHz; -0.18 ns at the slow corner (1.08 V, 125 °C), about 49.5 MHz. | [verification.md](verification.md#6-physical-implementation) |
| FPGA | 18,000 ticks equal | On a Basys 3 board the FPGA matches the model register for register over 18,000 single-stepped ticks. | [fpga.md](fpga.md#9-what-has-been-tested) |
| Superoptimiser | 3 instructions | A solver found a 3-instruction edge timestamper (ours was 4) and showed the 4-instruction WS2812 driver cannot be shortened without changing its waveform (over an instruction subset; bounded checks). | [tools/superopt/RESULTS.txt](../tools/superopt/RESULTS.txt) |

## Minutes 8 and 9: the limits

- **No silicon yet.** The chip has not been manufactured. The design
  runs on a Basys 3 FPGA, where its self-tests pass, but it has not yet
  been tried with outside equipment (a laptop's Ethernet port, sensors,
  transceivers), and the Tiny Tapeout board driver has run only against
  the model.
- **Simulation only:** the instruments (timing X-ray, bit-error-rate
  tester, "What is this wire?"), Ethernet answering ARP and ping from a
  laptop model, the reply 9.70 µs after a trigger frame, and the learning
  infrared remote. The X-ray said "unknown" for 59 of 80 receivers built
  outside its model family and misnamed the other 21.
- **About 49.5 MHz at the slow corner.** The layout meets 50 MHz on
  typical silicon; at 1.08 V and 125 °C use 45 MHz. Ethernet needs exactly
  50 MHz, so it needs typical conditions; the other protocols run at
  45 MHz with the clock divider recomputed.
- **The timed gate-level runs** apply cell delays but not wire delays or
  setup checks; static timing covers those.
- **Proofs about programs are bounded** (one UART frame, an 18-bit
  Ethernet frame); the non-interference proof is unbounded.
- **Protocol scope:** CAN acknowledges standard data frames only; USB is
  low speed and cannot enumerate; Ethernet is half duplex, frames up to
  124 bytes in and 117 out. Arithmetic is add and compare; CRC-32 and IP
  checksums run on the host.

## Minute 10: rerun it yourself

[Open the repository in a GitHub Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1)
(the dev container has every tool), then:

```
./reproduce.sh            # quick: every stage, 40 co-simulation seeds, 12 of the mutations
./reproduce.sh --full     # CI scale: 150 seeds, every mutation, the program proofs
```

It reruns the Python tests, the proofs, the co-simulation, the 129 chip
tests, the mutations and the sigrok checks (with the real sigrok-cli), and
ends with a table of the numbers above and which write-up claims it
reproduced. The quick run takes about 10 minutes on a 10-core laptop,
longer on a 4-core Codespace. With Docker instead of a Codespace:

```
docker build -f .devcontainer/Dockerfile -t pemu .
docker run --rm -v "$PWD":/work -w /work pemu ./reproduce.sh
```

The [reproduce workflow](https://github.com/jeddfadhley/protocol-emulator-asic/actions/workflows/reproduce.yaml)
runs `./reproduce.sh --full` in the same container on GitHub. Its [latest full run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47523455856)
passed every stage: 342 model tests, the RTL proofs, both non-interference
theorems (9/9 weakened versions refuted), 150-program lockstep, 129/129 chip
tests, 60/60 mutations, 26/26 sigrok checks and 28/28 runs identical under
real sigrok-cli, and the program proofs.

Not covered by the script: the layout sign-off and gate-level runs need
the IHP PDK and the LibreLane flow (see the
[gds run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/46779093346)),
the FPGA check needs the board, and the superoptimiser needs z3.
