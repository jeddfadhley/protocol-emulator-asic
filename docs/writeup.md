# PEMU: protocols in firmware, timing in hardware

*An entry for the Jane Street protocol emulator ASIC competition. The
first page is the whole case; the sections after it follow the judging
criteria in order. For browser demos and one command that reruns the
checks, see [the ten-minute tour](judges.md).*

<!-- START -->

## The entry on one page

**What it is.** PEMU is a chip design with no protocol built in: three
small engines run short programs that drive and sample pins with timing
exact to the clock, so every protocol, including ones nobody planned for,
is firmware.

**Why it matters.** A protocol emulator has to speak whatever it is
pointed at. Fixed silicon per protocol cannot keep up, and a CPU toggling
pins cannot hold timing, because interrupts and caches make each edge late
by a varying amount. PEMU makes timing the one thing the hardware
guarantees and leaves everything else to software. Its one promise is
**data cannot move an edge**: data decides *whether* a pin changes, never
*when*, except through a branch, wait or FIFO check the program makes on
that data. This is proven, not just tested.

![PEMU v5 block diagram: a host talks SPI to the chip; three engines, each with its own 512 by 16 instruction SRAM, CRC-32 and a line decoder for USB full speed, 10BASE-T and CAN receive, share a 16 by 16 multiply-accumulate unit and a 1,024 by 16 packet RAM with DMA, and drive the pins. What v5 added over v4 is shaded pink.](figures/v5-block-diagram.svg)

*v5, the submitted design. The engine slice is drawn once and repeated
three times; its pe_line decoder reads USB full speed, 10BASE-T and CAN
receive. Pink marks what v5 added over v4: the third engine, 512-word instruction SRAMs, CRC-32, the line decoders, the shared
multiply-accumulate unit (MAC) and the larger packet RAM.*

**The headline evidence.**

| Claim | Evidence |
|---|---|
| It handles protocols it was not designed for | **Stranger test: 9 of 10.** A public random beacon drew ten protocols after the rules were committed; fresh AI agents with only the manual wrote them; the real sigrok-cli judged them. Official run (v4): 9 of 10 pass every required judge, two with host help. A separate v5 run: also 9 of 10, with USB Power Delivery now a full pass on the chip's CRC-32 ([results](../stranger/README.md#results)) |
| It is a real, signed-off layout | **v5 meets 50 MHz after full routing**, +2.13 ns slack at the slow corner (1.08 V, 125 °C). Tiny Tapeout's GDS, precheck and gate-level test pass ([run 47723215536](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)) |
| It does more than move bits | **An integer neural network on the chip** (83 inputs, 16 hidden, 7 outputs) names an unknown wire and loads its decoder, as firmware on all three engines and the shared MAC. About 98% right when it answers; it answers for about half of messy real wires ([section 2](#2-what-the-architecture-makes-possible)) |
| The timing promise holds | **Formal proofs** at the pads of the whole chip, to the half clock, for every program and every input, on the v5 RTL; the MAC's run time is proven independent of its data ([section 3](#3-design-and-verification)) |

**What is new.**

- *Architecture:* a constant-time instruction set (every instruction takes
  exactly `1 + delay` ticks; a skipped instruction still takes its tick),
  with hardware CRC, line decoding, packet DMA and a shared MAC that cannot
  leak timing.
- *Instruments that only exact timing allows:* a timing X-ray that infers
  how another chip's receiver is built from where it stops understanding
  precisely damaged signals; record and replay of any signal; an Ethernet
  reply at a fixed 9.70 µs.
- *Method:* one owner who does not write code directed AI agents under a
  single rule, **trust nothing without a test**. Another company's AI
  wrote tests from the spec; outside decoders (sigrok) judged our output;
  planted bugs tested the tests; a random draw chose the stranger test's
  protocols; the neural network's test sets stay locked until one final
  run ([section 5](#5-how-it-was-built-one-owner-many-ai-agents-and-a-rule)).

**Honest limits.** No chip has been made: it is fabricated only if the
entry is among the four or so selected. v5 has not yet run on the FPGA
board (v4 has). The recogniser answers for only about half of real wires,
and its figures are optimistic until the locked test (due 13 Dec). USB
cannot enumerate, Ethernet is half duplex, and the instruments are tested
in simulation. Results marked **(v4)** were measured on v4 and not yet
rerun on v5. Full list: [section 6](#6-limitations).

## 1. Flexibility: new protocols without new silicon

**27 protocols** run as programs of 2 to 64 instructions. 17 of them were
written after the hardware was frozen (on v4), and all 27 run unchanged
on v5.

| Instructions | Protocols (instructions) |
|---|---|
| 2-8 | SPI controller 2, PDM microphone 3, WS2812 4, SENT 5, UART transmit 6, JTAG 7, DShot 7, USB low-speed transmit 8, IrDA transmit 8 |
| 10-19 | USB low-speed receive 10, UART receive 11, I2S 12, SWD 13, Wiegand 13, SD card 15, Ethernet receive 15, Ethernet transmit 16, IrDA receive 16, 1-Wire 18, DHT22 19, SPI device 19 |
| 21-30 | NEC infrared 21, CAN transmit 21, S.BUS 21, HDLC receive 23, MDIO 25, DALI 26, I2C 27, DMX512 27, PS/2 29, LIN 30 |
| 37-64 | rotary encoder 37, HDLC transmit 42, CAN receive with acknowledge 64 |

v5 adds USB full-speed receive (12 Mbit/s), Ethernet with its frame check
made and checked on the chip, and line-decoded 10BASE-T and CAN receivers
(`usb_fs_rx`, `eth_tx_fcs`, `eth_rx_fcs`, `eth_rx_line`, `can_rx_line`).
Every program and its tests: [new-protocols.md](new-protocols.md).

**The stranger test** is the most direct evidence that the chip can be
reprogrammed for protocols it was not designed for. The
[rules](../stranger/README.md) were committed first. On 7 December 2026
the drand beacon (round 34613812) picked ten protocols from sigrok's
decoder list. Each went to a fresh AI agent, one session per protocol,
with only the manual and the toolchain. A program passes only if every
required judge agrees, including the real, unmodified sigrok-cli
([sigrok run 47821435900](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47821435900)).

![Stranger test grid: ten protocols drawn at random. Official v4 run: nine of ten pass every required judge including the real sigrok-cli, USB Power Delivery and morse with host help, swim not judged because of a harness bug. Separate v5 run: nine of ten, USB Power Delivery a full pass using the CRC-32 unit.](figures/v5-stranger-grid.svg)

| Run | Result |
|---|---|
| **Official (v4)** | 9 of 10 pass every judge. Plain passes: aud, cec, lfast, microwire, rc_encode, sda2506, seven_segment. With host help: usb_power_delivery (the host computes the CRC-32; v4's CRC unit is 16-bit) and morse (the host looks up each letter's dot-dash pattern; all timing is firmware). swim: **not judged**, because our stand-in judge crashes on its decoder (our harness bug, not the agent's program). |
| **v5, separately labelled** | 9 of 10 pass every judge ([sigrok run 47823815239](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47823815239)). usb_power_delivery is a full pass with no host help: v5's CRC unit computes the CRC-32. swim: not judged (same harness bug). |

The agents ran on Claude Opus 5.5, deliberately not the most capable model
available (Claude Fable 5.2), a choice recorded before the draw in
[stranger/MODEL.md](../stranger/MODEL.md).

**Beyond protocols:** the same engines produce 640×480 VGA video, a music
box and a MIDI synthesizer with no video or audio hardware (simulation).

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

**v5's new units.** Each engine has receive line decoding with clock
recovery (NRZ, NRZI, Manchester, biphase-mark, bit destuffing), so a
program sees clean bits from USB full speed, 10BASE-T or CAN. The three
engines share one 16×16 multiply-accumulate unit; one engine at a time
owns it, and its run time is proven not to depend on the data
(`formal/mac_run.sh`).

**A neural recogniser on a protocol chip.** Point PEMU at an unknown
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

**Instruments that depend on the timing promise** (all simulation; details
in [instruments.md](instruments.md)):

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
| **Timing non-interference (formal)** | Two copies of the whole chip run the same program on different data. Whenever the program's branches, waits and FIFO checks go the same way, each pad can change only in the same half clocks in both, for every program and runs of any length (k-induction, both clock edges modelled). Breaking any assumption breaks the proof (35 of 35 sanity checks). Passes on the v5 RTL, MAC included. It covers the RTL, not the layout. |
| **Programs proven against their specs** | `uart_tx` gives an exact 8N1 frame for every byte; `eth_tx` exact Manchester code, to 10 ns, for every 18-bit frame (bounded proofs). |
| **Judged by code we did not write** | sigrok's open-source decoders read PEMU's pins: 26 cross-checks over 21 protocols agree (v4); on every CI run the real sigrok-cli gives exactly our runner's annotations (33 of 33, v4). |
| **Tests from another company's AI** | OpenAI's ChatGPT agent, given only the public spec, wrote 180 tests; run unmodified, all pass on the RTL (v4). Its questions found 14 unclear places in the spec, now fixed ([sealed/](../sealed/README.md)). |
| **Testing the tests (v4)** | Bugs planted one at a time. Our checks catch all 59 hand-written bugs; the outside AI's tests catch 56. Of 300 bugs chosen by a tool, a pre-declared blind run caught 90.3%; five tests added afterwards raise that to 93.0%, and every bug left changes nothing visible. |
| **Two implementations, every clock** | The RTL and a separately written Python model agree on every register, pin and RAM word over random programs, MAC and line decoders included (about 700,000 clocks per CI run; 100 million on Verilator). |
| **Chip tests** | Real firmware against device models that enforce each protocol's own rules, through the chip's SPI pins: on v5, 146 pass and 1 is skipped. |
| **Layout** | v5: Tiny Tapeout's gate-level test passes on the routed netlist. v4: all 144 tests passed with real cell delays at three corners. |
| **Hardware** | v4 on a Basys 3 FPGA matches the model register for register over 18,000 single-stepped ticks (v4). v5 builds for the Basys 3 in CI with 58.95 MHz estimated ([run 47826431138](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47826431138)), but has not yet been loaded on the board. |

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
([layout notes](v5-layout-notes.md)). v4 used latch memories of 64 words;
the macros give each engine eight times the program space.

The space is used, not just occupied. The recogniser fills 477, 494 and
464 of the engines' 512 words and all 1,024 words of the packet RAM
(model, features, votes and timestamps); a bigger network would not fit
([round 7](../sw/pemu/nn/ROUND7.md)). The emu sits in top-layer metal in
a corner nothing else needed.

![Slow-corner setup slack after routing: minus 7.50 nanoseconds at the start, minus 6.78 after the registered host decode and parallel line decoder, plus 2.13 nanoseconds after the early differential-pin decision, SRAM pin buffers and slow-corner repair.](figures/v5-timing.svg)

*Closing 50 MHz at the slow corner: four fixes took the worst slack from
-7.50 ns to +2.13 ns (+4.33 ns typical, +4.75 ns fast).*

![The PEMU emu, drawn in metal on the chip's own layout: an emu, a sun, an egg and the letters PEMU](figures/chip-art.jpg)

[Tiny Tapeout's 3D viewer](https://jeddfadhley.github.io/protocol-emulator-asic/viewer.html)
shows the latest layout built from this repository. There is no labelled
v5 render yet; [layout.jpg](figures/layout.jpg) shows v4.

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

- **No silicon.** Everything is simulation, formal proof, FPGA (v4) or
  layout analysis. The chip is made only if the entry is selected.
- **v5 has not run on hardware.** Its FPGA build passes in CI; it has not
  been loaded on the board.
- **The recogniser answers for about half of real wires**, and its 98%
  accuracy and 44.4% / 51.2% coverage come from a set used for selection.
  The locked test is pending (13 Dec). With the shipped weights, a clean
  synthetic UART line gets "not sure".
- **Protocol scope.** CAN acknowledges standard data frames only. USB
  cannot enumerate (low speed sniffs and injects; full speed receives
  only). Ethernet is half duplex; IP checksums run on the host.
- **The instruments are tested in simulation.** The X-ray misnames about a
  quarter of receivers outside its model family. The rule-based
  "What is this wire?" (v4, host side) is right on 46.1% of real capture
  windows.
- **Program proofs are bounded** (one UART frame, an 18-bit Ethernet
  frame); the timing proof is unbounded but covers the RTL, not the
  layout.
- **Some checks are v4 only:** mutation testing, the outside AI's tests,
  the sigrok cross-checks and timed gate-level simulation have not yet
  been rerun on v5.
- **v5's memories start undefined at power-up;** the host writes them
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
- **On an FPGA:** the Basys 3 build runs at 50 MHz (v4 tested on the
  board; v5 not yet); ports for ULX3S and Tang Nano 20K exist but are
  untested on boards ([fpga.md](fpga.md)).
