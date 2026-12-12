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

A protocol is a timing agreement. A UART receiver samples the wire at set times. If the sender takes longer to send a 1 than a 0, the receiver can read the wrong bit.

I wanted to change protocols by loading a program and still know when each pin could change. In Chronium, each instruction takes a fixed time plus any wait. The assembler checks where data can change that schedule.

If branches and waits ignore the data, the program fixes when a pin can change. A solver proves the hardware keeps this for runs of any length. The assembler checks which programs meet the condition. Of the 48 shipped programs that drive pins, 17 qualify.

To test flexibility, fresh AI agents wrote transmitters for protocols and measurements that Chronium had no program for. On the Python model, 49 of 50 sigrok decoders accepted the waveforms after retries. The agents could read the decoder source and run the tests. This tested transmission only.

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*Both programs send the same two bytes in simulation. The first branches on each bit. The shipped UART transmitter keeps the same schedule for both bytes.*

## How it works

A host loads programs over SPI into three engines that share the pins. Each engine has room for 512 instructions and can run while the other two work on different protocols.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

*Each engine has its own CRC unit and line decoder. All three share a packet memory.*

Chronium follows the RP2040’s [programmable I/O](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) in giving instructions predictable timing. At 50 MHz a **clock** lasts 20 ns. The engine counts in **ticks** of `CLKDIV + 1` clocks and spends `1 + delay` ticks on each instruction, plus any time it waits.

Here is the entire UART transmitter. The host sets the line high and `x` to 7, then `pull` waits for a byte. Brackets give the extra delay in ticks.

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

Once the byte arrives, `set` holds the start bit low for eight ticks. Each trip round the loop takes another eight, one for `out` and seven for `jmp`. The jump tests the counter, so sending a 1 costs exactly as much time as sending a 0.

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*At five clocks per tick, bit 3 starts at tick 33, or 3.30 µs after the engine takes the byte.*

A **pin write** sets the level. An **edge** occurs only when the level changes. With `0x0F` in place of `0x55`, six edges disappear and the rest stay put.

USB and CAN sometimes insert extra bits, so the message itself can change the schedule. For each of the 31 flagged programs, the assembler identifies the lines responsible.

![Flow diagram: a program goes into the timing tool in the assembler. Not flagged, 17 of 48: no branch or wait reads data, so data cannot move an edge. Flagged, 31 of 48: the tool names each line where data can move an edge](figures/wu-timing-flow.svg)

*A flag points to a decision worth checking. It need not mean the program is wrong.*

Try the [UART program](../sw/programs/uart_tx.pasm) with Python 3.12. The [timing rule](isa.md#21-ticks-and-timing) predicts writes at ticks 1, 9, 17 and so on through 73. The listing ends with `not flagged`.

```
git clone https://github.com/jeddfadhley/protocol-emulator-asic && cd protocol-emulator-asic/sw
python3 -m pemu.asm --timing programs/uart_tx.pasm
```

More: [instruction manual](isa.md#overview) · [PIO comparison](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) · [timing table](timing-table.md) · [every program](new-protocols.md#every-program-with-its-size)

### Not only protocols

The engines can also compute. Three programs, one per engine, share the multiply-add unit to run a small neural network that sorts an unknown wire into six line-code families or "not sure". In simulation it matches the reference network [bit for bit](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48907391220). On 69 unseen real wires, under a rule [published first](https://github.com/jeddfadhley/protocol-emulator-asic/blob/7fc05bb4/sw/pemu/nn/ROUND8-FRESH4.md), the chip answered 11 and got 6 right. It answers only when two windows agree, which short recordings rarely give, and all five wrong answers said PWM bit. A looser majority vote was right 19 of 20 times but answered only 29%. It is a demonstration, not a dependable classifier.

![Flow diagram: an unknown wire goes into engine 0, which captures up to 128 pulse widths; engine 1 builds 83 features and later votes over 5 windows; engine 2 runs an integer network of 83 inputs, 16 hidden units and 7 outputs; the answer is NRZ, Manchester, pulse, PWM bit, one-wire, periodic or not sure. The three engines pass one multiply-add unit between them](figures/wu-neural.svg)

![The recogniser's network drawn from its real weights: 83 feature inputs on the left, 16 hidden units in the middle and 7 answer nodes on the right (NRZ, Manchester, pulse, PWM bit, one-wire, periodic, not sure). Every line is one real weight, pink for positive and lavender for negative, fainter for smaller](figures/wu-neural-net.svg)

*Each line is a real weight.*

## The nine protocols in the brief

All nine run in simulation. On a Basys 3 FPGA, four exchanged data with real devices and a fifth produced a decodable waveform. The chip has yet to be fabricated.

| Named protocol | Roles | Evidence | Speed | What happened | Passes the timing tool |
|---|---|---|---|---|---|
| UART | Transmit, receive | Real device | 1,562,500 Bd | RP2040 UART took 1 MiB intact. Receive failed at this rate | Transmit |
| SPI | Controller, device | Simulation | | Timed gates. No board peer | Controller |
| I²C | Controller | Real device | 100 kHz | Audio codec and RP2040 target answered | No |
| USB | Keyboard | Real device | Low speed | Typed into a Mac. Host chose descriptors | No |
| Ethernet | Transmit, receive | Real device | 10 Mbit/s | lwIP answered 10 of 10 pings. Two logic wires, host-built frames | No |
| JTAG | Probe | Simulation | | Timed gates | No |
| SWD | Probe | Simulation | | Timed gates | No |
| PS/2 | Host, both ways | Simulation | | Timed gates | No |
| CAN | Transmit, receive | Waveform on the board | 1 Mbit/s | Decoded from the pin. No node acknowledged | No |

## Can it run protocols nobody wrote for it?

I used sigrok’s 68 logic-level decoders to test transmission. Each tries to recover a message or measurement from a waveform.

The 50 new targets comprised 43 protocols and 7 measurement decoders. The other 18 had transmitters already. Each agent got the manual, examples, model and judge. No counted attempt saw an existing solution for its target.

**Maple Bus** exposed a gap in the instruction set. A Dreamcast controller frame ends with the XOR of its bytes, but Chronium has no XOR instruction. The agent set the CRC polynomial to x⁸ + 1, turning the CRC unit into a bytewise XOR.

![Flow diagram: a fresh AI agent with the manual, example programs and the decoder's source writes a transmitter program. It runs on the model, where 67 of 68 decode, on the RTL, 65 of 68, and on a board, 19 of 37. sigrok's own decoder reads the waveform and gives PASS or FAIL](figures/wu-blind-flow.svg)

*All 68 ran on the model and the Verilog design, or RTL. A logic analyser could capture 37 on the board.*

| Where the transmitters ran | New 50 | Rewritten 18 | All 68 |
|---|---|---|---|
| Python model, first attempt | 42 | 18 | 60 |
| Python model, after retries | 49 | 18 | 67 |
| RTL through the SPI pins | 47 | 18 | 65 |
| FPGA board, one judge, 37 run | 9 of 26 | 10 of 11 | 19 of 37 |

The counting rules were fixed before Round 3. Five first attempts passed after reading shared files, so fresh agents redid those five and two that had failed or faulted. Two passes used host help and two used a slower chip clock.

The 47 new RTL successes include `ir_irmp`, a follow-up excluded from the model score. That leaves 46 new targets that passed both. FlexRay and LFAST needed data faster than SPI could supply it, while DCF77 missed its first minute marker at 10 kHz.

**The biggest drop came on the board.** Round 6 ran 37 unchanged transmitters against a published prediction of 31 passes. Only one judge ran; the second, sigrok-cli, did not. The first decoded 19 waveforms and rejected 14. Another 4 hit faults in the test rig. The rules required two judges for a pass.

Each host read took 16 ms against the 1 ms assumed. Some transmitters ran out of data mid-frame. The captures show this for 6 of the 9 predicted passes that failed. A [repeat on a 1 ms link](https://github.com/jeddfadhley/protocol-emulator-asic/blob/round7-board/stranger/ROUND7B-BOARD.md) is registered, with no results yet.

Records: [Maple Bus frame](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus) · [all 68 decoders](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [rounds](verification.md#blind-tests-rounds-and-counts) · [RTL rerun](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059) · [board failures](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/ROUND6-BOARD-RESULTS.md)

## Measured on an FPGA board

Once an engine had data, how closely did the pin follow the program?

### A scope and real devices (10 December)

At a university lab I compared two programs on an oscilloscope. With persistence on, each trace stayed visible, so any UART transition between bit boundaries would leave a mark.

![Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between](figures/scope-grid.svg)

*Redrawn from one session. The flagged tone program produces irregular edges. The UART trace stays on its 8.64 µs grid at 54 clocks per tick.*

To see whether host traffic could delay a response, a separate probe timed a **reflex**, a program that answers an input edge.

![Three histograms of the reflex delay on the board, with no traffic, with the host busy talking to the chip, and with the host rewriting a program. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The predicted band is one clock (20.0 ns) wide, drawn with an extra 5 ns for sampling. During program writes, 8 of 20,000 responses came one clock later, as the [proof](../formal/lat_reflex.v) allows.*

A Mac also recognised the board as a USB keyboard and accepted every key report. Host software supplied the descriptors and key codes while one engine handled the wire protocol.

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Typed by Chronium. [Clip](media/board/usb-keyboard-mac.mp4)*

### Two protocols at once

One engine received DMX512 lighting data while another drove a WS2812 LED strip. With the host idle after setup, the programs fixed the delay from input to output at 1,982 to 1,988 clocks. Across 5,000 FPGA frames the probe recorded 39.655 to 39.775 µs. The first prediction was one clock late. The probe measured only timing.

Records: [probe](board-probe.md) · [translator](bridge.md) · [lab results](verification.md#lab-session-10-december-every-result) · [bench logs](../test/board/2026-12-10-lab/README.md) · [keyboard session](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)

## What is claimed, and how it is checked

A scope can show a late edge, but it cannot try every message. For that I compared two copies of the chip with different data.

| Claim | How it is checked, and the result |
|---|---|
| Data cannot move a pin change to another clock tick | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) for runs of any length, on all 15 protocol output pins. A solver compares two whole chips with different data. Their host accesses, branches and waits must agree. On the routed netlist with wire delays, data [moved no edge](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/gl-claim.md) |
| The timing tool sorts programs correctly | Tested, not proved. All 210,980 edges of shipped programs fell on a tick the tool listed. A bounded search tried 3,738,048 program variants. The tool passed 2,384,378 variants, and data changed the timing of [none](timing-soundness.md). It left 52,992 unfinished and not passed. The rest were flagged or write no pins |
| One engine's instructions follow the manual | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) tick by tick, for any instruction word. Host accesses, tick scheduling and the shared core are outside the proof |
| The RTL core equals the Python model | [Equal on every clock](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) of 20 million random clocks. The bench bypasses SPI, and both were written from one spec |
| The gates and the layout equal the RTL | [Equal](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) at 2,813 comparison points. The GDS layout [matches the gates](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299) |
| The gates work with delays | Chip tests with cell delays, memories untimed, long bit-error tests excluded. At 50 MHz, [178 of 178](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) pass at three corners. Later runs have 3 more tests. At 60 MHz, [181 of 181 do](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48647611197). [181 of 181](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422) pass with wire delays at 50 MHz, typical corner. Its [507 violations](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/gl-slow66.md#60-mhz-and-wire-delays-11-december) all fall in reset or on synchronisers |
| Shipped firmware runs on the gates | The 68 full programs ran with cell delays at 50 MHz, typical corner. [Every compared output pin equals the model](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48646348452) on every clock. MISO and the 4 shortened variants are left out |
| The tests notice bugs | A tool planted 300 bugs in a run declared in advance. The tests [caught 271 of 300](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043), and 282 after 5 tests were added. Of the 18 left, [15 change no output and 3 were test gaps](verification.md#4a-the-tool-chosen-mutants-that-survived), now closed |
| The layout meets 50 MHz setup | Under my own constraints, the [worst setup slack is +1.399 ns](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) over every corner |

[Limits of each check](verification.md#1-verification-matrix) · [Assumptions behind the proof](verification.md#2-the-timing-guarantee-step-by-step)

## What the checks caught

Gate-level simulation caught a pin falling as reset released it, which led to an [RTL fix](verification.md#3-two-bugs-found-by-verification). On the board, WS2812 decoded correctly but violated the datasheet. The [firmware was retimed](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622) and the original verdict stays FAIL. When the proof then failed, the [test harness](https://github.com/jeddfadhley/protocol-emulator-asic/commit/64a7360e) still expected the old timing.

One failure remains unexplained. At 1,562,500 Bd the UART receiver saw 4 stray bytes and 1 overflow. A later [paced test](../test/board/2026-12-11-uart-debugprobe-paced-57870/README.md) passed at 57,870 Bd. Across 9–10 December, [4 of the 13 published board records](../test/board/README.md) were FAILs, one deliberate.

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout shows three engines and four memories. Placed cells take 61.4% of the core.*

Chronium fills 8 × 4 tiles of a Tiny Tapeout chip, and [the layout](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) has no design-rule errors. The design clock is 50 MHz. The TT demo board [can supply 50 MHz](tt-demoboard.md#the-clock) (confirmed by the Tiny Tapeout team, Dec 2026). Input hold slack is negative, as low as -1.37 ns, so an input can be captured one clock early. Each data input, the SPI pins included, feeds only a two-flop synchroniser, and reset is [not synchronised](signoff-extra.md).

![A small block of standard cells with its layers pulled apart: indigo active areas at the bottom, coral polysilicon gates, white contacts, then lilac Metal1, pink Metal2, orange Metal3 and amber Metal4 on top, with white vias between the metals](media/render/exploded/chronium-layers-cells-1600.webp)

*A 96 × 54 µm sample of the layout, with layer heights and gaps exaggerated. Above the active areas, polysilicon and contacts sit four metal layers joined by vias.*

A fourth engine failed to route in two trials despite the spare area. See the [area and timing records](verification.md#records-behind-the-write-up) and [pin assignments](../info.yaml).

## What it does not do

- **The timing tool itself is unproved.** Separate checks proved [9 of 17](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079) qualifying programs end to end. The other 8 were inconclusive. Even a fixed schedule can violate a protocol’s timing limits.
- **The proof stops at the pad.** It leaves out pad delay, glitches, the SPI MISO pin and the memories. Its ruler starts when the program takes its byte, and the host decides when.
- **The new-protocol tests are narrow.** They were transmit only, and the agents could read each decoder's source. All 68 were judged in simulation, and 37 on the board by one judge.
- **The board evidence is thin.** The keyboard result is two runs on one Mac. The command that drove the scope capture was not logged.
- **Of the clocks tested, only 50 MHz passes every setup case.** At 60 MHz, one slow-corner case [misses by 0.101 ns](signoff-extra.md).

The [full limits](verification.md#4-known-limits) include the test conditions.

## How I used AI

I wrote none of the code. I chose what Chronium should do, what to cut and what evidence would justify a claim. I reviewed the work in plain language and ran the hardware.

Anthropic’s Claude agents wrote the RTL, model, assembler, firmware, tests, proofs, documents and site. Until 9 December, OpenAI’s GPT agents worked on separate branches. They contributed five RTL fixes, a timing restructure, a layout settings change and proof work. Claude reviewed those changes and CI checked them before merging. OpenAI models also reviewed this write-up, and Codex edited it and the site.

The same model family wrote the chip, the new transmitters and their audits. That made independent checks especially valuable. Other people built sigrok’s decoders, the sign-off tools and the devices on the bench, although AI wrote the harnesses connecting them. The [full account](ai-usage.md) records where the agents went wrong.

## Key takeaways

I set out to make pin timing predictable. The WS2812 test taught me why predictability alone is insufficient. A decoder read the message even though the pulses fell outside the specified limits. Checking the schedule against the datasheet mattered just as much as proving it stayed fixed.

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
