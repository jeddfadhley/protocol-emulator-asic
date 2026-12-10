<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition. About 2,000 words: the story, with the
records behind links. Run numbers, exclusion lists and long tables live in docs/verification.md.
Numbers are sitenums values and STORY_LINE (the lead), STORY_SENTENCE and STORY_CONDITION (opening the story paragraph), the blind headline and sub-line and the four canonical
limits are verbatim from docs/site/sitenums.py (tools/selfcheck.py checks all of it).
The site (docs/site/front.py) puts the paragraphs before the first figure under the title, above the scroll moment, and
links these "## " headings: Measured on an FPGA board, Protocols, Hardware and area, Limits, Check it yourself. Keep
those names; tools/readme_literal.py runs the "Check it yourself" table literally.
The first figure becomes the page's opening picture. docs/figures/make_writeup_figures.py draws every wu-*.svg.
-->

# Clock-correct.

The data can't move an edge.

Chronium runs hardware protocols as firmware. The program fixes the instants at which a pin can change; the data only chooses whether it does. This holds for programs whose branches and waits do not depend on the data. A timing tool flags programs that fail this; it is tested, not proved. The guarantee holds today for 17 of the 48 shipped pin-writing configurations, among them the UART, SPI, I²C (stream mode), I²S, IrDA, DShot, PDM, PRBS, VGA and SD command programs; others, such as the main I²C program and USB, are flagged because the data or the bus can move an edge, and are checked by tests instead. One chip speaks many protocols, each loaded as a short program. Most protocols are defined by timing, and firmware written the usual way lets the data shift the edges.

Three things back the claim: proofs on the chip's design, 67 of 68 outside decoders accepting transmitters that fresh AI agents wrote blind (60 at the first attempt; in simulation, transmit only), and a one-clock spread measured on an FPGA board. [Limits](#limits) · [Check it yourself](#check-it-yourself)

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves](figures/wu-claim.svg)

*Top: a transmitter written the usual way, branching on each bit (not a shipped program; the assembler flags it). Bottom: the shipped one. The dashed lines are fixed by the program; the data only chooses which of them carry an edge.*

## The problem

The competition asks for one chip that speaks UART, SPI and I²C, then USB, Ethernet, JTAG, SWD, PS/2 and CAN.

A fixed circuit per protocol cannot learn a new one. A small processor can, but its firmware usually tests each bit and branches, and the two paths take different times. An edge then lands wherever the code path puts it, as in the top trace above. Chronium keeps the firmware and removes the drift, for programs that do not branch or wait on the data.

## How Chronium works

Three identical engines, each with its own program memory, share the pins (IHP 130 nm, Tiny Tapeout 8 × 4 tiles). A host loads the programs over SPI, and three protocols can run at once.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

An engine counts **ticks**: one tick is `CLKDIV + 1` chip clocks. Every instruction takes exactly `1 + delay` ticks, plus any ticks spent waiting, and can change pins at no extra cost. [Tick rule](isa.md#21-ticks-and-timing)

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*The shipped UART transmitter. Each data bit is 8 ticks whatever its value, so every edge time is a sum.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

The assembler does the sum. Its timing pass lists the tick of every pin write and flags the data decisions it can see. [Example output](verification.md#records-behind-the-write-up)

| Of the 73 shipped program configurations | |
|---|---|
| 17 | write pins on fixed ticks for all data |
| 31 | are flagged: a length, a duration or a received bit can move a write, and the tool names the line |
| 25 | write no output pin |

Of the 48 shipped pin-writing configurations, 17 qualify by this tool, UART transmit and the SPI controller among them. The main I²C program, USB, Ethernet, CAN, JTAG, SWD and MDIO are flagged, for three kinds of reason. In CAN, USB and I²C the protocol itself lets the data move an edge: bit stuffing in CAN and USB, arbitration in CAN, and in I²C the START and STOP conditions, which change the number of clock pulses; a host that plans an I²C transfer as fixed-rate bus symbols gets the guarantee (`i2c_stream`). In Ethernet only the frame length moves, which is variable by design; timing within a frame is fixed. In JTAG, SWD and MDIO the host's command chooses read or write and the cycle count, so they are flagged, but the gaps between commands are whole bits, on the bit grid. WS2812 is flagged by a firmware choice (a 1 bit is one tick longer than a 0). [Reasons, program by program](timing-table.md)

The instruction set follows the RP2040's PIO, a small programmable I/O block, and adds waits with timeouts, a CRC unit, a line decoder for USB, CAN and Ethernet receivers, and pin writes half a clock late. [Manual](isa.md#overview) · [Pins](../info.yaml)

## Protocols

Every protocol the brief names has at least one direction as a short program. Most are checked by something the project did not write: sigrok, an open-source logic-analyser toolkit whose decoders read raw signals, or a proof against the protocol's rules. Two rows use the project's own device models. All of this is simulation. [Catalogue of 27 protocols](new-protocols.md#every-program-with-its-size)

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

## The evidence

AI wrote all of it: AI tools (Claude, and for some RTL and proof work OpenAI's GPT) wrote the RTL (the chip's design, in Verilog), model, assembler, firmware, tests, proofs and documents. The owner directed the work, made the decisions and ran the hardware. So no claim counted until a check confirmed it, preferably one the AI did not design. Four rungs follow: blind tests, proofs, checks from model to layout, and a board. [How AI was used](ai-usage.md)

## Protocols nobody on the project wrote

sigrok has 68 decoders that read raw logic signals. A fresh AI agent wrote a transmitter for each, and sigrok judged it.

**67 of 68**: sigrok logic-level decoders accept a transmitter written blind by a fresh AI agent: 60 of 68 at the first attempt, 67 with retries; the 68th passed in a labelled follow-up (ir_irmp, after a rig fix). The 67 is the strict count, under rules written down beforehand ("pre-registered"), on the reference model, transmitters only. Fresh AI agents had the manual, the example programs, the assembler, the reference model, the judge and the sigrok decoder's source, and no project history; it is not a hidden test. [How the 67 were counted](#limits) · [Every decoder](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Round by round](verification.md#blind-tests-rounds-and-counts)

Rerun through the real SPI pins on the RTL, 65 of 68 attempts decode, and the RTL equals the model on every clock ([run 48439202059](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059), [pre-registered](../stranger/RTL-SPI-ALL.md)). Private container replays of the sigrok-cli judges give the same verdicts: 28 agree, 0 differ ([replays](../stranger/REPLAYS-RESULTS.md)).

**Maple Bus**, the Dreamcast controller bus, shows an agent using the chip in a way nobody designed. Each frame ends with the XOR of its bytes and the chip has no XOR instruction, so the agent set the CRC polynomial to x⁸ + 1, which computes exactly that. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus)

## Proved

A solver compares two copies of the whole chip running the same program with different data. For runs of any length, on all 15 protocol output pins, the set of instants at which either copy can change a pin is the same, as long as both copies' branches and waits decide the same way. The data can still choose which of those instants carry an edge. 48 deliberately weakened versions of the proof must fail, in a reduced harness, and all 48 do. [Statement and assumptions](verification.md#2-the-timing-guarantee-step-by-step) · [run 48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770)

Two smaller proofs support it:

- **Reflex.** A shipped program raises an output exactly 3 clocks after the clock edge that sees its input fall. Host traffic and the other engines cannot move it, except that each host write into that engine's program memory adds exactly one clock. [Theorem](../formal/lat_reflex.v)
- **The manual matches the engine.** One engine's RTL matches a spec written from the manual, tick by tick, for any instruction word. [formal/isa.sh](../formal/isa.sh) · [run 48385506852](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) · [What it leaves out](verification.md#1-verification-matrix)

The timing tool checks the first proof's condition, program by program. In a test of the tool on the reference model with random data, 210,602 edges all fell on a listed tick, with 0 mismatches. A bounded exhaustive check ran all 1,984,944 programs of two to four instructions over fixed instruction sets: in none that the tool passes did the data change when a pin is written. [Bounds and what stays assumed](timing-soundness.md)

## From model to layout

Each layer is checked against the layer before it.

- **Model to RTL.** The RTL matches the Python reference model on every clock over 20 million random clocks. [run 48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550)
- **RTL to gates.** The synthesised gates equal the RTL at 2,813 comparison points. [run 48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294)
- **Gates to layout.** The layout, read back from the GDS (the file sent to the foundry), matches the sign-off netlist and is proved equal to the RTL, with the SRAMs as black boxes. [run 48418705299](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299)
- **With delays.** Timed gate-level tests at a 20 ns clock (50 MHz), with cell delays only, pass 178 of 178 at three corners; at a 15.15 ns clock (66 MHz), 181 of 181. [run 48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) · [66 MHz run 48442610619](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619). At 66 MHz the slow and fast corners each pass 178 of 178 chip tests, and 200 of 200 random programs equal the model at every pin ([run 48419321349](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48419321349), [run 48445320927](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445320927)).
- **Every program on the gates.** Every shipped program ran on the signed-off timed netlist: 154 jobs, 11,286,034 clocks, every output pin equal to the model on every clock, 0 mismatches ([run 48440733149](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48440733149)).
- **Power-on.** With every flip-flop and memory word unknown at power-on, no unknown value reaches a pin, an output enable or engine timing state after reset, in 212 fresh simulations ([run 48445324960](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445324960)).

Mutation testing plants bugs to see whether the tests notice: 271 of 300 killed in the pre-declared run, on an earlier commit ([run 47550608043](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043)); 282 of 300 killed on the lock commit (the frozen design), after 5 tests were written against the first survivors ([run 48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)). [The survivors, one by one](verification.md#4a-the-tool-chosen-mutants-that-survived)

The gate level also caught a real fault, a pin that fell briefly when reset released it, now fixed. [Both bugs found](verification.md#3-two-bugs-found-by-verification)

## Measured on an FPGA board

The same RTL was loaded onto a Basys 3 FPGA board. A XIAO RP2040 microcontroller timed the pins, sampling every 5 ns. The reflex proof predicts a delay that spreads over one clock, plus one more clock only while the host writes program memory. [Method and raw data](board-probe.md)

![Three histograms of the reflex delay on the board, with no traffic, with the host hammering the chip, and with the host writing program memory. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The reflex band is one clock (20.0 ns) wide and does not move when the host is busy. The 8 late edges sit in the band one clock later, the one case the proof allows. The pink band is one sample wider than a clock because the sampler adds 5 ns; its position is the board's wire delay, fitted.*

Each board run is kept as a **witness folder**: raw captures, logs, commands, and every datasheet limit next to the value measured. Of the 10 witness folders, 4 record a FAIL, and all are kept. [test/board](../test/board/README.md) One FAIL found a real fault. The WS2812 LED capture decodes correctly, but both low times were outside the datasheet's ±150 ns: 955 to 960 ns and 355 to 360 ns.

![Four rows, one per WS2812 pulse width, each with the datasheet window, the value measured on the board and the value the corrected firmware gives; both measured low times sit just outside their windows](figures/wu-ws2812.svg)

*The firmware was retimed ([d41a6622](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622)); the new widths are calculated from the tick rule. That run's verdict stays FAIL; the board was then recaptured with the fix and the low times measured 835 to 840 ns and 470 to 480 ns, inside the WS2812 and earlier WS2812B windows. The current WS2812B V5 datasheet asks for a 1-bit low time of at least 580 ns, so the [spec audit](spec-audit.md) lengthened it to 600 ns. That program has not been captured on the board yet.* [The run](../test/board/2026-12-09-capture/README.md) · [The recapture](../test/board/2026-12-09-capture-ws2812/README.md)

[All board results](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html#on-the-board)

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout: three engines, four memories.*

| | |
|---|---|
| Memories | three 512 × 16 SRAM blocks (programs), one 1,024 × 16 (packet RAM) |
| Setup slack at 66 MHz, slow corner, template I/O constraints | +0.617 ns |
| DRC, LVS, antenna | 0, 0, 0; precheck passes; LVS treats cells and SRAMs as black boxes |

The firmware assumes 50 MHz. The layout passes the template STA at 66 MHz (generic I/O constraints, one RC corner). Timed gate-level simulation passes at 66 MHz on all three corners. Our own timing constraints pass at 50 MHz; at 66 MHz they pass with 4 ns pad delays and miss by up to 0.8 ns with 5 ns pads (falling-edge-to-pad paths). At 60 MHz, which Tiny Tapeout confirmed is OK for the demo board, they pass with 5 ns pads at a 50% duty cycle (+0.733 ns) and miss by 0.10 ns only if the clock is high for 55% of the period. The flow's vectorless power estimate at 66 MHz is 17.9 mW typical and 22.3 mW at the fast corner; about 13 mW at 50 MHz from gate-level activity ([power](power.md)). IR drop with 26 voltage sources per net at the strap tops: worst 10.9 mV (1.01%) at 1.08 V with the Ethernet loopback workload, 9.6 mV without it. [Sign-off run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) · [our constraints and IR drop](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) · [details](signoff-extra.md)

Area, from the flow's final cell report. The core is 1,208,173 µm² (8 × 4 tiles); percentages are of the core. Two rows under 1.5% are left to the full table.

| Kind | Cells | Area (µm²) | Share of core |
|---|---|---|---|
| SRAM macros | 4 | 215,602 | 17.8% |
| Logic | 24,309 | 232,009 | 19.2% |
| Flip-flops and latches | 2,430 | 119,097 | 9.9% |
| Timing-repair buffers | 13,079 | 159,898 | 13.2% |
| **Placed total** | **40,549** | **741,747** | **61.4%** |
| Fill | 54,280 | 422,525 | 35.0% |

Utilisation is 61.4% with the macros. Routing sets the limit, not area: with this flow configuration a placement density setting above 55% did not route (timing-driven placement then raised its own target to 60.5%), about 30% of the standard-cell area is repair buffers, and two trials of a fourth engine did not route. [Area and timing records](verification.md#records-behind-the-write-up)

## Limits

- No silicon. The same RTL runs on a Basys 3 FPGA board. An XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (cause not found) leave that witness a FAIL. No I²C, SPI or USB device has answered yet.
- The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits do not depend on the data. Which shipped programs qualify comes from the tested, unproved timing tool (17 of the 48 pin-writing configurations), and only uart_tx is proved end to end.
- The blind tests were transmitters judged in simulation; the agents could read the decoder source.
- Through SPI a register write takes about 220 clocks, so FlexRay and LFAST cannot be fed fast enough.
- How the 67 were counted. Counted under the rules fixed before Round 3: 60 by the end of Round 3 (tests 1 and 2, the sweep and Round 3, each at its first attempt; draw 1's nine were written for the earlier v4 manual and pass unchanged on this chip's model) and 7 in Round 4 (second attempts by fresh agents: five after an access breach, two after a harness fault or a failed first attempt). Two counted passes use host help (morse, usb_power_delivery). Judged by sigrok on the reference model, transmitters only. The sweep's attempts were committed after its seed was published. dcf77 and ir_nec declare slower chip clocks (10 kHz and 1 MHz).
- On the RTL, 3 of the 68 attempts do not decode: LFAST and FlexRay need a host word every 100 to 160 clocks, and an SPI write takes about 220; dcf77, at its declared 10 kHz clock, misses its first minute marker. No attempt has been rerun on the board.
- Our own timing constraints miss at 66 MHz by up to 0.8 ns with 5 ns pads, and at 60 MHz by 0.10 ns if the clock is high for 55% of the period, on pad outputs launched on the falling edge. Input hold is negative (-1.37 ns slow) for an input that changes at the clock edge; every `ui_in`/`uio_in` pin enters a two-flop synchroniser, so a change moves by at most one clock. `rst_n` is not synchronised ([details](signoff-extra.md#what-the-negative-input-hold-means)).
- The 48 weakened proofs run in a reduced harness. The reflex proof covers one program. The manual proof covers one engine, not clocks where the host or DMA touches it, nor the shared packet RAM, DMA and multiplier.
- The same AI model family wrote the chip, the blind attempts and the audits of those attempts.

[Bench plan](real-devices.md) · [All limits](verification.md#4-known-limits)

## Check it yourself

Once, from the repository root (Python 3.12; check 2 also needs yosys and yices, and check 3 run locally needs Icarus Verilog; all are in the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1), or install them: macOS `brew install python@3.12 yosys yices2` (check 3 needs Icarus 12, which Homebrew no longer ships, so on a Mac run check 3 in the Codespace); Ubuntu 24.04 `sudo apt install python3-venv python3-dev iverilog make` plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH`, so that its newer Icarus does not replace Ubuntu's Icarus 12): `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see | Record |
|---|---|---|---|
| 1. A 6-instruction program sends text on a pin (1 s) | `(cd sw && python3 hello_uart.py)` | `Hi` | [Program](../sw/hello_uart.py) |
| 2. Data cannot add a pin-change instant in one engine (1 min) | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` | Whole chip, 47 min: [CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) |
| 3. The RTL equals the Python model on every clock (in CI; 15 min locally with `./reproduce.sh --only cosim -j4`) | open the run | lockstep, 150 random programs x 3,000 clocks per CI run | [Long run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) |
| 4. A blind-written protocol passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | [sigrok-cli replay](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |
| 5. Shipped firmware passes sigrok's decoders, run in-process by the project's Python harness; `sigrok-cli` itself runs in CI (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` | [sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |

All checks at once: `./reproduce.sh -j4` (30 to 45 minutes on four cores). On clean machines all five pass on Ubuntu 24.04; on macOS checks 1, 2, 4 and 5 pass and check 3 runs in the Codespace ([repro check](repro-check.md), [run 48473470266](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48473470266)).
