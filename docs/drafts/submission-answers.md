# DRAFT: answers for the submission form

*Draft, not linked from the other docs. The real form's fields were not
published as of 5 December 2026 (the competition page says it is "added
closer to the deadline"). These are the fields it most likely has, based on
what the page asks entrants to provide: a public repo with RTL, tests and a
passing GDS/precheck; architecture and instruction-set docs; a toolchain
and example programs; a verification write-up; how AI was used; and
optionally a video. Judging: flexibility first, then protocols
demonstrated, anything unique, and how it was built and verified; the
write-up is weighted heavily.*

*Placeholders in square brackets must be filled before submitting:
[V5 STATUS], [STRANGER RESULTS], [VIDEO URL], [BENCH ...], [OWNER NAME].
Where v5 changes a number, both versions are given.*

**House rules for every answer:** say "simulated" or "on the FPGA" every
time a result is not from a proof; never say "the chip" did something on
the bench (no chip has been made); numbers must match the final write-up.

---

## Project name

PEMU (Protocol EMUlator)

## Team / entrants

[OWNER NAME], working with Claude (Anthropic's AI) through Claude Code.
One person; see the AI-usage answer for who did what.

## One-line summary (≤ 25 words)

A chip that speaks hardware protocols in firmware, with one proven promise:
data decides whether a pin changes, never when.

## Short summary (about 60 words)

PEMU is a protocol emulator for an 8x4 Tiny Tapeout slot on IHP 130 nm. Two
small engines switch and sample pins on exact clock ticks; every protocol,
from SPI to CAN to 10 Mbit/s Ethernet, is a short program. 17 of its 27
protocols were written after the hardware was frozen. It is formally proven
that data cannot move an edge, which also lets PEMU measure other chips.

## Long description (about 300 words)

PEMU is a chip that speaks hardware protocols in firmware. It has no UART,
SPI or Ethernet block. Instead it has two small engines that drive and
sample pins with timing exact to the clock, and each protocol is a program
of 2 (SPI) to 64 (CAN receive with acknowledge) instructions. A host (the
Tiny Tapeout board's RP2040, or a PC) loads programs and moves data over SPI.

**Flexibility.** 27 protocols run on it, each tested against a model of the
device on the other end. 17 were written for hardware that was already
frozen: five as a blind test after the first freeze, and twelve on the
final hardware with no change at all. It also produces 640×480 VGA video,
music and a MIDI synthesizer with no video or audio hardware, and it can
record any signal and replay it edge for edge, which clones protocols
nobody wrote (a TV remote).

**The promise.** The clock tick on which a pin changes is fixed by the
program; data can change it only where the program explicitly branches on
that data. This is formally proven for every program and every input, on
the RTL that was laid out. It is what makes an Ethernet reply leave exactly
9.70 µs after a trigger frame (simulated), and it turns PEMU into an
instrument: a "timing X-ray" that sends a chip signals damaged by exact
amounts and infers how its receiver is built.

**Real hardware.** On a Basys 3 FPGA running the same RTL, [BENCH SUMMARY,
e.g. "a lab oscilloscope shows every edge of random serial data on a fixed
grid to within [2A SPREAD] ns, the scope's own decoders read PEMU's SPI, I2C
and serial, a laptop talks to it through a USB-serial adapter, and it
cloned a TV remote"]. The chip itself has not been made.

**v5.** [V5 STATUS: either "The final version replaces the latch memories
with IHP SRAM macros (512-word programs, full 1,518-byte Ethernet frames),
adds CRC-32 on chip [, a third engine] [and an on-chip neural-network
protocol classifier], and runs every v4 program unchanged." or "The entry
is v4, which is signed off; a v5 with SRAM was explored but not submitted."]

## Links

- **Repository:** https://github.com/jeddfadhley/protocol-emulator-asic
- **Write-up:** https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/writeup.md
  (web: https://jeddfadhley.github.io/protocol-emulator-asic/)
- **Ten-minute judges' tour:** https://jeddfadhley.github.io/protocol-emulator-asic/judges.html
- **Browser playground:** https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html
- **Video:** [VIDEO URL]
- **GDS / precheck CI run:** [CI RUN URL for the final layout]

## Tile size / process / sign-off

8x4 tiles, IHP SG13CMOS5L. Precheck, DRC, LVS and antenna clean.
- v4: 29,100 cells, 0.46 mm² (39% of the area), 4,096 latch bits of
  memory, about 10 mW. 50 MHz on typical silicon (+2.13 ns slack), about
  49.5 MHz at the slow corner (1.08 V, 125 °C).
- v5: [V5 CELLS], [N] IHP SRAM macros, [UTILISATION]%, [V5 TIMING]. [Only if v5 ships.]

## Protocols demonstrated

**Short:** UART, SPI (controller and device), I2C, CAN (transmit, and
receive with acknowledge), 10BASE-T Ethernet (transmit and receive),
low-speed USB (transmit and receive), JTAG, SWD, 1-Wire, PS/2, NEC
infrared, and 16 more: 27 in all. [+ STRANGER PROTOCOLS that passed]

**Long (grouped by evidence):**

| Evidence | Protocols |
|---|---|
| Real hardware (FPGA), read by outside equipment | [fill from bench: e.g. UART (scope + USB-serial adapter), SPI and I2C (scope decoders), NEC infrared (a real TV), WS2812 (a real LED strip), 10BASE-T (a laptop, if 3d works)] |
| Real hardware (FPGA), on-chip self-tests | UART, USB low-speed and 10BASE-T loopback; record and replay |
| Simulation, against device models and sigrok's decoders | all 27: SPI controller, PDM microphone, WS2812, SENT, UART TX/RX, JTAG, DShot, USB low-speed TX/RX, IrDA TX/RX, I2S, SWD, Wiegand, SD card, Ethernet TX/RX, 1-Wire, DHT22, SPI device, NEC, CAN TX, S.BUS, HDLC TX/RX, MDIO, DALI, I2C, DMX512, PS/2, LIN, rotary encoder, CAN RX with ACK |
| Written by fresh AI agents from the manual alone (stranger test) | [STRANGER RESULTS] |

Plus non-protocol uses: 640×480 VGA, music box, MIDI synthesizer.

## What is unique about it

**Short:** A proof that data cannot move an edge, and the things it makes
possible: replies at a guaranteed time, cloning unknown signals edge for
edge, and measuring how other chips are built from their timing alone.

**Long:**
1. **A timing guarantee that is proven, not just tested.** Two copies of an
   engine run the same program on different data; a solver proves that
   whenever they take the same branches, every pin changes on the same
   tick, for runs of any length. Removing any assumption makes the proof
   fail. We know of no other programmable I/O engine (RP2040 PIO, TI PRU)
   with such a proof.
2. **Constant-time conditionals in the instruction set**: a skipped
   instruction still takes its tick, so a branch costs the same either way.
3. **The timing X-ray**: because edges cannot move, PEMU can damage a signal
   by an exact amount and map where a receiver fails. In simulation it
   recovered the hidden design of 120 of 120 UARTs; outside its model
   family it said "unknown" for 59 of 80 and misnamed 21. [BENCH 2d: on
   real USB-serial chips, ...]
4. **Generalisation measured honestly**: a blind test of protocols added
   after a freeze, and a stranger test where a public random beacon picked
   ten protocols for fresh AI agents to write. [STRANGER RESULTS]
5. [v5, if the classifier ships: "an on-chip neural network that triages an
   unknown wire's protocol in about 32 µs, with retrainable weights in
   packet RAM; [ACCURACY] on held-out real captures."]

## Verification summary

**Short (about 50 words):** Formal proofs of timing non-interference and
cycle exactness; RTL compared with a separate Python model on every clock;
129 tests of real firmware against protocol device models; sigrok's
decoders agree in 26 of 26 cross-checks; 60 of 60 planted bugs caught;
126 tests pass on the routed netlist at three corners; FPGA matches the model.

**Long:**
- **Formal:** timing non-interference (unbounded, all programs), cycle
  exactness, FIFO safety, traps, DMA rules. Bounded proofs that `uart_tx`
  gives an exact 8N1 frame for every byte and `eth_tx` exact Manchester
  code for every 18-bit frame. [v5: re-proved on the SRAM design, plus a
  pad-level two-copy proof.]
- **Lockstep co-simulation:** RTL vs a separately written Python model, every
  register, pin and RAM word, every clock, about 700,000 clocks per CI run.
- **Protocol tests:** 129 tests through the chip's real SPI pins, against
  device models that enforce each protocol's own timing rules.
- **Independent decoders:** sigrok's open-source decoders, which we did not
  write, agree on all 26 cross-checks (21 protocols).
- **Mutation testing:** 60 realistic bugs planted; all 60 caught.
- **Gate level:** 126 of 129 tests pass on the routed netlist with cell
  delays at three corners at 50 MHz (the other 3 are long runs, RTL only).
- **FPGA:** on a Basys 3, the board matches the model over 18,000
  single-stepped ticks. [BENCH: lab measurements.]
- **Reproducible:** `./reproduce.sh` reruns everything except layout, FPGA
  and the superoptimiser; every number links to a CI run.

## Real-hardware testing (if asked separately)

Everything on real hardware ran on a Basys 3 FPGA with the same RTL; no
PEMU chip has been made. On the board: [BENCH SUMMARY from sittings 1–3,
one line each, with what is shown in the video]. Simulation only:
[list what remains simulation-only on submission day, e.g. the Ethernet
trigger's 9.70 µs reply, the X-ray's out-of-family numbers].

## How AI was used

**Short (about 70 words):** An AI wrote nearly everything. Claude
(Anthropic), through Claude Code, wrote the RTL, instruction set, reference
model, assembler, firmware, tests, proofs, FPGA port and documents. The
project owner, who does not write code, set the goals, made the design
decisions and ran all the real hardware. No claim rests on the AI's word:
each is checked by a proof, a test, a CI run or the board.

**Long (about 170 words):** Claude (Anthropic), working through Claude Code,
wrote the RTL, the instruction set and its spec, the Python reference model
and assembler, all firmware, the test benches, co-simulation, formal checks,
mutation testing, the FPGA port, the CI and layout settings, and the
documentation. The project owner does not write code and edited none of
these files. Their part was direction and the physical work: choosing the
goal, deciding the 8x4 allocation, the blind test, freezing and reopening
the chip, and running every test on the FPGA and in the lab. In December a
second model reviewed the entry and proposed the timing proof, record and
replay, the Ethernet trigger and the stranger test. The last features were
built by AI agents and attacked by separate sceptical AI reviewers; every
review found real problems, and claims were cut back to match the evidence.
The design treats the AI as untrustworthy: the RTL and the model are
compared on every clock, 60 planted bugs test the tests, and every number
comes from a tool. The AI's own mistakes, and what caught each, are listed
in docs/ai-usage.md.

## Known limitations (if asked)

- No silicon yet; real-hardware results are from an FPGA.
- The slow corner reaches about 49.5 MHz; Ethernet needs exactly 50 MHz, so
  needs typical conditions. [v5 numbers if it ships.]
- CAN acknowledges standard data frames only; USB is low speed and cannot
  enumerate; Ethernet is half duplex [v4: frames up to 124 bytes in, 117 out
  / v5: full-size frames].
- The X-ray misnames about a quarter of receivers outside its model family.
- Program proofs (UART, Ethernet) are bounded; the timing proof is not.

## Anything else for the judges

The fastest way in is the ten-minute tour
(https://jeddfadhley.github.io/protocol-emulator-asic/judges.html): three
things to try in the browser, and one command to rerun every check.
