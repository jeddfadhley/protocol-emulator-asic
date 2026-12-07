# PEMU: protocols in firmware, timing in hardware

*An entry to the Jane Street protocol emulator ASIC competition: the whole
case in one scroll, with links to the detailed pages.*

**Try it first, nothing to install:** run programs in the
[playground](playground/index.html), paint timing maps in the
[X-ray explorer](xray-explorer/index.html), or take the
[ten-minute tour](judges.md).

<a id="the-case-in-one-minute"></a>

## The promise, proven

A protocol emulator must speak whatever it is pointed at. Fixed silicon per
protocol can't keep up, and a CPU toggling pins can't hold timing:
interrupts and caches move every edge by a varying amount.

PEMU makes timing the one thing the hardware guarantees and leaves
everything else to software. Every instruction takes exactly `1 + delay`
clock ticks, so a program's timing can be read off its source. The promise:
**data cannot move an edge.** Data decides *whether* a pin changes, never
*when* (except through a branch or wait the program makes on it).

![Animation: the UART waveforms of two different bytes, then 160 bytes drawn on top of each other; every edge falls on the same 8.64 µs grid](media/clips/promise-data-never-moves-an-edge.gif)

*Different data, different edges, same grid (simulation: the real
`uart_tx` program on the reference model; 882 edges, none off the grid).*

This is **proven**, not just tested: a solver shows it for the whole chip,
at its pins, for every program and every input
([the proof](#formal-methods), [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47858421343)). Here is the complete
UART transmitter behind the animation:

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

<a id="1-flexibility-new-protocols-without-new-silicon"></a>

## Flexibility: new protocols without new silicon

<a id="the-stranger-test"></a>

### Ten random protocols, written by strangers

![How the stranger test works: rules committed first, a public random beacon picks ten protocols, fresh AI agents write one program each from the manual alone, two judges decode the pins, and everything is published.](figures/v5-stranger-flow.svg)

**How it works.** The [rules](../stranger/README.md) were committed first.
At 18:30 UTC on 7 December 2026 a public random beacon (drand, a randomness
service nobody can predict) picked ten protocols from the list of sigrok's
decoders. sigrok is an open-source logic-analyser project; its decoders
were written by other people. Each protocol went to a fresh AI agent, one
session each, with only the chip's manual and the toolchain. A program passes
only if the decoder shows every test message, with no warnings.

**Result: 10 of 10 random protocols, sigrok-confirmed (on the reference model).** Every program passes every required judge, including the real, unmodified sigrok-cli ([sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47897966685)). All ten programs make
every signal themselves: the host only loads them and feeds data. That
includes FlexRay, a 10 Mbit/s car network that needs two checksums (CRCs),
both computed on the chip. Before the draw we predicted 7 to 10, most
likely 8 or 9 ([prediction](../stranger/PREDICTION2.md)).

Rerun on the chip's RTL: 18 of 20 also pass; two (lfast, FlexRay) need a faster host link than the real SPI port, a limit of our test bench, now fixed for future tests ([rule 8 reruns](../stranger/README.md#rule-8-reruns-on-the-rtl)).

![Stranger test 2 grid: ten protocols drawn at random on 7 December 2026, with their instruction counts; all ten pass every judge, the real sigrok-cli included, with no host help.](figures/v5-stranger-grid.svg)

Grades, transcripts, audit and what the agents found unclear in the manual:
[stranger test results](../stranger/README.md#results-of-test-2). The
agents ran on Claude Opus 5.5, deliberately not the most capable model
available ([stranger/MODEL2.md](../stranger/MODEL2.md)).

An earlier pre-registered run, on the previous revision, scored 9 of 10;
the tenth (swim) was blocked by a bug in our judging harness and passes
every judge once fixed
([follow-up](../stranger/README.md#follow-up-2026-12-07-swim-judged-after-fixing-a-harness-bug)).

### The whole sigrok catalogue

A sweep of every protocol in sigrok's decoder list is **in progress**; its
results will appear here when it is finished.

### 27 protocols built in

**27 protocols** run as programs of 2 to 64 instructions. 17 of them were
written after the hardware was frozen, with no change to the chip.

![How a protocol becomes a program: the protocol's rules become a short assembly program, the assembler makes 16-bit words, the host loads them over SPI into an engine, and the engine drives every edge on its clock tick.](figures/v5-protocol-flow.svg)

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

**Beyond protocols:** the same engines produce 640×480 VGA video, a music
box, a MIDI synthesizer and a three-engine [band](#the-band), with no video
or audio hardware (simulation).

![A VGA frame produced by the PEMU RTL: the PEMU emu beside the words PEMU and HELLO, in green on dark blue, with a border](figures/vga-frame.png)

## How it works

![PEMU block diagram: a host talks SPI to the chip; three engines, each with its own 512 by 16 instruction SRAM, CRC-32 unit and line decoder, share a 16 by 16 multiply-accumulate unit and a 1,024 by 16 packet RAM with DMA, and drive the pins.](figures/v5-block-diagram.svg)

*The chip. One engine slice is drawn; there are three. Each engine runs its
own program from a 512-word SRAM, with a CRC unit and a line decoder that
recovers the clock from USB full-speed, 10BASE-T and CAN signals. The
engines share a multiply-accumulate unit (MAC) and a packet RAM.*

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

**Program it in your browser.** The [playground](playground/index.html)
runs programs and shows the pins clock by clock; its simulator is checked
against the reference model on every clock.

![Screen recording of the playground: a message is typed, Run is pressed, engine 1 receives the text and the waveform zooms in to single bits](media/clips/playground-uart.gif)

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

![Screen recording of the X-ray explorer painting both maps live; the counter of cells matching the prediction reaches 2,790 of 2,790](media/clips/xray-paint-live.gif)

*The [X-ray explorer](xray-explorer/index.html) painting a receiver's map
live in the browser (simulation). Open it and move the sliders.*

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

<a id="3-design-and-verification"></a>

## Verification

PEMU is checked in three ways, under the headings the judges use. Every
row below is a result on the submitted design, with a link to where it
is shown. Full method and limits: [verification.md](verification.md).

![Three kinds of verification on one chip: formal methods (timing proof at the pads; engine, FIFO and DMA proofs; programs against their specs), constrained random testing (lockstep co-simulation, coverage gates, random memory start-up) and AI-assisted verification (the outside AI's tests, the stranger test judged by sigrok, sceptical reviewer agents), all resting on the layout checks.](figures/v5-verification-layers.svg)

### Formal methods

A formal proof uses a solver to show that a property holds for **every**
input, not just the ones a test tried.

| Tool or technique | What it checks | Result | Link |
|---|---|---|---|
| Timing proof at the pads (`formal/ni_pad.sh`) | Two copies of the whole chip run the same program on different data: every pad changes in the same half clocks in both, unless the program branches or waits on that data. Any program, runs of any length | Pass; 44 of 44 sanity checks (each assumption broken on purpose) make it fail, so each is needed | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47858421343), [proof](verification.md#at-the-pads-on-the-whole-chip-formalni_padsh) |
| Engine, FIFO and DMA proofs (`formal/run.sh`) | Every instruction takes exactly `1 + delay` ticks; FIFOs never overflow and keep order; DMA never collides with the host | Pass, in every reachable state (k-induction) | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47643074279), [details](verification.md#4-formal-proofs-formalrunsh) |
| Shared MAC (`formal/mac_run.sh`) | A multiply-accumulate run takes the same time whatever the numbers | Pass, unbounded | [details](verification.md#v5-stage-3-shared-mac-and-the-on-chip-recogniser-branch-v5-c) |
| Programs against their specs (`formal/prog/run.sh`) | Eight shipped programs (`uart_tx`, `eth_tx` to 10 ns, `ws2812`, `spi_master`, `uart_rx`, `i2c_master`, `irda_tx`, `sent_rx`) give exactly their protocol for any data | Pass (bounded: one frame or a few bytes); every planted bug in each program is caught | [details](verification.md#a-shipped-program-against-its-protocols-spec-formalprogrunsh) |

### Constrained random testing

The RTL (the chip's design) and a separately written Python model run side
by side on random programs and random traffic, and are compared on every
clock.

| Tool or technique | What it checks | Result | Link |
|---|---|---|---|
| Lockstep co-simulation (`test/test_cosim.py`) | Every register, pin and RAM word of the RTL against the model, over random programs, MAC and line decoders included | Pass: 150 random seeds × 3,000 clocks plus directed programs, about 700,000 compared clocks per run | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47643074279), [details](verification.md#2-lockstep-co-simulation-testtest_cosimpy) |
| Coverage gates | The random run fails unless every opcode and 34 named situations (DMA in both directions on all channels, half-clock pin writes, MAC commands, page jumps, CRC-32 steps…) actually happened | Pass | [the gates](../test/test_cosim.py) |
| Random memory start-up | Real memory powers up holding junk: the chip, firmware and host must not depend on zeros | Pass: model 713/713, lockstep 8/8, chip tests 147/147 with random and with unknown (X) memories | [details](verification.md#memories-at-power-up-random-and-x-test-mode-2026-12-06-branch-v5-meminit) |
| Chip tests | Real firmware against device models that enforce each protocol's rules, through the chip's SPI pins | 146 pass, 1 skipped | [details](verification.md#3-protocol-scenarios-swpemuscenariospy) |
| Planted bugs (mutation testing) | Would the tests notice a bug? Every planted RTL bug in CI must be caught | Pass in CI; the full campaigns (59 hand-written, 300 tool-chosen bugs) are being rerun on the submitted design | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47643074279), [details](verification.md#5-mutation-testing-testmutatepy) |

### AI-assisted verification

Claude wrote both the chip and its tests, so they could share blind
spots. These checks bring in code and judges we did not write.

| Tool or technique | What it checks | Result | Link |
|---|---|---|---|
| Stranger test | Fresh AI agents write protocols drawn at random; sigrok's decoders, written by other people, judge the pins | 10 of 10 pass every required judge, real sigrok-cli included, no host help ([sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47897966685)) | [results](../stranger/README.md#results-of-test-2) |
| Outside AI's tests | OpenAI's ChatGPT agent wrote 180 tests from the public spec alone, never seeing our code | 164 of 180 pass on the RTL, unchanged; the model gives the same verdict on all 180. Each of the 16 failures is a documented change from the spec the tests were written for (for example a wider RAM address), not a bug | [details](verification.md#outside-tests-written-from-the-spec-alone-sealed) |
| Sceptical reviewer agents | Separate agents attacked the instruments' claims; every AI mistake found is listed with what caught it | Published | [AI usage](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it) |
| Sealed test sets for the neural recogniser | Captures never loaded during development, run once at the end | Scheduled for 13 December; not yet run | [recogniser results](../sw/pemu/nn/ROUND7.md) |

### Layout and reproduction

| Tool or technique | What it checks | Result | Link |
|---|---|---|---|
| Tiny Tapeout GDS flow, precheck, gate-level test | The routed layout is buildable, follows the shuttle's rules, and the chip tests pass on its netlist | Pass; DRC and LVS clean; 50 MHz at the slow corner with 2.13 ns to spare | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536) |
| Timed gate-level simulation | The chip tests with the layout's real wire and cell delays, at three corners | Being rerun on the submitted design | [details](verification.md#timed-gate-level-simulation-testsdfmk) |
| Reproduce from scratch (`./reproduce.sh`) | Reruns the tests, proofs, co-simulation, planted bugs and sigrok checks, and prints the numbers in these documents | Pass | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47708336149) |
| FPGA (Basys 3) | The design builds for a real FPGA | Builds at an estimated 58.95 MHz; not yet loaded on the board | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47826431138) |

Live status of every CI workflow: [CI status](ci-status.md).

## The band

Three engines play together: chords on one, bass and melody on another,
drums on the third. The host computes the notes' edges; the chip plays
them exact to 1 µs and synthesises the drums itself. Everything here is
**simulation**, rendered from the reference model's pins
([how the band works](band.md)).

<div class="listen">
<audio id="sg-band" controls preload="none" data-title="Smooth Grooves" src="media/audio/smooth-grooves-band.mp3"></audio>
<div data-band="smooth-grooves" data-audio="sg-band"></div>
</div>

<script src="midi/band-smooth-grooves.js"></script>
<script src="midi/band-viz.js"></script>
<script>PemuBand.attachAll();</script>

<a id="a-neural-recogniser-on-a-protocol-chip"></a>

## What is this wire?

Point PEMU at an unknown wire and it listens, turns up to 128 pulse
lengths into 83 features, runs a small integer neural network (83 inputs,
16 hidden, 7 outputs) on the shared multiply-accumulate unit, votes across
five windows, and either names the protocol family and loads a decoder or
says "not sure". It is firmware, not extra hardware: three programs of
477, 494 and 464 of 512 words, with the model and its working data filling
the 1,024-word packet RAM.

![The recogniser, step by step: listen, fingerprint, tiny network, load decoder, then the decoder confirms or the answer is "not sure"](media/clips/v5-recogniser-pipeline.gif)

**The honest numbers.** The firmware matches its reference bit for bit on
all 80 test vectors on the model, and runs clock for clock with the model
on the RTL in lockstep (4 of the 80 vectors run on the RTL by default). On
a set of messy real captures it is right 98.5% of the time when it
answers, and answers for 44.4% of wires, or 51.2% with the vote rule it
ships. That set was used to choose the vote rule, so these numbers are
optimistic. **The sealed final test**, on captures never loaded during
development, is pending: it runs once, by 13 December
([recogniser results](../sw/pemu/nn/ROUND7.md)).

![How the chip recognises a wire: run-length window of up to 128 runs, 83 features, an integer network with 83 inputs, 16 hidden and 7 outputs, then a vote over several windows; the answer is a class or not sure.](figures/v5-recogniser.svg)

<a id="4-area-using-the-8x4-tiles"></a><a id="6-the-chip"></a>

## Chip and area

PEMU fills an 8x4-tile slot on IHP 130 nm (SG13CMOS5L) with four SRAM
macros: three 512×16 instruction memories and the 1,024×16 packet RAM.
After routing, placement utilisation is 61.1%, of which standard cells are
52.7%; route DRC, antenna and LVS are clean
([layout notes](v5-layout-notes.md)). The SRAM macros give each engine
512 words of program space in far less area than latches would.

![The routed layout from above, rendered in 3D: gold Metal4 power straps over blue Metal3 and copper Metal2 wiring, with the four SRAM macros along the bottom edge](media/render/pemu-v5-layout-top-1200.jpg)

*The layout from above (1,724 × 711 µm). Along the bottom are the four
SRAM macros: three 512×16 instruction memories and, on the right, the
taller 1,024×16 packet RAM. The vertical gold lines are the Metal4 power
straps. Rendered from the GDS of the Tiny Tapeout build with Blender on a home GPU, with
heights exaggerated
([full size](media/render/pemu-v5-layout-top-2400.jpg), and a
[3/4 view](media/render/pemu-v5-hero-2400.jpg)).*

The space is used, not just occupied. The recogniser fills 477, 494 and
464 of the engines' 512 words and all 1,024 words of the packet RAM
(model, features, votes and timestamps); a bigger network would not fit
([recogniser results](../sw/pemu/nn/ROUND7.md)). The emu artwork drawn in top-layer metal on the
previous revision is not yet placed in this layout; it is being fitted between the
power stripes.

![Slow-corner setup slack after routing: minus 7.50 nanoseconds at the start, minus 6.78 after the registered host decode and parallel line decoder, plus 2.13 nanoseconds after the early differential-pin decision, SRAM pin buffers and slow-corner repair.](figures/v5-timing.svg)

*Closing 50 MHz at the slow corner: four fixes took the worst slack from
-7.50 ns to +2.13 ns (+4.33 ns typical, +4.75 ns fast).*


[Tiny Tapeout's 3D viewer](https://jeddfadhley.github.io/protocol-emulator-asic/viewer.html)
shows the latest layout built from this repository.

![What fills the tile: three instruction SRAMs 11.1%, the packet RAM 6.5%, logic and wiring 82.4%](figures/v5-area.svg)

<a id="5-how-it-was-built-one-owner-many-ai-agents-and-a-rule"></a>

## How it was built: one owner, many AI agents and a rule

The owner does not write code. Claude (Anthropic), working through Claude
Code, wrote the RTL, model, firmware, tests, proofs and documents; the
owner made the decisions and ran the hardware. A second model reviewed
the entry against the judging criteria and proposed the timing proof,
record and replay, the Ethernet trigger and the stranger test. Separate
agents built the chip's stages on their own branches, and sceptical reviewer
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

**The bug ledger.** Real mistakes, and the check that caught each (the
full list of 30 is in [ai-usage.md](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it)):

| Mistake | Caught by |
|---|---|
| The first SPI interface lost one byte per read | the UART receive test run over the chip's real SPI pins |
| The model and RTL disagreed on when an instruction sees the timestamp | the lockstep co-simulation |
| Four of five protocols added after the freeze had bugs (PS/2, SWD, CAN, infrared) | device models that check each protocol's timing rules |
| A comparison off by one would have passed every test | mutation testing (a planted bug survived); a boundary test was added |
| A reset test only worked with zero delays | the timed gate-level simulation |
| The recorder could capture a running signal inverted | a sceptical AI reviewer; a regression test now covers every start phase |
| The mutation script overcounted its own score ("60 of 60" was 59, with 3 never run) | an agent review of the script |

<a id="6-limitations"></a>

## Limits

- **No silicon.** Everything is simulation, formal proof or layout
  analysis. The chip is made only if the entry is selected.
- **Not yet on hardware.** The FPGA build passes in CI but has not been
  loaded on the board.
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
- **Program proofs are bounded** (one frame or a few bytes each); the
  timing proof is unbounded but covers the RTL, not the layout.
- **Some checks are being rerun on the submitted design:** the full mutation campaigns, the sigrok cross-checks and timed gate-level
  simulation ([verification](verification.md)).
- **The stranger programs were judged on the reference model.** On the
  chip's RTL, 18 of 20 also pass; lfast and FlexRay need a faster host link
  than the real SPI port ([rule 8 reruns](../stranger/README.md#rule-8-reruns-on-the-rtl)).
  The FPGA rerun has not been done.
- **Memories start undefined at power-up;** the host writes them
  before use. No outside equipment (a laptop, a sensor) has been
  connected yet.

<a id="7-how-to-try-it"></a>

## How to try it

- **In a browser, nothing to install:** the
  [playground](playground/index.html) and the
  [X-ray explorer](xray-explorer/index.html); the
  [ten-minute tour](judges.md) links the best examples.
- **Rerun every check:** `./reproduce.sh`
  ([what it runs, how long, what passing looks like](judges.md#verify-it-yourself)),
  in a GitHub Codespace or the dev container ([README](../README.md#quick-start)).
- **On an FPGA:** the Basys 3 build runs at 50 MHz (not yet loaded on the
  board); ports for ULX3S and Tang Nano 20K exist but are untested on
  boards ([fpga.md](fpga.md)).
