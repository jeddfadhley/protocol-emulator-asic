# PEMU: protocols in firmware, timing in hardware

*An entry to the Jane Street protocol emulator ASIC competition. This page
is the write-up: the case on one screen, then one section per judging
criterion. The [ten-minute tour](judges.md) is the hands-on part: demos in
your browser and one command that reruns every check.*

![PEMU block diagram: a host talks SPI to the chip; three engines, each with its own 512 by 16 instruction SRAM, CRC-32 unit and line decoder, share a 16 by 16 multiply-accumulate unit and a 1,024 by 16 packet RAM with DMA, and drive the pins.](figures/v5-block-diagram.svg)

*The chip. One engine slice is drawn; there are three. Each engine runs its
own program from a 512-word SRAM, with a CRC unit and a line decoder that
recovers the clock from USB full-speed, 10BASE-T and CAN signals. The
engines share a multiply-accumulate unit (MAC) and a packet RAM.*

## The case in one minute

**The problem.** A protocol emulator must speak whatever it is pointed at.
Fixed silicon per protocol can't keep up, and a CPU toggling pins can't
hold timing: interrupts and caches move every edge by a varying amount.

**The idea.** Make timing the one thing the hardware guarantees, and leave
everything else to software. Every instruction takes exactly `1 + delay`
clock ticks, so a program's timing can be read off its source. The promise:
**data cannot move an edge.** Data decides *whether* a pin changes, never
*when* (except through a branch or wait the program makes on it). That is
proven on the whole chip, not just tested.

**The evidence.**

| Claim | Evidence |
|---|---|
| It runs protocols nobody designed it for | **9 of 10** randomly drawn protocols, written by fresh AI agents from the manual alone, pass the real sigrok-cli ([stranger test](#the-stranger-test)) |
| It is a finished, signed-off layout | **50 MHz** at the slow corner after routing; DRC, LVS, Tiny Tapeout precheck and gate-level test pass ([CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)) |
| It does more than move bits | An **on-chip neural network** names an unknown wire and loads its decoder, as firmware ([section 2](#a-neural-recogniser-on-a-protocol-chip)) |
| The timing promise holds | **Formal proof** at the pads of the whole chip, for every program and every input ([section 3](#3-design-and-verification)) |

**What is new:** a constant-time instruction set with hardware CRC, line
decoding, packet DMA and a shared MAC that cannot leak timing; instruments
that only exact timing allows (a timing X-ray of other chips, record and
replay, an Ethernet reply at a fixed 9.70 µs); and a method in which one
owner who does not code directed AI agents under one rule, **trust nothing
without a test** ([section 5](#5-how-it-was-built-one-owner-many-ai-agents-and-a-rule)).

**Limits, briefly.** This is a design, not a chip: it is made only if the
entry is among the four or so selected. Everything is simulation, formal
proof and layout analysis. The recogniser answers for only about half of
messy real wires. Full list: [section 6](#6-limitations).

## 1. Flexibility: new protocols without new silicon

**27 protocols** run as programs of 2 to 64 instructions. 17 of them were
written after the hardware was frozen, with no change to the chip.

| Instructions | Protocols (instructions) |
|---|---|
| 2-8 | SPI controller 2, PDM microphone 3, WS2812 4, SENT 5, UART transmit 6, JTAG 7, DShot 7, USB low-speed transmit 8, IrDA transmit 8 |
| 10-19 | USB low-speed receive 10, UART receive 11, I2S 12, SWD 13, Wiegand 13, SD card 15, Ethernet receive 15, Ethernet transmit 16, IrDA receive 16, 1-Wire 18, DHT22 19, SPI device 19 |
| 21-30 | NEC infrared 21, CAN transmit 21, S.BUS 21, HDLC receive 23, MDIO 25, DALI 26, I2C 27, DMX512 27, PS/2 29, LIN 30 |
| 37-64 | rotary encoder 37, HDLC transmit 42, CAN receive with acknowledge 64 |

On top of these: USB full-speed receive (12 Mbit/s), Ethernet with its
frame check made and checked on the chip, and line-decoded 10BASE-T and CAN receivers
(`usb_fs_rx`, `eth_tx_fcs`, `eth_rx_fcs`, `eth_rx_line`, `can_rx_line`).
Every program and its tests: [new-protocols.md](new-protocols.md).

### The stranger test

The most direct evidence that the chip can be reprogrammed for protocols
it was not designed for. The [rules](../stranger/README.md) were committed
first. On 7 December 2026 a public random beacon (drand round 34613812)
picked ten protocols from sigrok's decoder list. Each went to a fresh AI
agent, one session per protocol, with only the manual and the toolchain. A
program passes only if every required judge agrees, including the real,
unmodified sigrok-cli.

**Result: 9 of 10 pass.** The official, pre-registered run was written
against the previous revision's manual: seven plain passes; USB Power
Delivery and morse passed with the host doing one job (computing the CRC-32;
looking up each letter's dots and dashes), while all pin timing was
firmware ([sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47821435900)).
A run of the same ten on v5 also scored 9 of 10, with USB Power Delivery
now fully on the chip, its CRC-32 included
([sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47823815239)).
The tenth, swim, was not judged in either run: our stand-in judge crashes
on its decoder, a bug in our harness, not in the agent's program.

![Stranger test grid: ten protocols drawn at random. Official pre-registered run: nine of ten pass every required judge including the real sigrok-cli, USB Power Delivery and morse with host help, swim not judged because of a harness bug. Run on v5: nine of ten, USB Power Delivery with its CRC-32 on the chip.](figures/v5-stranger-grid.svg)

The agents ran on Claude Opus 5.5, deliberately not the most capable model
available (Claude Fable 5.2), a choice recorded before the draw in
[stranger/MODEL.md](../stranger/MODEL.md).

**Beyond protocols:** the same engines produce 640×480 VGA video, a music
box, a MIDI synthesizer and, on v5's three engines, a [band](band.md) (chords,
bass, melody and drums, no arpeggios) with no video or audio hardware
(simulation; [listen](listen.md)).

![A VGA frame produced by the PEMU RTL: the PEMU emu beside the words PEMU and HELLO, in green on dark blue, with a border](figures/vga-frame.png)

## 2. What the architecture makes possible

**Exact timing you can read off the source.** The complete UART
transmitter:

```
.wrap_target
    pull                    ; wait for a byte from the host (line idles high)
    set pins, 0      [7]    ; start bit: 1 + 7 = 8 ticks
bitloop:
    out pins, 1             ; next data bit onto the pin ...
    jmp x--, bitloop [6]    ; ... held for 1 + 1 + 6 = 8 ticks; X counts 8 bits
    set pins, 1      [5]    ; stop bit: 6 ticks here ...
    set x, 7                ; ... + 1 here + 1 for the pull = 8
.wrap                       ; back to the top, at no cost
```

![Animation: the UART waveforms of two different bytes, then 160 bytes drawn on top of each other; every edge falls on the same 8.64 µs grid](media/clips/promise-data-never-moves-an-edge.gif)

*Different data, different edges, same grid (simulation: the real
`uart_tx` on the reference model; 882 edges, none off the grid).*

The engines borrow shift registers, side-set and FIFOs from the RP2040's
PIO, and add what PIO lacks: wait timeouts with a trap (a hung bus is
handled on the chip), a CRC unit (any polynomial up to 32 bits), a packet
RAM with DMA, outputs that can move to the falling clock edge (10 ns
steps at 50 MHz), differential pin pairs, and constant-time conditionals.
Neither PIO nor TI's PRU comes with a proof that data cannot move its
timing. Spec: [isa.md](isa.md); tutorial: [programming.md](programming.md).

**Line decoding and a shared MAC.** Each engine has receive line decoding with clock
recovery (NRZ, NRZI, Manchester, biphase-mark, bit destuffing), so a
program sees clean bits from USB full speed, 10BASE-T or CAN. The three
engines share one 16×16 multiply-accumulate unit; one engine at a time
owns it, and its run time is proven not to depend on the data
(`formal/mac_run.sh`).

### A neural recogniser on a protocol chip

Point PEMU at an unknown
wire and it listens, turns up to 128 pulse lengths into 83 features, runs
an integer network (83-16-7, round 6's `r6_ft`) on the MAC, votes across
five windows, and either names the protocol family and loads a decoder or
says "not sure". It is engine firmware, not extra hardware: three programs
of 477, 494 and 464 of 512 words, passing the MAC between engines, with
the model and its working data filling the 1,024-word packet RAM.

![How the chip recognises a wire: run-length window of up to 128 runs, 83 features, an integer network with 83 inputs, 16 hidden and 7 outputs, then a vote over several windows; the answer is a class or not sure.](figures/v5-recogniser.svg)

![The recogniser as three programs, one per engine, using 477, 494 and 464 of 512 instruction words, sharing one multiply-accumulate unit.](figures/v5-recogniser-split.svg)

The firmware matches its reference bit for bit on all 80 test vectors on
the model, and runs clock for clock with the model on the RTL in lockstep
tests (4 of the 80 vectors run on the RTL by default; all 80 have not been
run there). On a selection set of messy real captures it is right 98.5%
of the time when it answers, and answers for 44.4% of wires, or 51.2%
with the "agree" vote rule (L1) that v5 ships
([round 7](../sw/pemu/nn/ROUND7.md)). That set was used to choose the
vote rule, so these numbers are optimistic. Sealed test sets, never
loaded during development, will be run once by 13 December.

![The v5 recogniser, step by step: listen, fingerprint, tiny network, load decoder, then the decoder confirms or the answer is "not sure"](media/clips/v5-recogniser-pipeline.gif)

### Instruments that depend on the timing promise

All tested in simulation; details in [instruments.md](instruments.md).

- **Timing X-ray.** A receiver samples each bit at moments its designer
  chose, and no datasheet gives them. PEMU sends signals damaged by exact
  amounts and maps where the receiver stops understanding; the map's
  shape gives away the design. Against PEMU's own `uart_rx` and sigrok's
  UART decoder, all of about 11,700 map cells matched the prediction. It
  recovered the hidden design of 120 of 120 simulated UARTs; of 80
  receivers outside its model family it called 59 "unknown" and misnamed
  21.

![Maps of where a glitch breaks two simulated UARTs: glitch position across, width down; blue means the byte still arrived](figures/xray-uart-glitch.png)

- **Record and replay.** `record` (12 instructions) captures any signal
  edge by edge; `replay` (11) plays it back with every interval exact to
  the clock; `replay_ir` (15) adds the 38 kHz carrier, making a learning
  infrared remote.
- **A reply at a fixed time.** `eth_trigger` hashes the start of each
  Ethernet frame as it arrives; on a match, another engine sends a
  pre-staged reply 485 clocks (9.70 µs) after the frame's last edge, in
  every simulated case, with no host involved.
- **Ethernet with no Ethernet hardware.** `eth_tx` (16 instructions)
  drives a differential pair, each mid-bit transition exactly 50 ns in
  ([ethernet.md](ethernet.md)).

![10BASE-T waveform from eth_tx: Manchester-coded preamble, start-of-frame delimiter and broadcast address on TD+ and TD-](figures/ethernet.svg)

## 3. Design and verification

| Check | What it shows |
|---|---|
| **Timing proof (formal)** | Two copies of the whole chip run the same program on different data. Whenever the program's branches and waits go the same way, every pad changes in the same half clocks in both, for every program and runs of any length (k-induction). Breaking any assumption breaks the proof (35 of 35 sanity checks). Covers the RTL, MAC included; static timing and gate-level simulation cover the layout. |
| **Programs proven against their specs** | `uart_tx` gives an exact 8N1 frame for every byte; `eth_tx` exact Manchester code, to 10 ns, for every 18-bit frame (bounded proofs). |
| **Two implementations, every clock** | The RTL and a separately written Python model agree on every register, pin and RAM word over random programs, MAC and line decoders included (about 700,000 clocks per CI run; 100 million on Verilator). |
| **Chip tests** | Real firmware against device models that enforce each protocol's own rules, through the chip's SPI pins: 146 pass, 1 skipped. |
| **Judged by code we did not write** | The stranger test's programs are judged by the real, unmodified sigrok-cli; outside tests and planted bugs check the checks ([verification](verification.md)). |
| **Layout** | Tiny Tapeout's GDS flow, precheck and gate-level test pass on the routed netlist; DRC and LVS are clean. |
| **FPGA** | Builds for the Basys 3 in CI at an estimated 58.95 MHz ([CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47826431138)); not yet loaded on the board. |

More evidence, including tests written by another company's AI from the
spec alone and mutation testing with hundreds of planted bugs, was measured
on the previous revision and is being rerun on this one: see
[verification.md](verification.md).

These checks caught real mistakes: an SPI interface that lost a byte per
read, a recorder that could capture a running signal inverted, and a
mutation script that overcounted its own score ("60 of 60" was really 59
bugs, 3 never run). Every one is listed in
[ai-usage.md](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it).
The full method is in [verification.md](verification.md).

## 4. Area: using the 8x4 tiles

<a id="6-the-chip"></a>

PEMU fills an 8x4-tile slot on IHP 130 nm (SG13CMOS5L) with four SRAM
macros: three 512×16 instruction memories and the 1,024×16 packet RAM.
After routing, placement utilisation is 61.1%, of which standard cells are
52.7%; route DRC, antenna and LVS are clean
([layout notes](v5-layout-notes.md)). The SRAM macros give each engine
512 words of program space in far less area than latches would.

![The routed v5 layout from above, rendered in 3D: gold Metal4 power straps over blue Metal3 and copper Metal2 wiring, with the four SRAM macros along the bottom edge](media/render/pemu-v5-layout-top-1200.jpg)

*The v5 layout from above (1,724 × 711 µm). Along the bottom are the four
SRAM macros: three 512×16 instruction memories and, on the right, the
taller 1,024×16 packet RAM. The vertical gold lines are the Metal4 power
straps. Rendered from the GDS of the Tiny Tapeout build with Blender on a home GPU, with
heights exaggerated
([full size](media/render/pemu-v5-layout-top-2400.jpg), and a
[3/4 view](media/render/pemu-v5-hero-2400.jpg)).*

The space is used, not just occupied. The recogniser fills 477, 494 and
464 of the engines' 512 words and all 1,024 words of the packet RAM
(model, features, votes and timestamps); a bigger network would not fit
([round 7](../sw/pemu/nn/ROUND7.md)). The emu artwork drawn in top-layer metal on the
previous revision is not yet placed in this layout; it is being fitted between the v5
power stripes.

![Slow-corner setup slack after routing: minus 7.50 nanoseconds at the start, minus 6.78 after the registered host decode and parallel line decoder, plus 2.13 nanoseconds after the early differential-pin decision, SRAM pin buffers and slow-corner repair.](figures/v5-timing.svg)

*Closing 50 MHz at the slow corner: four fixes took the worst slack from
-7.50 ns to +2.13 ns (+4.33 ns typical, +4.75 ns fast).*


[Tiny Tapeout's 3D viewer](https://jeddfadhley.github.io/protocol-emulator-asic/viewer.html)
shows the latest layout built from this repository.

## 5. How it was built: one owner, many AI agents and a rule

The owner does not write code. Claude (Anthropic), working through Claude
Code, wrote the RTL, model, firmware, tests, proofs and documents; the
owner made the decisions and ran the hardware. A second model reviewed
the entry against the judging criteria and proposed the timing proof,
record and replay, the Ethernet trigger and the stranger test. Separate
agents built v5's stages on their own branches, and sceptical reviewer
agents attacked the instruments.

An AI can write code that looks right and report results it never
produced. So the project ran on one rule: **trust nothing without a
test**, preferably one the AI did not design. In practice:

- **Independent eyes.** Another company's AI wrote tests from the spec
  alone, and sigrok's decoders, written by other people for other reasons,
  judge PEMU's output. Neither saw our code.
- **Test the tests.** Mutation testing plants bugs to show the tests
  would notice. When it showed our own script had overcounted, that was
  published and fixed.
- **Proofs where examples are not enough.** The timing promise is a
  formal proof, and each assumption is shown to be needed by breaking it.
- **Pre-registration.** The stranger test's rules were committed before a
  public random beacon chose the protocols, and the agents were fresh. The
  neural network's sealed test sets have never been loaded, and each
  training round committed its rules before it trained.
- **Reproduce from scratch.** `./reproduce.sh` reruns the tests, proofs,
  co-simulation, planted bugs and sigrok checks, and prints a table of the
  numbers in these documents. CI is the record; the numbers here cite run
  IDs.

The rule applied to good news too. "What is this wire?" was first
described as 99% right; on real captures it was 46.1%, and the documents
say so. The AI's own mistakes, and what caught each, are listed in
[ai-usage.md](ai-usage.md).

## 6. Limitations

- **No silicon.** Everything is simulation, formal proof or layout
  analysis. The chip is made only if the entry is selected.
- **Not yet on hardware.** The FPGA build passes in CI but has not been
  loaded on the board (the previous revision ran there).
- **The recogniser answers for about half of real wires**, and its 98%
  accuracy and 44.4% / 51.2% coverage come from a set used for selection.
  The locked test is pending (13 Dec). With the shipped weights, a clean
  synthetic UART line gets "not sure".
- **Protocol scope.** CAN acknowledges standard data frames only. USB
  cannot enumerate (low speed sniffs and injects; full speed receives
  only). Ethernet is half duplex; IP checksums run on the host.
- **The instruments are tested in simulation.** The X-ray misnames about a
  quarter of receivers outside its model family. The rule-based
  host-side "What is this wire?" is right on 46.1% of real capture
  windows.
- **Program proofs are bounded** (one UART frame, an 18-bit Ethernet
  frame); the timing proof is unbounded but covers the RTL, not the
  layout.
- **Some checks are being rerun:** mutation testing, the outside AI's
  tests, the sigrok cross-checks and timed gate-level simulation were
  measured on the previous revision ([verification](verification.md)).
- **Memories start undefined at power-up;** the host writes them
  before use. No outside equipment (a laptop, a sensor) has been
  connected yet.

## 7. How to try it

- **In a browser, nothing to install:** the
  [playground](playground/index.html) runs programs and shows the pins
  clock by clock (its simulator is checked against the reference model on
  every clock); the [X-ray explorer](xray-explorer/index.html) paints the
  maps live. The [ten-minute tour](judges.md) links the best examples.

![Screen recording of the playground: a message is typed, Run is pressed, engine 1 receives the text and the waveform zooms in to single bits](media/clips/playground-uart.gif)

- **Rerun every check:** `./reproduce.sh` (about ten minutes, reduced
  scale) or `./reproduce.sh --full`, in a GitHub Codespace or the dev
  container ([README](../README.md#quick-start)).
- **On an FPGA:** the Basys 3 build runs at 50 MHz (not yet loaded on the
  board); ports for ULX3S and Tang Nano 20K exist but are
  untested on boards ([fpga.md](fpga.md)).
