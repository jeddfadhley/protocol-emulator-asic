<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition: the story, about 3,000 words of prose, with the
records behind links. Run numbers, exclusion lists and long tables live in docs/verification.md (the lab session's full
results table is there too, "Lab session, 10 December: every result").
Numbers are sitenums values. The opening is verbatim from docs/site/sitenums.py: STORY_LINE (the lead); WRITEUP_WHAT,
WRITEUP_PROBLEM and WRITEUP_NEW (the first paragraph: what it is, the problem, what is new); STORY_CLAIM, STORY_CONDITION
and COVERED_SHORT (the second); WRITEUP_BLIND (the third). The blind headline and the four canonical limits are verbatim
too (tools/selfcheck.py checks all of it).
Units: a program is one .pasm file (72); a configuration is a program with its engine settings (73). Timing counts are
configurations.
The site (docs/site/front.py) puts the paragraphs before the first figure under the title, above the scroll moment, and
links these "## " headings: Measured on an FPGA board, Protocols, Hardware and area, Limits, Check it yourself, and the
"### " heading A scope and real devices (10 December). Keep those names; tools/readme_literal.py runs the "Check it
yourself" table literally.
The first figure becomes the page's opening picture. docs/figures/make_writeup_figures.py draws every wu-*.svg.
-->

# Clock-correct.

The data can't move an edge.

Chronium is one chip that speaks many hardware protocols, each loaded as a short program. A fixed circuit cannot learn a new protocol. A small processor can, but its firmware usually tests each bit and branches, the two paths take different times, and the data moves the edges. Programmable I/O blocks avoid that for straight-line programs, informally. Chronium proves it on the whole chip, at the pads; its assembler checks each program and names the line that breaks it; and its engines add waits with timeouts, a CRC unit, a line decoder, a packet memory and room for a whole USB device.

The program fixes the instants at which a pin can change; the data only chooses whether it does. This holds for programs whose branches and waits do not depend on the data. A timing tool flags programs that fail this; it is tested, not proved. Today 18 of the 48 shipped programs that drive pins qualify, UART and SPI among them; the other 30, such as the main I²C program and USB, are flagged and checked by tests instead.

To test whether it can run protocols nobody planned for, fresh AI agents with no project history each wrote a transmitter from the manual, blind, for one of the 68 logic-level decoders in sigrok, an open-source logic-analyser toolkit. The decoders accepted 67 of 68, 60 at the first attempt (transmit only, judged in simulation; the agents could read the decoder's source).

Proofs on the chip's design back the timing claim, and on an FPGA board the measured spread is one clock. [New protocols](#protocols-nobody-on-the-project-wrote) · [Limits](#limits) · [Check it yourself](#check-it-yourself)

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves](figures/wu-claim.svg)

*Top: a transmitter written the usual way, branching on each bit (not a shipped program; the assembler flags it). Bottom: the shipped one. The dashed lines are fixed by the program.*

## How Chronium works

Three identical engines, each with its own program memory, share the pins (IHP 130 nm, Tiny Tapeout 8 × 4 tiles). A host loads the programs over SPI, and three protocols can run at once.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

An engine counts **ticks**: one tick is `CLKDIV + 1` chip clocks. Every instruction takes exactly `1 + delay` ticks, plus any ticks spent waiting. Changing a pin costs no time. [Tick rule](isa.md#21-ticks-and-timing)

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*The shipped UART transmitter. Each data bit is 8 ticks whatever its value, so every edge time is a sum.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

The assembler does the sum: its timing pass lists the tick of every pin write and flags every data decision it can see. [Example output](verification.md#records-behind-the-write-up)

Chronium ships 72 programs for 27 protocols. With the engine settings each one runs under, they make 73 **configurations**, and the timing counts in this write-up are in configurations.

| Of the 73 shipped program configurations | |
|---|---|
| 18 | write pins on fixed ticks for all data |
| 30 | are flagged: a length, a duration or a received bit can move a write, and the tool names the line |
| 25 | write no output pin |

The 18 include UART transmit, the SPI controller and the WS2812 LED driver. The 30 flagged ones, of the 48 that write pins, are flagged for three kinds of reason:

| Why flagged | Programs | What is still fixed |
|---|---|---|
| The protocol lets data move an edge | CAN and USB (bit stuffing; arbitration in CAN), the main I²C program (START and STOP change the number of clock pulses) | An I²C transfer planned as fixed-rate bus symbols qualifies (`i2c_stream`) |
| Only the frame length varies | Ethernet | Timing within a frame |
| The host's command picks the path | JTAG, SWD, MDIO | The gaps between commands are whole bits |

[Reasons, program by program](timing-table.md)

The instruction set follows the RP2040's PIO, a small programmable I/O block. Chronium adds waits with timeouts and traps, a CRC unit, a line decoder for USB, CAN and Ethernet receivers, a packet RAM that feeds the engines by DMA, pin writes half a clock late, and 512 words of program memory per engine, which is what lets a 346-instruction USB device fit. [Manual](isa.md#overview) · [Pins](../info.yaml)

## Protocols

The competition asks for UART, SPI and I²C, then USB, Ethernet, JTAG, SWD, PS/2 and CAN. Each has at least one direction as a short program. Most are checked by something the project did not write: sigrok, or a proof against the protocol's rules. Two rows use the project's own device models. All of this is simulation. [Catalogue of 27 protocols](new-protocols.md#every-program-with-its-size)

| Protocol | Program (instructions) | Checked by |
|---|---|---|
| UART | `uart_tx` 6, `uart_rx` 11 | sigrok; proof |
| SPI controller and device | `spi_master` 4, `spi_device` 19 | sigrok; proof (controller) |
| I²C controller | `i2c_master` 27 | sigrok; proof |
| USB low speed | `usb_ls_tx` 8, `usb_ls_rx` 10; device 346; keyboard 363 | sigrok |
| USB full speed, receive | `usb_fs_rx` 36 | device model |
| 10BASE-T Ethernet | `eth_tx_fcs` 31, `eth_rx_line` 31 | proof (`eth_tx`); device model |
| JTAG, SWD, PS/2 | 7, 13, 29 | sigrok |
| CAN | `can_tx` 21, `can_rx_line` 42 | sigrok |

## Protocols nobody on the project wrote

sigrok has 68 decoders that read raw logic signals.

**67 of 68**: sigrok logic-level decoders accept a transmitter written blind by a fresh AI agent: 60 of 68 at the first attempt, 67 with retries; the 68th passed in a labelled follow-up (ir_irmp, after a rig fix). The rules were written down beforehand ("pre-registered"), and the agents had no project history, but could read the decoder's source. [How the 67 were counted](#limits) · [Every decoder](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Round by round](verification.md#blind-tests-rounds-and-counts)

Rerun on the RTL through the real SPI pins, 65 of 68 attempts decode, and the RTL equals the model on every clock ([run 48439202059](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059), [pre-registered](../stranger/RTL-SPI-ALL.md)).

**Maple Bus**, the Dreamcast controller bus, shows an agent using the chip in a way nobody designed. Each frame ends with the XOR of its bytes. The chip has no XOR instruction, so the agent set the CRC polynomial to x⁸ + 1, which computes it. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus)

## The evidence

AI tools (Claude, and for some RTL and proof work OpenAI's GPT) wrote all of it: the RTL (the chip's design, in Verilog), model, assembler, firmware, tests, proofs and documents. The owner directed the work and ran the hardware. So no claim counted until a check confirmed it, preferably one the AI did not design. [How AI was used](ai-usage.md)

## Proved

A solver compares two copies of the whole chip running the same program with different data. For runs of any length, on all 15 protocol output pins, both copies can change a pin at the same instants only, as long as their branches and waits decide the same way. 48 deliberately weakened versions of the proof must fail, and all 48 do. [Statement and assumptions](verification.md#2-the-timing-guarantee-step-by-step) · [run 48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770)

Two smaller proofs support it:

- **Reflex.** A shipped program raises an output exactly 3 clocks after the clock edge that sees its input fall. Host traffic and the other engines cannot move it; only a host write into that engine's program memory can, by exactly one clock. [Theorem](../formal/lat_reflex.v)
- **The manual matches the engine.** One engine's RTL matches a spec written from the manual, tick by tick, for any instruction word. [formal/isa.sh](../formal/isa.sh) · [run 48385506852](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) · [What it leaves out](verification.md#1-verification-matrix)

The timing tool checks the first proof's condition, program by program. Run against the reference model with random data, 210,982 edges all fell on a listed tick, with 0 mismatches. [Exhaustive check of short programs](verification.md#records-behind-the-write-up) · [Bounds and what stays assumed](timing-soundness.md)

## From model to layout

Each layer is checked against the layer before it.

- **Model to RTL.** The RTL matches the Python reference model on every clock over 20 million random clocks. [run 48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550)
- **RTL to gates.** The synthesised gates equal the RTL at 2,813 comparison points. [run 48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294)
- **Gates to layout.** The layout, read back from the GDS (the file sent to the foundry), matches the sign-off netlist and is proved equal to the RTL, with the SRAMs as black boxes. [run 48418705299](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299)
- **With cell delays.** Gate-level tests on the routed netlist pass 178 of 178 at three corners at 50 MHz, and 181 of 181 at the same corners at 66 MHz (a later test list, with three more tests). What is simulated: cell delays from the sign-off SDF, with the SRAM macros untimed, no wire (interconnect) delays and no setup/hold checks. So a pass shows the logic is right with cell delays; whether the layout meets a clock speed rests on static timing ([Hardware](#hardware-and-area)). [run 48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) · [66 MHz run 48442610619](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619) · [Corners and random programs](verification.md#gate-level-corners-power-on-and-every-program)
- **Programs on the gates.** 67 programs ran on the same netlist with cell delays (typical corner, 50 MHz): 12,892,597 clocks, every output pin equal to the model on every clock. That was every program then shipped except the four superoptimiser variants. `i2c_stream` is newer than the run and six programs were edited after it, so it covers 61 of the 72 as they stand. [run 48495657715](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48495657715) · [Which programs](gl-programs.md)
- **Power-on.** With every flip-flop and memory word unknown at power-on, no unknown value reaches a pin, an output enable or engine timing state after reset, in 212 fresh simulations. [run 48445324960](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445324960)

These runs are on the lock commit (the frozen design) or on later commits whose design files (`src/`) are identical to it.

Mutation testing plants bugs to see whether the tests notice: 271 of 300 killed in the pre-declared run, on an earlier commit ([run 47550608043](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043)); 282 of 300 killed on the lock commit, after 5 tests were written against the first survivors; 18 of the 282 are hangs, which the tool counts as kills ([run 48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)). [The survivors, one by one](verification.md#4a-the-tool-chosen-mutants-that-survived)

The gate level also caught a real fault, a pin that fell briefly when reset released it, now fixed. [Both bugs found](verification.md#3-two-bugs-found-by-verification)

## Measured on an FPGA board

The same RTL was loaded onto a Basys 3 FPGA board. A XIAO RP2040 microcontroller timed the pins, sampling every 5 ns. The reflex proof predicts a delay spread of one clock, plus one more clock only while the host writes program memory. [Method and raw data](board-probe.md)

![Three histograms of the reflex delay on the board, with no traffic, with the host hammering the chip, and with the host writing program memory. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The reflex band is one clock (20.0 ns) wide and does not move when the host is busy. The 8 late edges sit one clock later, the one case the proof allows. The sampler adds 5 ns to the pink band; the band's position is the board's wire delay, fitted.*

Each board run is kept as a **witness folder**: raw captures, logs, commands, and every datasheet limit next to the value measured. Of the 11 witness folders, 4 record a FAIL. [test/board](../test/board/README.md) One FAIL found a real fault. The WS2812 LED capture decodes correctly, but both low times were outside the datasheet's ±150 ns: 955 to 960 ns and 355 to 360 ns.

![Four rows, one per WS2812 pulse width, each with the datasheet window, the value measured on the board and the value the corrected firmware gives; both measured low times sit just outside their windows](figures/wu-ws2812.svg)

*The firmware was retimed ([d41a6622](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622)); the new widths are calculated from the tick rule. That run's verdict stays FAIL; a recapture with the fix is inside the window. A later [spec audit](spec-audit.md) lengthened the 1-bit low time to 600 ns; that program has no board capture.* [The run](../test/board/2026-12-09-capture/README.md) · [The recapture](../test/board/2026-12-09-capture-ws2812/README.md) · [Measured values](verification.md#records-behind-the-write-up)

### A scope and real devices (10 December)

On 10 December we tested the same board, running the lock commit's bitstream, in a university lab, with a Rohde & Schwarz RTB2004 oscilloscope (2.5 GSa/s; 1.25 GSa/s with two channels; plain 1:1 wire leads) and four real devices. This is an FPGA, not silicon. [Every result, each with its weak point](verification.md#lab-session-10-december-every-result) · [Data and logs](../test/board/2026-12-10-lab/README.md)

**At a glance**

- **An audio codec answered.** Chronium supplied the 12.5 MHz clock of an SGTL5000 codec (on a Teensy audio shield), configured it over I²C and sent it audio over I²S. The codec returned its chip ID, 0xA011, 5 configuration registers read back as written, and a melody played through its headphone output.
- **An I²C target answered, holding the clock.** With a XIAO RP2040 as an I²C target at 100 kHz, only its address, 0x50, answered a bus scan. 16 random bytes written and 16 read matched with the target holding the clock for 0, 200 and 1,000 µs per byte. With the wait limit set below the hold time, the program trapped, recovered and read correctly again.
- **A network stack answered over 10 Mb/s Ethernet.** Chronium sent one ARP request and 10 pings as Manchester-coded frames to the XIAO, running our `eth_pico` firmware around the third-party lwIP stack, and received the replies: ARP answered, 10 of 10 pings answered, every one of the 22 frames with a good frame check, and the XIAO counted 0 bad.
- **The scope shows the timing grid.** A UART transmitter's edges land only on its 8.64 µs bit grid, and zoomed 4,000 times one edge is still one thin line.

The scope picture at the top of the web and PDF write-up ([figure](figures/scope-hero.svg)) comes from this session. The UART's 12 edges each fall within 0.8 ns of a line on its 8.64 µs bit grid; the edges of a tone program, which the timing tool flags, fall anywhere.

**Zoom in 4,000 times. Still one line.** The edge repeats to about 0.7 ns, a small fraction of the 20 ns clock that places it.

![The UART edge at 86.4 microseconds, ten bit times after the trigger, at 5 ns per division: rising and falling traces cross as one thin line](figures/scope-zoom.svg)

*Measured 10 Dec 2026 on the Basys 3 FPGA board with a Rohde & Schwarz RTB2004 scope: the grid line at 86.4 µs, ten bit times after the trigger, at 5 ns per division. Traced from the scope's screenshot (the saved data file holds a sweep with no edge). Probe: 1:1 wire leads. The command that drove the UART during this shot was not logged, so the bytes it sent are not on record.*

**One clock wide, whatever the host does.** In these captures, host traffic did not move or widen the response band; the response time belonged to the program.

![Three scope panels, no host traffic, host hammering, program memory rewritten: in each, Chronium's answer rises inside the same band one clock wide](figures/scope-reflex.svg)

*Measured 10 Dec 2026 on the Basys 3 FPGA board with a Rohde & Schwarz RTB2004 scope, infinite persistence. The answer crosses 1 V between 81.6 and 102.4 ns in all three cases. Grey line: the generator edge, from the scope's data. Bands: Chronium's answer, traced from the scope's screenshots (that channel was not exported); trace thickness makes the width good to about ±2 ns, and no event count was taken. Which screenshot is which traffic case is inferred from the scope's save times.*

The scope agrees with one clock but does not tighten it: it took no event count, so the counted measurement is still the probe's above (5,000 to 20,000 edges per case).

**What this does not show**

- The audio results come from a phone microphone. The I²S clocks, the codec's clock and its outputs were not put on the scope, and audio into the chip was not tried.
- During program-memory writes the proof allows rare edges one clock late. None was seen on the scope, but the run was too short to expect one.
- The reflex input rang to about -1.2 V on its lead.
- No SPI or USB device has answered yet.

[Every result of the session (14), each with its weak point](verification.md#lab-session-10-december-every-result) · [All board results](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html#on-the-board)

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout: three engines, four memories.*

| | |
|---|---|
| Memories | three 512 × 16 SRAM blocks (programs), one 1,024 × 16 (packet RAM) |
| Setup slack at 66 MHz, slow corner, template I/O constraints | +0.617 ns |
| DRC, LVS, antenna | 0, 0, 0; precheck passes; LVS treats cells and SRAMs as black boxes |

The firmware assumes 50 MHz, and that is where the timing evidence is strongest: our own constraints, stricter than the template's, pass there in every case, with at least +1.399 ns of setup slack. The layout also passes the template STA at 66 MHz (generic I/O constraints, one RC corner), but our own constraints miss at 66 MHz with 5 ns pad delays ([Limits](#limits)). Power is an estimate: about 13 mW at 50 MHz, from gate-level activity ([power](power.md)). The worst IR drop is 10.9 mV (1.01%) at 1.08 V. [Sign-off run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) · [our constraints and IR drop](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) · [details](signoff-extra.md) · [Timing, power and IR-drop records](verification.md#4-known-limits)

Area, from the flow's final cell report. The core is 1,208,173 µm²; percentages are of the core.

| Kind | Cells | Area (µm²) | Share of core |
|---|---|---|---|
| SRAM macros | 4 | 215,602 | 17.8% |
| Logic | 24,309 | 232,009 | 19.2% |
| Flip-flops and latches | 2,430 | 119,097 | 9.9% |
| Timing-repair buffers | 13,079 | 159,898 | 13.2% |
| **Placed total** | **40,549** | **741,747** | **61.4%** |
| Fill | 54,280 | 422,525 | 35.0% |

Utilisation is 61.4% with the macros. Routing sets the limit, not area: a placement density setting above 55% did not route, about 30% of the standard-cell area is repair buffers, and two trials of a fourth engine did not route. [Area and timing records](verification.md#records-behind-the-write-up)

## Limits

- No silicon. The same RTL runs on a Basys 3 FPGA board. An XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (cause not found) leave that witness a FAIL. An SGTL5000 audio codec and an RP2040's I²C block have answered over I²C; no SPI or USB device has answered yet.
- The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits do not depend on the data. Which shipped programs qualify comes from the tested, unproved timing tool (18 of the 48 pin-writing configurations), and only uart_tx is proved end to end.
- The blind tests were transmitters judged in simulation; the agents could read the decoder source.
- Through SPI a register write takes about 220 clocks, so FlexRay and LFAST cannot be fed fast enough.
- How the 67 were counted: 60 by the end of Round 3 and 7 in Round 4 (second attempts by fresh agents, five of them after an access breach). Two counted passes use host help. [Round by round](verification.md#blind-tests-rounds-and-counts)
- On the RTL, 3 of the 68 attempts do not decode: LFAST and FlexRay need a host word every 100 to 160 clocks, and dcf77 misses its first minute marker. No attempt has been rerun on the board.
- Our own timing constraints miss at 66 MHz by up to 0.8 ns with 5 ns pads, and at 60 MHz by 0.10 ns if the clock is high for 55% of the period. Input hold is negative (-1.37 ns slow); every `ui_in`/`uio_in` pin enters a two-flop synchroniser, so a change at the clock edge moves by at most one clock. `rst_n` is not synchronised ([details](signoff-extra.md#what-the-negative-input-hold-means)).
- The 48 weakened proofs run in a reduced harness. The reflex proof covers one program. The manual proof covers one engine, not clocks where the host or DMA touches it, nor the shared packet RAM, DMA and multiplier.
- The same AI model family wrote the chip, the blind attempts and the audits of those attempts.
- In the lab, the SGTL5000 codec stopped answering once when its clock stopped mid-run, until it was power-cycled.

[Bench plan](real-devices.md) · [All limits](verification.md#4-known-limits)

## Check it yourself

Once, from the repository root (Python 3.12; check 2 also needs yosys and yices, and check 3 run locally needs Icarus Verilog 12; all are in the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1), or install them: macOS `brew install python@3.12 yosys yices2` (Homebrew no longer ships Icarus 12, so run check 3 in the Codespace); Ubuntu 24.04 `sudo apt install python3-venv python3-dev iverilog make` plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH`, so Ubuntu's Icarus 12 stays first): `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see | Record |
|---|---|---|---|
| 1. A 6-instruction program sends text on a pin (1 s) | `(cd sw && python3 hello_uart.py)` | `Hi` | [Program](../sw/hello_uart.py) |
| 2. Data cannot add a pin-change instant in one engine (1 min) | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` | Whole chip, 47 min: [CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) |
| 3. The RTL equals the Python model on every clock (in CI; 15 min locally with `./reproduce.sh --only cosim -j4`) | open the run | lockstep, 150 random programs x 3,000 clocks per CI run | [Long run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) |
| 4. A blind-written protocol passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | [sigrok-cli replay](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |
| 5. Shipped firmware passes sigrok's decoders, run in-process by the project's Python harness; `sigrok-cli` itself runs in CI (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` | [sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |

All checks at once: `./reproduce.sh -j4` (30 to 45 minutes on four cores). On clean machines all five pass on Ubuntu 24.04. On macOS four pass and check 3 cannot run, because Homebrew no longer ships Icarus 12. The clean-machine run shows red for that reason: its two Ubuntu jobs are green, and its macOS job counts the skipped check as a failure ([repro check](repro-check.md), [run 48473470266](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48473470266)).
