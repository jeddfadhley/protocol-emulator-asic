<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition. It is the story: at most 2,700 words of
prose, and no sentence in the opening (everything above "How Chronium works") longer than 25 words
(tools/selfcheck.py counts both).
Records, run tables and caveats live in docs/verification.md ("Records behind the write-up" and "Lab session,
10 December: every result"). Caveats have one home here: the Limits table.
Numbers are sitenums values; tools/selfcheck.py checks the numbers, not the wording.
The story's counts: 49 of the 50 decoders the chip had no program for (67 of 68 over the full set), 17 of the 48
programs that drive pins, one clock, 50 MHz.
The site (docs/site/front.py) puts the paragraphs before the first figure under the title, above the scroll moment, and
the paragraphs after it (the three results and the limits line) right below the scroll moment. It
links these "## " headings: Measured on an FPGA board, Protocols, Hardware and area, Limits, Check it yourself, and the
"### " heading A scope and real devices (10 December). Keep those names. tools/readme_literal.py and the repro-check
workflow run the "Check it yourself" install lines, the "Once" line and the table literally.
The first figure becomes the page's opening picture. docs/figures/make_writeup_figures.py draws every wu-*.svg.
-->

# Chronium: a programmable protocol chip with timing you can trust

Chronium is one chip that speaks many hardware protocols. Each protocol is a short program, so a new protocol costs a new program, not a new chip.

A protocol is a timing agreement. The receiver reads the wire at set moments. A fixed circuit gets the timing right but cannot learn a new protocol. A small processor can learn one, but its firmware takes a different number of steps for a 1 than for a 0. The edges then drift with the data. A late edge makes the receiver read the wrong bit. That is a wrong LED colour, a corrupted packet or a missed motor step. Faster protocols tolerate less drift.

Chronium keeps the firmware and removes the drift. Data cannot move a pin change to another clock tick.

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*Top: a demonstration program, not shipped, that branches on each bit. It drifts by up to 400 ns. Bottom: Chronium's shipped transmitter, where no edge moves.*

**The timing claim was proved.** A solver proves, on the whole chip's design, that data cannot move a pin change to another clock tick. The condition is that the program's branches and waits ignore the data.

**A second prediction was measured.** A proof says the chip answers an input within a band one clock wide. On an FPGA board the band was one clock, 20 ns. During program writes, 8 of 20,000 edges came one clock later, as that proof allows.

**Tools the AI did not write checked it.** AI wrote the code, so no claim counted until a check confirmed it. sigrok is an open-source logic-analyser toolkit. The chip had no program for 50 of its decoders. AI agents with no project history wrote a transmitter for each, and the decoders accepted 49. Over the full set they accepted 67 of 68.

**Real devices answered.** On the same board, an audio codec, an I²C target and a network stack answered Chronium. A Mac took the board as a USB keyboard.

**Three limits up front.** The guarantee is opt-in. A program earns it by never branching or waiting on the data. 17 of the 48 shipped programs that drive pins are written that way. The rest, such as CAN and USB, must let the data change the timing. Edge times count from the moment the program takes its data, and the host decides that moment. The blind tests were transmit only, judged in simulation. There is no silicon yet. [Limits](#limits) · [Check it yourself](#check-it-yourself)

## How Chronium works

Three identical engines share the pins. A host loads the programs over SPI, and three protocols can run at once.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

An engine counts **ticks**. One tick is `CLKDIV + 1` chip clocks. Every instruction takes exactly `1 + delay` ticks, plus any ticks it spends waiting. Changing a pin costs no time. [Tick rule](isa.md#21-ticks-and-timing)

This is the whole UART transmitter, as shipped. The number in brackets is the delay, in extra ticks.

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

No line asks what the bit is. The loop counts bits in `x` and never tests one. The stop bit's 8 ticks are 6 on its own line and 2 after it. The assembler's timing tool ends its report on this program with one line.

```
; not flagged (X = 7): data cannot move a pin write to another tick; it chooses only the values written and, through a `skip`, whether a listed write happens. Tested, not proved: docs/timing-soundness.md
```

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*One tick ruler for the same program. Each data bit is 8 ticks, so bit 3 starts at tick 33, 3.30 µs in.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

So every edge time is a sum, and the timing tool does the sum. It lists the tick of every pin write and names every line that decides on data. [Full output, and a flagged program](verification.md#records-behind-the-write-up)

CAN and USB insert stuffing bits, and an Ethernet frame can be any length. The tool flags programs like these, 31 in all. The other 17 carry the guarantee. UART transmit, the SPI controller and the WS2812 LED driver are among them. For the best-known protocols, the reason for a flag is one of three.

| Why data can move an edge | Protocols | What stays fixed |
|---|---|---|
| The protocol requires it: bit stuffing, arbitration, START and STOP | CAN, USB, both I²C programs | `i2c_stream` plays fixed-rate symbols, but it drives the clock line from the data and then waits for it |
| The frame length varies | Ethernet | Timing within a frame |
| The host's command chooses read or write and the cycle count | JTAG, SWD, MDIO | Gaps between commands are whole bits |

[Reasons, program by program](timing-table.md)

**What the extra hardware buys.** The instruction set follows PIO, the RP2040's programmable I/O block. Four PIO state machines share one 32-instruction memory. Chronium keeps PIO's fixed instruction timing and gives each engine 512 instructions. Five additions do on the chip what PIO leaves to a CPU, so USB and Ethernet fit in short programs.

| Addition | What it does | Shipped program that uses it |
|---|---|---|
| Line decoder | Recovers the bit clock and undoes NRZI, Manchester and bit stuffing | [`usb_fs_rx`](../sw/programs/usb_fs_rx.pasm) receives 12 Mbit/s USB in 36 instructions. [`can_rx_line`](../sw/programs/can_rx_line.pasm) is 42 instructions, against 64 without the decoder |
| CRC unit | Computes a CRC as the bits pass | [`eth_tx_fcs`](../sw/programs/eth_tx_fcs.pasm) appends Ethernet's CRC-32 on the chip |
| Packet memory with DMA | Feeds an engine up to one word per clock | The same Ethernet frame never waits for the host's slow SPI link |
| Half-clock pin writes | `late` moves a pin change by half a clock, 10 ns | `eth_tx_fcs` makes 10BASE-T's 50 ns half-bits from a 50 MHz clock |
| Wait timeouts with traps | A stuck wait jumps to recovery code | [`i2c_master`](../sw/programs/i2c_master.pasm) recovered on the board when a target held the clock |

[RP2040 datasheet, chapter 3](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) · [Each addition](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) · [Manual](isa.md#overview) · [Pins](../info.yaml)

## Protocols we never wrote

Each of sigrok's 68 logic-level decoders became a target for one fresh agent. The counting rules were fixed before Round 3 and applied to all rounds. Each agent had the manual, the judge and the decoder's source, and nothing from the project's history.

| Targets | Transmitters sigrok accepted |
|---|---|
| 50 decoders the chip had no program for | 49 |
| 18 protocols the chip already ran, rewritten | 18 |
| All 68 | 67, of which 60 by the first agent and 7 by a second, fresh agent |

The 50 are 43 protocols and 7 measurement decoders. The 68th passed later, after a fault in the test rig was fixed, and is not counted. [Every decoder](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Round by round](verification.md#blind-tests-rounds-and-counts)

Those results come from a Python model of the chip. All the attempts were [rerun on the RTL](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059), the chip's design in Verilog, through the SPI pins. There, 65 of 68 attempts decode. Limits names the three. The RTL matched the model on every clock. [Rules of the rerun](../stranger/RTL-SPI-ALL.md)

**Maple Bus** shows an agent using the chip in a way nobody designed. Maple Bus is the Dreamcast controller bus. Each frame ends with the XOR of its bytes. The chip has no XOR instruction. The agent set the CRC unit's polynomial to x⁸ + 1, which computes the same value. Its transmitter is 42 instructions long, and the host computes nothing. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus)

## Protocols

The competition names nine protocols. Each has at least one direction as a short program. The table says what checks each one. [Catalogue of 27 protocols](new-protocols.md#every-program-with-its-size)

| Protocol | Program (instructions) | Checked in simulation by |
|---|---|---|
| UART | `uart_tx` 6, `uart_rx` 11 | sigrok; bounded proof (1–2 frames) |
| SPI controller and device | `spi_master` 4, `spi_device` 19 | sigrok; bounded proof (controller, 1–2 frames) |
| I²C controller | `i2c_master` 27 | sigrok; bounded proof (1–2 frames) |
| USB low speed | `usb_ls_tx` 8, `usb_ls_rx` 10; device 346; keyboard 363 | sigrok |
| USB full speed, receive | `usb_fs_rx` 36 | device model |
| 10BASE-T Ethernet | `eth_tx_fcs` 31, `eth_rx_line` 31 | bounded proof (`eth_tx`, 1–2 frames); device model |
| JTAG, SWD, PS/2 | 7, 13, 29 | sigrok |
| CAN | `can_tx` 21, `can_rx_line` 42 | sigrok |

## Measured on an FPGA board

The same RTL runs on a Basys 3 FPGA board. This is an FPGA, not silicon. On 10 December we took the board to a university lab, with an oscilloscope and real devices. [Every result, each with its weak point](verification.md#lab-session-10-december-every-result) · [Data and logs](../test/board/2026-12-10-lab/README.md)

![Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between](figures/scope-grid.svg)

*Redrawn from a scope's saved data and screenshots, one session. Top: a tone, edges set by the note. Bottom: a UART, on its 8.64 µs grid.*

### A scope and real devices (10 December)

- **An audio codec answered.** Chronium clocked an SGTL5000 codec, configured it over I²C and sent it audio over I²S. The codec returned its chip ID, and a melody played through its headphone output.
- **An I²C target answered while holding the clock.** A XIAO RP2040 microcontroller acted as the target. 16 random bytes matched in each direction. When the target held the clock past the program's wait limit, the program trapped, recovered and read correctly again.
- **A network stack answered.** Chronium sent pings as 10 Mbit/s Ethernet frames to the lwIP stack on the XIAO. The stack answered all of them.
- **The scope showed the timing grid.** A UART has no clock wire, so each side keeps its own time. The transmitter's edges landed only on its 8.64 µs bit grid. In one capture of 12 edges, each was within 0.8 ns of a grid line.

At 5 ns per division, one grid line is still one thin line. Read from that screenshot, rising and falling edges cross within about 0.7 ns.

![The UART edge at 86.4 microseconds, ten bit times after the trigger, at 5 ns per division: rising and falling traces cross as one thin line](figures/scope-zoom.svg)

*Traced from a scope screenshot. One grid line, ten bit times after the trigger, at 5 ns per division: the edges cross as one thin line.*

A second test timed a **reflex**, a program that answers an input edge. It measures delay, not data independence. A proof predicts that the delay varies by one clock. A XIAO RP2040 timed the pins, sampling every 5 ns. The measured band was one clock wide, and host traffic did not move it. The proof allows one exception, an edge one clock late while the host writes program memory. 8 of 20,000 edges were late in exactly that case. [Method and raw data](board-probe.md)

![Three histograms of the reflex delay on the board, with no traffic, with the host busy talking to the chip, and with the host rewriting a program. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The reflex band is one clock (20.0 ns) wide. During program writes, 8 of 20,000 edges came one clock later.*

A USB host is strict. It wants each answer within 6.5 bit times, so the chip must answer on its own. That evening we wired the board to a Mac's USB port. One engine ran the shipped keyboard program. The Mac recognised it as a keyboard at 1.5 Mbit/s, USB's low speed. Chronium then typed 530 characters into a text editor, and the Mac took every key report. Python on the same Mac supplied the descriptors and the key codes. [Records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Chronium typed this into a Mac's text editor as a USB keyboard. Screenshot of 10 Dec 2026. [Clip of it typing](media/board/usb-keyboard-mac.mp4)*

Every board run keeps its raw captures, its commands and its verdict. [4 of the 13 runs](../test/board/README.md) record a FAIL. One FAIL found a real fault in the WS2812 LED program's timing, and we retimed the firmware. [The fault, the fix and the other board results](verification.md#records-behind-the-write-up) · [Clip: the board drawing a VGA picture](media/board/basys3-vga-clip.mp4)

## Built by AI, checked by three things it did not write

AI tools wrote nearly all of it. Claude wrote nearly all the RTL, the model, the assembler, the firmware, the tests, the proofs and these documents. OpenAI's GPT wrote five RTL fixes, a timing restructure of the core and the engine, one layout settings change and part of the proof work.

The owner led the project; the AI wrote the code. The owner decided what Chronium should do and which protocols mattered, read the research the agents gathered, and made the design calls: what the chip guarantees, what to build and what to cut, and when a result was strong enough to claim. The owner ran the hardware: wiring the FPGA board, the logic analyser and the USB and audio tests, and the oscilloscope measurements in the university lab. The owner wrote no code. Three checks are independent of the AI: sigrok's decoders, the sign-off tools and the board. The AI wrote the others, among them the model, the test benches, the proof harness and the timing tool. [How AI was used, and where it was wrong](ai-usage.md)

## Proved

A solver compares two copies of the whole chip. Both run the same program with different data. [The solver proves](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) that both copies can change a pin at the same instants only. The proof holds for runs of any length, on all 15 protocol output pins. Its condition is that branches and waits decide the same way in both copies. Deliberately weakened versions of the proof, built in a reduced harness, all fail. [Statement and assumptions](verification.md#2-the-timing-guarantee-step-by-step)

Two proofs support it.

![Three boxes. Top, the main proof: two copies of the whole chip, same program, different data, change their pins at the same instants only. Below it, two supporting proofs, each with an arrow up to the main one. Left, the manual matches the engine: one engine's RTL follows the manual's timing rule tick by tick. Right, reflex: a program answers an input edge exactly 3 clocks later, whatever the host does](figures/wu-proofs.svg)

*What each proof shows, and how the two support the main one.*

- **Reflex.** [A proof](../formal/lat_reflex.v) shows that the reflex program raises its output exactly 3 clocks after the clock edge that sees its input fall. Host traffic and the other engines cannot move it.
- **The manual matches the engine.** One engine's RTL [matches a spec](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) written from the manual, tick by tick, for any instruction word. [What it leaves out](verification.md#1-verification-matrix)

The timing tool and the proof check different conditions. The tool allows a data branch whose two paths take equal time, and the proof does not. The 17 programs the tool passes also meet the proof's condition. A separate check finds no branch or wait in them that reads data. To test the tool, we ran the shipped programs on the Python model with random data. All 210,980 edges fell on a tick the tool had listed. [Exhaustive check of short programs](verification.md#records-behind-the-write-up) · [Bounds and what stays assumed](timing-soundness.md)

## From model to layout

Each layer is checked against the layer before it. Every run is on the frozen design or on identical design files.

| Step | Result | Limit | Record |
|---|---|---|---|
| Model to RTL | The RTL matches the Python model on every clock, over 20 million random clocks | The bench drives the register bus, not the SPI pins | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) |
| RTL to gates | The routed netlist equals the RTL at 2,813 comparison points | Function only, no delays | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) |
| Gates to layout | The layout, read back from the file sent to the foundry, matches the sign-off netlist and is proved equal to the RTL | The SRAMs are black boxes | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299) |
| Gates with cell delays | 178 of 178 chip tests pass at three corners at 50 MHz | Cell delays only: no wire delays, no setup or hold checks, SRAMs untimed | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) · [corners](verification.md#gate-level-corners-power-on-and-every-program) |
| Programs on the gates | All 68 full programs equal the model on every output pin and clock | Typical corner. 72 programs ship, and the 4 machine-shortened variants are not run | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48646348452) · [which programs](gl-programs.md) |
| Power-on | With every flip-flop and memory word unknown, no unknown value reaches a pin after reset, in 212 simulations | Simulation of the gates, not silicon | [run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445324960) |

The gate level caught a real fault, now fixed. A pin fell briefly when reset released it. [Both bugs found](verification.md#3-two-bugs-found-by-verification)

Mutation testing plants bugs to see whether the tests notice. In the run declared in advance, the tests [caught 271 of 300](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043). After 5 tests were written against the survivors, they catch 282. [The survivors, one by one](verification.md#4a-the-tool-chosen-mutants-that-survived)

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout: three engines, four memories.*

Chronium targets IHP's 130 nm process and fills 8 × 4 tiles of a Tiny Tapeout chip. The guaranteed clock is 50 MHz, and the firmware assumes it. At that clock every setup check [passes under our own timing constraints](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657). The worst setup slack is +1.399 ns. The [signed-off layout](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) has no DRC, LVS or antenna errors, and the precheck passes. Power is [about 13 mW](power.md), estimated from gate-level activity. [Timing, power and IR-drop records](verification.md#4-known-limits) · [details](signoff-extra.md)

The picture below is a 96 × 54 µm sample, with heights and gaps exaggerated. The design draws nothing above Metal4. The upper metals belong to Tiny Tapeout's shared chip.

![A small block of standard cells with its layers pulled apart: indigo active areas at the bottom, coral polysilicon gates, white contacts, then lilac Metal1, pink Metal2, orange Metal3 and amber Metal4 on top, with white vias between the metals](media/render/exploded/chronium-layers-cells-1600.webp)

*Standard cells from the chip's real layout (GDS), layers pulled apart. Bottom to top: active areas, polysilicon, contacts, then Metal1 to Metal4 with vias.*

The area comes from the flow's final cell report. The core is 1,208,173 µm², and each share is of the core.

| Kind | Cells | Area (µm²) | Share of core |
|---|---|---|---|
| SRAM macros | 4 | 215,602 | 17.8% |
| Logic | 24,309 | 232,009 | 19.2% |
| Flip-flops and latches | 2,430 | 119,097 | 9.9% |
| Timing-repair buffers | 13,079 | 159,898 | 13.2% |
| Other buffers, clock tree and antenna diodes | 727 | 15,141 | 1.3% |
| **Placed total** | **40,549** | **741,747** | **61.4%** |
| Fill | 54,280 | 422,525 | 35.0% |
| Rest of the core, outside the cell report |  | 43,901 | 3.6% |

The cells fit, and the wires did not: routing sets the limit, not area. Repair buffers take about 30% of the standard-cell area. Two trials of a fourth engine did not route. [Area and timing records](verification.md#records-behind-the-write-up)

## Limits

Nine limits bear directly on the claims above. The smaller ones are in [All limits](verification.md#4-known-limits).

| Limit | What it means | Record |
|---|---|---|
| No silicon yet | Results come from simulation, proofs, layout analysis and an FPGA board. No SPI device has answered the board. The network stack answered over two 3.3 V logic wires, not through an Ethernet transformer, and the host built the frames and their checks | [board runs](../test/board/README.md) |
| The USB keyboard result is two runs on one Mac | It is low speed only, on the FPGA board. The engine did the wire protocol and every timed answer. Python on the same Mac chose the descriptors and the key codes. No analyser watched the wires, and the pins' fast edges are outside the USB electrical rules | [records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md) |
| The scope captures are thin | The scope figures are redrawn from saved data and screenshots of one session. The command that drove the UART was not logged, and the lab tool's own verdict for that step is FAIL. The 0.8 ns figure comes from one capture of 12 edges | [lab results](verification.md#lab-session-10-december-every-result) |
| The guarantee needs branches and waits that ignore the data | The timing tool decides which programs qualify. It passes 17 of the 48 programs that drive pins. It is tested, not proved, and only `uart_tx` is proved end to end. The guarantee fixes when edges can occur, counted from when the program takes its data. It does not show that the timing meets a protocol | [tool bounds](timing-soundness.md) · [which programs](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html#guarantee) |
| The proof stops at the digital pad edge | It leaves out pad delay, glitches, the SPI MISO pin and the memories | [statement](verification.md#2-the-timing-guarantee-step-by-step) |
| Blind tests were transmit only, in simulation | They say nothing about receiving or real wires. The agents could read each decoder's source, so a pass does not show that the manual alone suffices | [rules](../stranger/README.md#the-rules) |
| 50 of the 68 blind targets were new to the chip | The chip already ran the other 18. Their agents did not get the shipped program, but the manual teaches a UART transmitter and names the rest. Two passes use host help. Two declare a slower chip clock. Nine were written for an earlier manual | [round by round](verification.md#blind-tests-rounds-and-counts) |
| 3 of the 68 attempts fail on the RTL | Over SPI a register write takes about 220 clocks. FlexRay and LFAST need a word every 100 to 160 clocks. dcf77 misses its first minute marker | [rerun](../stranger/RTL-SPI-ALL.md) |
| 50 MHz is the guaranteed clock | At 60 MHz the slow corner misses by 0.101 ns with 5 ns pad delays and a 55% duty cycle | [sign-off checks](signoff-extra.md) |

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

All checks at once: `./reproduce.sh -j4`, which takes 30 to 45 minutes on four cores. Check 3 needs Icarus Verilog 12, which Homebrew no longer ships. On macOS, run it in the Codespace.
