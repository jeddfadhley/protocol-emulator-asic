<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition. It is the story: at most 2,700 words of
prose, and no sentence above the first figure longer than 25 words (tools/selfcheck.py counts both).
Records, run tables and caveats live in docs/verification.md ("Records behind the write-up" and "Lab session,
10 December: every result"). Caveats have one home here: the Limits section.
Numbers are sitenums values; tools/selfcheck.py checks the numbers, not the wording.
The story uses four counts: 67 of 68 decoders, 18 of the 48 programs that drive pins, one clock, 50 MHz.
The site (docs/site/front.py) puts the paragraphs before the first figure under the title, above the scroll moment, and
links these "## " headings: Measured on an FPGA board, Protocols, Hardware and area, Limits, Check it yourself, and the
"### " heading A scope and real devices (10 December). Keep those names. tools/readme_literal.py and the repro-check
workflow run the "Check it yourself" install lines, the "Once" line and the table literally.
The first figure becomes the page's opening picture. docs/figures/make_writeup_figures.py draws every wu-*.svg.
-->

# Chronium: one chip, many protocols, edge times you can calculate

Chronium is one chip that speaks many hardware protocols. Each protocol is a short program, so a new protocol costs a new program, not a new chip.

Most protocols are defined by their timing. A fixed circuit gets the timing right but cannot learn a new protocol. A small processor can, but its firmware usually tests each bit and branches. The two paths take different times, so the data moves the edges. In the first figure, they move by up to 400 ns. A receiver that samples at the wrong moment reads the wrong bit.

Chronium keeps the firmware and removes the drift. The program fixes the instants at which a pin can change. The data only chooses whether it does.

**It runs protocols nobody planned for.** Fresh AI agents with no project history each wrote a transmitter from the manual, blind. Their targets were the 68 logic-level decoders in sigrok, an open-source logic-analyser toolkit. The decoders accepted 67.

**The timing is proved, then measured.** A solver checks every possible case. It proves, on the whole chip's design, that data cannot add or move a pin-change instant. The condition is that the program's branches and waits do not depend on the data. A tool in the assembler checks each program and names the line that breaks the condition. On an FPGA board, the measured spread was one clock wide.

**Real devices answered.** On the same board, an audio codec, an I²C target and a network stack each answered Chronium.

**Three limits up front.** The blind tests were transmit only, judged in simulation. The timing guarantee covers 18 of the 48 shipped programs that drive pins. There is no silicon yet. [Limits](#limits) · [Check it yourself](#check-it-yourself)

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves](figures/wu-claim.svg)

*Clock-correct. The data can't move an edge. The top transmitter is written the usual way and branches on each bit. It is not a shipped program, and the assembler flags it. The bottom one is the shipped transmitter. The program fixes the dashed lines. Both traces come from the chip's Python model.*

## How Chronium works

Three identical engines share the pins. Each has its own program memory. A host loads the programs over SPI, and three protocols can run at once.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

An engine counts **ticks**. One tick is `CLKDIV + 1` chip clocks. Every instruction takes exactly `1 + delay` ticks, plus any ticks it spends waiting. Changing a pin costs no time. [Tick rule](isa.md#21-ticks-and-timing)

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*The shipped UART transmitter. Each data bit is 8 ticks whatever its value.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

So every edge time is a sum, and the assembler does the sum. Its timing tool lists the tick of every pin write. It also flags every decision on data that it can see. [Example output](verification.md#records-behind-the-write-up)

The tool passes 18 of the 48 programs that drive pins. UART transmit, the SPI controller and the WS2812 LED driver are among them. It flags the other 30. For the best-known protocols, the reason is one of three.

| Why data can move an edge | Protocols | What stays fixed |
|---|---|---|
| The protocol requires it: bit stuffing, arbitration, START and STOP | CAN, USB, the main I²C program | I²C sent as fixed-rate symbols qualifies (`i2c_stream`) |
| The frame length varies | Ethernet | Timing within a frame |
| The host's command chooses read or write and the cycle count | JTAG, SWD, MDIO | Gaps between commands are whole bits |

[Reasons, program by program](timing-table.md)

The instruction set follows the RP2040's PIO, a small programmable I/O block. Chronium adds five things.

- Waits with timeouts and traps.
- A CRC unit.
- A line decoder for USB, CAN and Ethernet receivers.
- A packet memory that feeds the engines directly.
- Program memory of 512 words per engine, which lets a whole USB device fit.

[Manual](isa.md#overview) · [Pins](../info.yaml)

## Protocols nobody on the project wrote

sigrok has 68 decoders that read raw logic signals. Each one became a target. A fresh AI agent got the manual and the tools, but no project history. It wrote a transmitter, and sigrok's decoder judged the output. The rules were written down beforehand.

sigrok's decoders accepted 67 of the 68 transmitters. 60 passed at the first attempt. 7 passed at a second attempt by a fresh agent. The 68th passed later, after a rig fix, and is not counted. [Every decoder](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Round by round](verification.md#blind-tests-rounds-and-counts)

Those results come from a Python model of the chip. All the attempts were then [rerun on the RTL](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059), the chip's design in Verilog, through the real SPI pins. There, 65 of 68 attempts decode. The RTL matched the model on every clock. [Rules of the rerun](../stranger/RTL-SPI-ALL.md)

**Maple Bus** shows an agent using the chip in a way nobody designed. Maple Bus is the Dreamcast controller bus. Each frame ends with the XOR of its bytes. The chip has no XOR instruction. The agent set the CRC unit's polynomial to x⁸ + 1, which computes the same value. Its transmitter is 42 instructions long, and the host computes nothing. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus)

## Protocols

The competition names nine protocols. Each has at least one direction as a short program. sigrok checks most of them, or a proof against the protocol's own rules does. Two rows use the project's own device models. [Catalogue of 27 protocols](new-protocols.md#every-program-with-its-size)

| Protocol | Program (instructions) | Checked in simulation by |
|---|---|---|
| UART | `uart_tx` 6, `uart_rx` 11 | sigrok; proof |
| SPI controller and device | `spi_master` 4, `spi_device` 19 | sigrok; proof (controller) |
| I²C controller | `i2c_master` 27 | sigrok; proof |
| USB low speed | `usb_ls_tx` 8, `usb_ls_rx` 10; device 346; keyboard 363 | sigrok |
| USB full speed, receive | `usb_fs_rx` 36 | device model |
| 10BASE-T Ethernet | `eth_tx_fcs` 31, `eth_rx_line` 31 | proof (`eth_tx`); device model |
| JTAG, SWD, PS/2 | 7, 13, 29 | sigrok |
| CAN | `can_tx` 21, `can_rx_line` 42 | sigrok |

## Measured on an FPGA board

The same RTL runs on a Basys 3 FPGA board. This is an FPGA, not silicon. On 10 December we took the board to a university lab, with an oscilloscope and four real devices. [Every result, each with its weak point](verification.md#lab-session-10-december-every-result) · [Data and logs](../test/board/2026-12-10-lab/README.md)

![Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between](figures/scope-grid.svg)

*Measured 10 Dec 2026 on the Basys 3 FPGA board with a Rohde & Schwarz RTB2004 scope, infinite persistence. Every UART edge lands on the 8.64 µs grid. Nothing falls between the lines. Both programs run on Chronium, and the two traces are on different time scales. The tone is a deliberately data-timed program that the timing tool flags. It is not a transmitter written the usual way. The command that drove the UART was not logged.*

### A scope and real devices (10 December)

- **An audio codec answered.** Chronium clocked an SGTL5000 codec, configured it over I²C and sent it audio over I²S. The codec returned its chip ID, and a melody played through its headphone output.
- **An I²C target answered while holding the clock.** A XIAO RP2040 microcontroller acted as the target. 16 random bytes matched in each direction. When the target held the clock past the program's wait limit, the program trapped, recovered and read correctly again.
- **A network stack answered.** Chronium sent pings as 10 Mb/s Ethernet frames to the lwIP stack on the XIAO. The stack answered all of them.
- **The scope showed the timing grid.** A UART transmitter's edges landed only on its 8.64 µs bit grid. In one capture, every edge was within 0.8 ns of a grid line. A tone program that the timing tool flags put its edges anywhere.

Zoom in 4,000 times, and one grid line is still one thin line. The edge repeats to about 0.7 ns. The clock that places it is 20 ns.

![The UART edge at 86.4 microseconds, ten bit times after the trigger, at 5 ns per division: rising and falling traces cross as one thin line](figures/scope-zoom.svg)

*Measured 10 Dec 2026 on the Basys 3 FPGA board with a Rohde & Schwarz RTB2004 scope. The grid line at 86.4 µs, ten bit times after the trigger, at 5 ns per division. Traced from the scope's screenshot. Probe: 1:1 wire leads.*

A second test timed a **reflex**, a program that answers an input edge. A proof predicts a delay spread of one clock. A XIAO RP2040 timed the pins, sampling every 5 ns. The measured band was one clock wide, and host traffic did not move it. The proof allows one exception, an edge one clock late while the host writes program memory. 8 of 20,000 edges were late in exactly that case. The lab scope [showed the same band](verification.md#lab-session-10-december-every-result) in all three cases. [Method and raw data](board-probe.md)

![Three histograms of the reflex delay on the board, with no traffic, with the host busy talking to the chip, and with the host rewriting a program. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The reflex band is one clock (20.0 ns) wide, whatever the host is doing. The 8 late edges are the one exception the proof allows.*

Every board run keeps its raw captures, its commands and its verdict. [4 of the 11 runs](../test/board/README.md) record a FAIL. One FAIL found a real fault. The WS2812 LED program's low times were outside the datasheet's window. We retimed the firmware, and [a recapture](../test/board/2026-12-09-capture-ws2812/README.md) met the datasheet table it was measured against. [The fault, the fix and the other board results](verification.md#records-behind-the-write-up)

## Built by AI, so every claim is checked

AI tools wrote all of it. Claude wrote nearly all the RTL, the model, the assembler, the firmware, the tests, the proofs and these documents. OpenAI's GPT wrote some RTL fixes and some proof work.

AI agents also did much of the checking. Separate agents reviewed the claims. Each blind test used a fresh agent with no memory of the project. Panels of AI mock judges scored the entry, and their comments shaped this text.

The owner wrote no code. The owner set the goal, made the decisions, ran the board and the lab session, and reviewed the results. So no claim counted until a check confirmed it. We preferred checks that the AI did not design, such as sigrok's decoders, the sign-off tools and the board. [How AI was used, and where it was wrong](ai-usage.md)

## Proved

A solver compares two copies of the whole chip. Both run the same program with different data. [The solver proves](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) that both copies can change a pin at the same instants only. The proof holds for runs of any length, on all 15 protocol output pins. Its condition is that branches and waits decide the same way in both copies. To test the proof itself, we built deliberately weakened versions of it. Every one fails, as it must. [Statement and assumptions](verification.md#2-the-timing-guarantee-step-by-step)

Two smaller proofs support it.

- **Reflex.** [A proof](../formal/lat_reflex.v) shows that the reflex program raises its output exactly 3 clocks after the clock edge that sees its input fall. Host traffic and the other engines cannot move it.
- **The manual matches the engine.** One engine's RTL [matches a spec](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) written from the manual, tick by tick, for any instruction word. [What it leaves out](verification.md#1-verification-matrix)

The timing tool checks a stricter, line-by-line form of the first proof's condition, program by program. The tool is tested, not proved. We ran the shipped programs on the Python model with random data. All 210,980 edges fell on a tick the tool had listed. [Exhaustive check of short programs](verification.md#records-behind-the-write-up) · [Bounds and what stays assumed](timing-soundness.md)

## From model to layout

Each layer is checked against the layer before it. Every run in the table is on the frozen design, or on a later commit with identical design files.

| Step | Result | Limit | Record |
|---|---|---|---|
| Model to RTL | The RTL matches the Python model on every clock, over 20 million random clocks | The bench drives the register bus, not the SPI pins | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) |
| RTL to gates | The synthesised gates equal the RTL at 2,813 comparison points | Function only, no delays | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) |
| Gates to layout | The layout, read back from the file sent to the foundry, matches the sign-off netlist and is proved equal to the RTL | The SRAMs are black boxes | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299) |
| Gates with cell delays | 178 of 178 chip tests pass at three corners at 50 MHz | Cell delays only: no wire delays, no setup or hold checks, SRAMs untimed | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) · [corners](verification.md#gate-level-corners-power-on-and-every-program) |
| Programs on the gates | Every program then shipped, except four machine-shortened variants, equals the model on every output pin and clock | Typical corner; six programs changed after the run and one is newer | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48495657715) · [which programs](gl-programs.md) |
| Power-on | With every flip-flop and memory word unknown, no unknown value reaches a pin after reset, in 212 simulations | Simulation of the gates, not silicon | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445324960) |

The gate level caught a real fault. A pin fell briefly when reset released it. That fault is fixed. [Both bugs found](verification.md#3-two-bugs-found-by-verification)

Mutation testing plants bugs to see whether the tests notice. In the run declared in advance, the tests [caught 271 of 300](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043). [The survivors, one by one](verification.md#4a-the-tool-chosen-mutants-that-survived)

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout: three engines, four memories.*

Chronium targets IHP's 130 nm process and fills 8 × 4 tiles of a Tiny Tapeout chip. The firmware assumes 50 MHz. At that clock every setup check [passes under our own timing constraints](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657). The worst setup slack is +1.399 ns. The [signed-off layout](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) has no DRC, LVS or antenna errors, and the precheck passes. Power is [about 13 mW](power.md), estimated from gate-level activity. [Timing, power and IR-drop records](verification.md#4-known-limits) · [details](signoff-extra.md)

The area comes from the flow's final cell report. The core is 1,208,173 µm², and each share is of the core.

| Kind | Cells | Area (µm²) | Share of core |
|---|---|---|---|
| SRAM macros | 4 | 215,602 | 17.8% |
| Logic | 24,309 | 232,009 | 19.2% |
| Flip-flops and latches | 2,430 | 119,097 | 9.9% |
| Timing-repair buffers | 13,079 | 159,898 | 13.2% |
| **Placed total** | **40,549** | **741,747** | **61.4%** |
| Fill | 54,280 | 422,525 | 35.0% |

Routing sets the limit, not area. Repair buffers take about 30% of the standard-cell area. Two trials of a fourth engine did not route. [Area and timing records](verification.md#records-behind-the-write-up)

## Limits

- **No silicon yet.** Every result comes from simulation, a proof, layout analysis or the FPGA board. No SPI or USB device has answered the board.
- **Lab evidence gaps.** The Ethernet test ran over two logic wires, not a transformer. The host built the frames, and the XIAO ran our own firmware around lwIP. The audio results come from a phone recording. The command that drove the scope's UART capture was not logged. The WS2812 recapture fails the newer WS2812B V5 datasheet. Its 1-bit low time is 470 to 480 ns, under that datasheet's 580 ns minimum. The shipped WS2812 program was lengthened to meet it and has no board capture.
- **Timing guarantee scope.** The proof covers digital edges at the pads. It leaves out pad delay, glitches, the SPI MISO pin and the memories. It holds only when branches and waits do not depend on the data. The timing tool decides which programs qualify, and that tool is tested, not proved. It passes 18 of the 48 programs that drive pins. Only `uart_tx` is proved end to end.
- **Blind test scope.** The agents wrote transmitters only, and sigrok judged them in simulation. The agents could read the decoder's source. Two counted passes use host help. Five of the 7 second attempts replaced attempts withheld after an access breach, where an agent touched shared files. Nine attempts were written for the earlier chip's manual and pass unchanged. The same AI model family wrote the chip, the attempts and the audits of those attempts. Through SPI a register write takes about 220 clocks. FlexRay and LFAST need a host word every 100 to 160 clocks, so they fail on the RTL. A third attempt, dcf77, misses its first minute marker there. No attempt has run on the board.
- **Clock and reset.** Above 50 MHz our own timing constraints can miss. The worst case we ran [misses by under a nanosecond](signoff-extra.md). Input hold is negative at every corner. Every input pin enters a two-flop synchroniser, so a change at the clock edge moves by at most one clock. The reset pin is not synchronised. A release near a clock edge can free some flip-flops one clock before others. [Reading the RTL](signoff-extra.md#what-the-negative-input-hold-means) says that is harmless, and no simulation has tested it.
- **Supporting checks' reach.** The weakened proofs run in a reduced harness. The reflex proof covers one program. The manual proof covers one engine. It leaves out the clocks where the host touches that engine, and the shared packet memory and multiplier. The mutation run declared in advance ran on an earlier commit with different RTL. On the frozen design the tests [catch 282 of 300](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656), after five tests were added against the first survivors.

[All limits](verification.md#4-known-limits)

## Check it yourself

The easiest way is the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1), where everything is installed. For a local run, install the tools first.

- macOS: `brew install python@3.12 yosys yices2`
- Ubuntu 24.04: `sudo apt install python3-venv python3-dev iverilog make`, plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH`

Once, from the repository root: `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see | Record |
|---|---|---|---|
| 1. A 6-instruction program sends text on a pin (1 s) | `(cd sw && python3 hello_uart.py)` | `Hi` | [Program](../sw/hello_uart.py) |
| 2. Data cannot add a pin-change instant in one engine (1 min) | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` | Whole chip, 47 min: [CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) |
| 3. The RTL equals the Python model on every clock (in CI; 15 min locally with `./reproduce.sh --only cosim -j4`) | open the run | lockstep, 150 random programs x 3,000 clocks per CI run | [Long run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) |
| 4. A blind-written protocol passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | [sigrok-cli replay](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |
| 5. Shipped firmware passes sigrok's decoders (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` | [sigrok-cli in CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |

All checks at once: `./reproduce.sh -j4`, which takes 30 to 45 minutes on four cores. Check 3 needs Icarus Verilog 12. Homebrew no longer ships it, so on macOS run check 3 in the Codespace. On clean Ubuntu 24.04 machines all five checks pass. [That run](repro-check.md) still shows red. Its macOS job skips check 3 and counts the skip as a failure.
