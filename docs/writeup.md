<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition. It is the story, in the owner's first person:
at most 2,500 words as a reader sees them, tables included, and no sentence in the opening (everything above
"How it works") longer than 25 words (tools/selfcheck.py checks the opening and the prose count).
Rules: private/drafts/WRITING-GUIDE.md. Caveats have one home here: "What it does not do". Records, run tables and the
long limits list live in docs/verification.md.
Numbers are sitenums values; tools/selfcheck.py checks the numbers, not the wording.
The site promotes the first figure to an interactive comparison. Keep the board, hardware, limits and reproduction
anchors stable. tools/readme_literal.py and the repro-check workflow run the "Check it yourself" install lines,
the "Once" line and the table literally. docs/figures/make_writeup_figures.py draws the wu-*.svg files.
-->

# Chronium: a verified protocol emulator that keeps time

A protocol is a timing agreement. A UART receiver samples the wire at set times. If a 1 takes longer to send than a 0, the receiver can misread a bit.

I wanted to switch protocols by loading a program and still predict pin timing. Chronium has three programmable engines, laid out for IHP 130 nm and tested on an FPGA board.

Each instruction takes a fixed time plus any wait. If branches and waits ignore the data, the program fixes when a pin can change. A solver proves the hardware keeps this for runs of any length. The assembler checks which programs meet the condition. Of the 48 shipped programs that drive pins, 17 qualify.

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*Both programs send `0x55` and `0x0F` in simulation. Branching on each bit delays some edges. The shipped UART transmitter keeps the same schedule for both bytes.*

To test flexibility, fresh AI agents wrote transmitters for protocols and measurements new to Chronium. On the Python model, 49 of 50 sigrok decoders accepted their waveforms after retries. The agents could read the decoder source. Agents without it later wrote receivers for 8 drawn protocols. All 8 passed.

**Latest results, 14–15 December.** In [Round 5](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/ROUND5-RESULTS.md), 65 of 68 blind transmitters passed every judge. Programs for [64 real-world protocols](protocol-coverage.md) have passed on the RTL. [Later rounds](verification.md#later-rounds) cover another vendor’s agents and invented protocols. One engine’s [live reload](../test/board/declarations/2026-12-14-swap3.md#simulation-evidence-before-the-run) was replayed on the RTL.

## How it works

A host loads programs over SPI. The three engines share pins and can run different protocols simultaneously. Each holds 512 instructions.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

*Each engine has its own CRC unit and line decoder. All three share packet memory.*

Like the RP2040’s [programmable I/O](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf), Chronium gives instructions predictable timing. At 50 MHz a **clock** lasts 20 ns. A **tick** lasts `CLKDIV + 1` clocks. Each instruction takes `1 + delay` ticks plus any wait.

Here’s the entire [UART transmitter](../sw/programs/uart_tx.pasm). The host sets the line high and `x` to 7. Then `pull` waits for a byte. Brackets specify extra ticks.

```
.wrap_target
    pull                    ; next byte
    set pins, 0      [7]    ; start bit
bitloop:
    out pins, 1             ; data bit
    jmp x--, bitloop [6]
    set pins, 1      [5]    ; stop bit
    set x, 7
.wrap
```

`set` holds the start bit low for eight ticks. Each data bit takes one tick for `out` and seven for `jmp`. The jump tests the counter, so a 1 takes as long as a 0.

For the stop bit, `[5]` gives `set pins` six ticks. If another byte is ready, `set x` and `pull` add one each, making eight.

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*At five clocks per tick, bit 3 starts at tick 33, or 3.30 µs after the engine takes the byte.*

A **pin write** sets the level. An **edge** occurs only when that level changes. Substituting `0x0F` for `0x55` removes six edges. The rest stay put.

![Flow diagram: a program goes into the timing tool in the assembler. Not flagged, 17 of 48: no branch or wait reads data, so data cannot move an edge. Flagged, 31 of 48: the tool names each line where data can move an edge](figures/wu-timing-flow.svg)

*A flag marks a decision to check. The program may be correct.*

Try the UART program with Python 3.12. The [timing rule](isa.md#21-ticks-and-timing) predicts writes at ticks 1, 9, 17 and so on through 73. The listing ends with `not flagged`.

```
git clone https://github.com/jeddfadhley/protocol-emulator-asic && cd protocol-emulator-asic/sw
python3 -m pemu.asm --timing programs/uart_tx.pasm
```

[Instruction manual](isa.md#overview) · [PIO comparison](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) · [Every program](new-protocols.md#every-program-with-its-size)

## The nine protocols in the brief

<a id="named-protocols"></a>

On a Basys 3 FPGA, Chronium [exchanged data with real devices](#what-it-does-not-do) over all nine protocols. All nine run in simulation. The chip awaits fabrication.

![Nine tiles, one per protocol in the brief, each with its peer device, a one-line result and one square per 14 December run of record. UART, XIAO RP2040 and CP2102: transmit passed at all 3 rates; receive passed at the 2 lower rates and FAILed at 1.56 MBd; runs: harness fault, harness fault, harness fault, pass (two host-link timeouts and one board unplugged from USB). SPI, Pico: controller FAIL, then passed on rerun 2; harness fault, FAIL, pass, pass. I²C, SGTL5000 and RP2040: both devices answered (10 Dec). USB, a Mac: typed into a Mac (10 Dec). Ethernet, XIAO: lwIP answered 10 of 10 pings (10 Dec). JTAG, ESP32: passed once scans were split; pass, FAIL, FAIL, FAIL, pass. SWD, RP2040: port IDs and a boot ROM word, first run; pass. PS/2, PIC24 bridge: FAIL (typo, LED errors), passed on rerun 2; harness fault, FAIL, pass. CAN, Teensy FlexCAN and TI C2000: transmit FAIL, then passed; receive passed from a Teensy and from a C2000; FAIL, FAIL, FAIL, pass, FAIL, FAIL, pass, pass, pass.](figures/wu-nine-real.svg)

Full table with evidence links: [bench page](https://jeddfadhley.github.io/protocol-emulator-asic/bench.html) · [lab record](lab-2026-12-14.md)

Chronium did not write target memory over JTAG or SWD.

PS/2’s result of record is a [FAIL](lab-2026-12-14.md#row-7-usb-keyboard-through-the-pic24-bridge). The first rerun had a typo and an unexplained LED fault. The second rerun passed.

“No” means the tool cannot rule out data moving an edge. It [shows where](timing-table.md) in each of the 31 flagged programs.

## Can it run protocols nobody wrote for it?

The 50 new targets comprised 43 protocols and 7 measurement decoders. Agents rewrote 18 existing transmitters. No counted attempt saw a matching program, though the manual's worked example sends UART.

A Dreamcast controller’s [Maple Bus frame](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus) ends with the XOR of its bytes. Chronium has no XOR instruction. The agent set the CRC polynomial to x⁸ + 1. The CRC unit then computed XOR.

![A fresh AI agent writes a transmitter using the manual, examples and decoder source. Sigrok decodes 67 of 68 on the model and 65 on the RTL. Both judges pass 21 of 37 on the board in Round 7c.](figures/wu-blind-flow.svg)

*RTL means the Verilog design. The analyser could capture 37 transmitters.*

| Where the transmitters ran | New 50 | Rewritten 18 | All 68 |
|---|---|---|---|
| Python model, first attempt | 42 | 18 | 60 |
| Python model, after retries | 49 | 18 | 67 |
| RTL through the SPI pins | 47 | 18 | 65 |
| FPGA board, both judges, Round 7c | 12 of 26 | 9 of 11 | 21 of 37 |

I [excluded five passes](verification.md#blind-tests-rounds-and-counts) after agents read shared files. Fresh agents redid those and two unsuccessful attempts. Two passes used host help. Two used slower clocks.

The 47 new RTL successes include `ir_irmp`, excluded from the model score. That leaves 46 new targets that passed both. SPI fed FlexRay and LFAST too slowly. DCF77 missed its first minute marker at 10 kHz.

In Round 6 the FPGA board ran 37 unchanged transmitters against a prediction of 31 passes. A pass required the stand-in and sigrok-cli. The first decoded 19 waveforms and rejected 14. Another 4 hit faults in the rig. Each host read took 16 ms. Transmitters [ran out of data mid-frame](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/ROUND6-BOARD-RESULTS.md) for 6 of the 9 predicted passes that failed.

| Round | Host read | Attempts run | Judges | Score | Harness faults |
|---|---|---|---|---|---|
| [6](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/ROUND6-BOARD-RESULTS.md) | 16 ms | 37 | Stand-in only | 19/37 | 4 |
| [7c](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/lab-2026-12-14.md#round-7c) | 1 ms | 37 | Both | 21/37 | `counter`, `spdif`, `stepper_motor` |
| [7d](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/lab-2026-12-14.md#round-7d) | 1 ms | 35 | Both | 27/37 | `counter`, `stepper_motor` |

Claude’s bench instructions omitted the input grounds in 7c. I grounded the inputs for the partial rerun in 7d. I did not rerun `i2c` or `wiegand`. All six failures in 7d [matched the prediction](https://github.com/jeddfadhley/protocol-emulator-asic/blob/a8853688/stranger/ROUND7-BOARD.md#prediction).

I [published receiver rules](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/RECEIVE-PREREG.md) before a random draw of 8 protocols. [All 8 first hand-ins](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/RECEIVE-RESULTS.md) exactly decoded a hidden, timing-varied signal on the model and [RTL](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48807536113). I predicted 3.

[All 68 decoders](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [RTL rerun](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059)

## Measured on an FPGA board

Once data arrived, how closely did the pins follow the program?

### A scope and real devices (10 December)

At a university lab I compared two programs on an oscilloscope. Persistence kept every trace visible, so any UART edge between bit boundaries would leave a mark.

![Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between](figures/scope-grid.svg)

*Redrawn from one session. The flagged tone program produces irregular edges. The UART trace stays on its 8.64 µs grid at 54 clocks per tick.*

A separate [probe](board-probe.md) checked whether host traffic delayed a **reflex**, a program that answers an input edge.

![Three histograms of the reflex delay on the board, with no traffic, with the host busy talking to the chip, and with the host rewriting a program. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The predicted band is one clock (20.0 ns) wide, drawn with an extra 5 ns for sampling. During program writes, 8 of 20,000 responses came one clock later, as the [proof](../formal/lat_reflex.v) allows.*

A Mac recognised the board as a [USB keyboard](../test/board/2026-12-10-usb-keyboard-mac-session/README.md) and accepted every key report. Host software supplied descriptors and key codes. One engine handled the wire protocol.

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Typed by Chronium. [Clip](media/board/usb-keyboard-mac.mp4)*

### Two protocols at once

One engine received DMX512 lighting data while another drove a WS2812 LED strip. With the host idle after setup, the programs fixed the delay from input to output at 1,982 to 1,988 clocks. The original formula counted one clock too many and was [corrected](bridge.md). Across 5,000 FPGA frames the probe recorded 39.655 to 39.775 µs. It checked edge timing, not LED colours.

[Lab results](verification.md#lab-session-10-december-every-result) · [Bench logs](../test/board/2026-12-10-lab/README.md)

### Not only protocols

Three engines share the multiply-add unit to run a small neural network that sorts unknown wires into six line-code families, matching the reference [bit for bit](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48981304254) in simulation. Under a rule [published first](https://github.com/jeddfadhley/protocol-emulator-asic/blob/7fc05bb4/sw/pemu/nn/ROUND8-FRESH4.md), the first version got 6 of its 11 answers right on unseen wires. A [rebuild](https://github.com/jeddfadhley/protocol-emulator-asic/blob/cb6ce5dc/sw/pemu/nn/ROUND9.md) names 28% of wires correctly, with 97% of its answers right, a cross-validated estimate.

![The recogniser's network drawn from its real weights: 83 feature inputs on the left, 16 hidden units in the middle and 7 answer nodes on the right (NRZ, Manchester, pulse, PWM bit, one-wire, periodic, not sure). Every line is one real weight, pink for positive and lavender for negative, fainter for smaller](figures/wu-neural-net.svg)


## What is claimed, and how it is checked

A scope can catch a late edge. It can’t try every message.

| Claim | How it is checked, and the result |
|---|---|
| Data cannot move a pin change to another clock tick | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) for runs of any length, on all 15 protocol output pins. A solver compares two whole chips with different data. Their host accesses, branches and waits must agree. On the routed netlist with wire delays, data [moved no edge](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/gl-claim.md) |
| The timing tool sorts programs correctly | Tested, not proved. All 210,925 edges of shipped programs fell on a tick the tool listed. A bounded search tried 3,738,048 program variants. The tool passed 2,384,378 variants, and data changed the timing of [none](timing-soundness.md). It left 52,992 unfinished and not passed. The rest were flagged or write no pins |
| One engine's instructions follow the manual | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) tick by tick, for any instruction word. Host accesses, tick scheduling and the shared core are outside the proof |
| The RTL core equals the Python model | [Equal on every clock](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) of 20 million random clocks. The bench bypasses SPI, and both were written from one spec |
| The gates and the layout equal the RTL | [Equal](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) at 2,813 comparison points. The GDS layout [matches the gates](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299) |
| The gates work with delays | Chip tests with cell delays, memories untimed, long bit-error tests excluded. At 50 MHz, [178 of 178](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) pass at three corners. Later runs have 3 more tests. At [60 MHz](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48647611197) and [66 MHz](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619), 181 of 181 do. [181 of 181](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422) pass with wire delays at 50 MHz, typical corner. Its [507 violations](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/gl-slow66.md#60-mhz-and-wire-delays-11-december) all fall in reset or on synchronisers |
| Shipped firmware runs on the gates | The 68 full programs ran with cell delays at 50 MHz, typical corner. [Every compared output pin equals the model](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48646348452) on every clock. MISO and the 4 shortened variants are left out |
| The tests notice bugs | A tool planted 300 bugs in a run declared in advance. The tests [caught 271 of 300](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043), and 282 on the final RTL, with 5 tests added. Of the 18 left, [15 change no output and 3 were test gaps](verification.md#4a-the-tool-chosen-mutants-that-survived), now closed |
| The layout meets 50 MHz setup | Under my own constraints, the [worst setup slack is +1.399 ns](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) over every corner |

[Limits of each check](verification.md#1-verification-matrix) · [Proof assumptions](verification.md#2-the-timing-guarantee-step-by-step)

## What the checks caught

- In gate-level simulation a pin fell as reset released it, prompting an [RTL fix](verification.md#3-two-bugs-found-by-verification).
- On the board, WS2812 decoded correctly despite violating the datasheet. The firmware was retimed ([first](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622), [then](https://github.com/jeddfadhley/protocol-emulator-asic/commit/e6facf3d)) and later [given equal 11-tick bits](https://github.com/jeddfadhley/protocol-emulator-asic/commit/97810b8c). That broke the proof, exposing a [test harness](https://github.com/jeddfadhley/protocol-emulator-asic/commit/64a7360e) that still expected the old timing. The original verdict stays FAIL. On 14 December the shipped program’s [board timing](../test/board/2026-12-14-lab/swap3/README.md) fell inside the WS2812B V5 windows, with no LED attached.
- At 1,562,500 Bd the UART receiver saw 4 stray bytes and 1 overflow. The likely cause is input glitches on an unpulled receive pin, [reproduced in the model](uart-rx-limits.md#stray-bytes-at-1562500-bd), not proven. A later [paced test](../test/board/2026-12-11-uart-debugprobe-paced-57870/README.md) passed at 57,870 Bd.

On 9–10 December, [4 of the 13 published board records](../test/board/README.md) were FAILs, one a deliberate negative test.

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout shows three engines and four memories. Placed cells take 61.4% of the core.*

Chronium fills 8 × 4 tiles of a Tiny Tapeout chip, and [the layout](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) has no design-rule errors. The design clock is 50 MHz. The TT demo board [can supply 50 MHz](tt-demoboard.md#the-clock) (confirmed by the Tiny Tapeout team, Dec 2026). Input hold slack is negative, as low as -1.37 ns, so an input can be captured one clock early. Each data input, the SPI pins included, feeds only a two-flop synchroniser (one is also a reset-time strap), and reset is [not synchronised](signoff-extra.md).

![A small block of standard cells with its layers pulled apart: indigo active areas at the bottom, coral polysilicon gates, white contacts, then lilac Metal1, pink Metal2, orange Metal3 and amber Metal4 on top, with white vias between the metals](media/render/exploded/chronium-layers-cells-1600.webp)

*A 96 × 54 µm sample of the layout, with layer heights exaggerated.*

A fourth engine failed to route in two trials despite the spare area.

[Area and timing records](verification.md#records-behind-the-write-up) · [Pin assignments](../info.yaml)

## What it does not do

- **The timing tool remains unproved.** Checks proved [9 of 17](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079) qualifying programs end to end, and a declared follow-up proved [the other 8](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49629359931) with helper invariants that are themselves proved. Fixed schedules can still violate timing limits.
- **The proof stops at the pad.** It leaves out pad delay, glitches, the SPI MISO pin and the memories. Its ruler starts when the program takes its byte, and the host decides when.
- **The new-protocol tests are narrow.** Transmitter agents could read each decoder's source. Receivers ran only in simulation, on the model and the RTL. My agents generated the hidden test signals, and sigrok checked those signals.
- **Board tests were limited.** I didn’t log the scope command. CAN used an off-spec diode bus and custom Teensy firmware. A TI C2000 also sent chosen frames from its own CAN controller, and Chronium [received 24 of 24](lab-2026-12-14.md#can-receive-with-chosen-frames-from-a-ti-c2000). For transmit the host calculated CRC and stuffed bits. Ethernet used two logic wires and host-built frames. A variant PS/2 bitstream rerouted two pins to the USB keyboard bridge.
- **Host tools changed.** The Mac retried seven RAM reads and split JTAG scans into eight-cycle commands.
- **Only 50 MHz** passed every setup case tested. At 60 MHz, one slow-corner case [misses by 0.101 ns](signoff-extra.md).

[Full limits and test conditions](verification.md#4-known-limits)

## How I used AI

I wrote none of the code. I chose what Chronium should do, what to cut and what evidence would justify a claim. I reviewed the work in plain language and ran the hardware.

Anthropic’s Claude agents wrote the RTL, model, assembler, firmware, tests, proofs, documents and site. Until 9 December, OpenAI’s GPT agents worked on separate branches. They contributed five RTL fixes, a timing restructure, a layout settings change and proof work. Claude reviewed those changes and CI checked them before merging. GPT (through Codex) wrote much of this write-up's text and edited the site; Claude checked the numbers, and the owner edited the opening and takeaways. GPT agents also wrote hand-ins in two blind rounds.

Claude wrote the chip, the task sheets, the hidden tests and the audits, so the judging side is one model family. AI also wrote the test harnesses. The [full account](ai-usage.md) records where the agents went wrong.

## Key takeaways

I set out to make pin timing predictable. The WS2812 test taught me why predictability alone is insufficient. A decoder read the message even though the pulses fell outside the specified limits. Checking the schedule against the datasheet mattered just as much as proving it stayed fixed.

Some transmitters that passed in RTL ran out of data mid-frame because the board’s host link was too slow.

Independent checks gave me confidence in the AI-built hardware. Other people built sigrok’s decoders, the sign-off tools and the devices on my bench.

## Check it yourself

The [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1) has everything installed. For a local run, install these.

- macOS: `brew install python@3.12 yosys yices2`
- Ubuntu 24.04: `sudo apt install python3-venv python3-dev iverilog make`, plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH`
- Windows: [WSL2](https://learn.microsoft.com/windows/wsl/install) with Ubuntu 24.04, then the Ubuntu steps. Not tested on Windows.

Once, from the repository root: `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see |
| --- | --- | --- |
| 1. A 6-instruction program sends text on a pin (1 s) | `(cd sw && python3 hello_uart.py)` | `Hi` |
| 2. Data cannot add a pin-change instant in one engine; CI proves the whole chip (1 min) | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` |
| 3. The RTL equals the Python model on every clock (in CI; 15 min locally with `./reproduce.sh --only cosim -j4`) | open [the run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) | lockstep, 1,000 runs × 20,000 clocks (20 million) |
| 4. A protocol written by a fresh agent passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` |
| 5. Shipped firmware passes sigrok's decoders (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` |

All checks: `./reproduce.sh -j4`, 30 to 45 minutes. On macOS, run check 3 in the Codespace.
