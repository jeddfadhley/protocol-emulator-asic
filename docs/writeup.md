<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition. It is the story, in the owner's first person:
at most 2,500 words as a reader sees them, tables included, and no sentence in the opening (everything above
"How it works") longer than 25 words (tools/selfcheck.py checks the opening and the prose count).
Rules: private/drafts/WRITING-GUIDE.md. Caveats have one home here: "What it does not do". Records, run tables and the
long limits list live in docs/verification.md.
Numbers are sitenums values; tools/selfcheck.py checks the numbers, not the wording.
The story's counts: 49 of the 50 decoders the chip had no program for (67 of 68 over the full set), 17 of the 48
programs that drive pins, one clock, 50 MHz. Other counts sit in tables. Every decoder count comes from ONE table
(model / RTL / board x new 50 / rewritten 18 / all 68) in "Can it run protocols nobody wrote for it?"; change a count
there first. The intro, the problem paragraph and "Key takeaways" are the owner's own sentences.
The site (docs/site/front.py) puts the paragraphs before the first figure under the title, above the scroll moment, and
what follows the figure (what I have today, the try-it line) right below it. It links these "## " headings:
Measured on an FPGA board, Hardware and area, What it does not do, Check it yourself, and the "### " heading A scope and
real devices (10 December). Keep those names. tools/readme_literal.py and the repro-check workflow run the "Check it
yourself" install lines, the "Once" line and the table literally.
The page is web only: no PDF is built or linked (owner, 11 Dec).
The first figure becomes the page's opening picture. docs/figures/make_writeup_figures.py draws every wu-*.svg.
-->

# Chronium: a verified protocol emulator that keeps time

Chronium is one chip that speaks many hardware protocols, each as a short program. It is flexible enough for every protocol that was named. New programs for [46 more logic-analyser decoders](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) ran on the frozen design. Its timing can be checked before a program runs, and the design runs on a real FPGA board.

A protocol is a timing agreement, and usually a fixed circuit keeps only the one it was built for. A small processor can learn a new protocol, but its firmware takes different paths for a 1 and a 0. The edges then drift with the data, and the receiver reads the wrong bit. I wanted to create a chip that learns a protocol as a program and still puts every edge where the program says.

[PIO](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf), the RP2040's programmable I/O block, already gives every instruction a fixed time, and Chronium follows it. Chronium adds a tool that names each line where data can move an edge. It adds a proof that data moves no edge when branches and waits ignore it. It adds a CRC unit, a line decoder and a packet memory, so USB and Ethernet fit in short programs.

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*Top: firmware that branches on each bit, written for this figure and not shipped. Its edges land up to 400 ns late. Bottom: Chronium's shipped UART transmitter, where no edge moves.*

**What I have today**

- **Many protocols.** Each of the nine named protocols has a program. sigrok is an open-source logic-analyser toolkit, and the chip had no program for 50 of its decoders. Fresh AI agents wrote a transmitter for each, and [the decoders accepted 49](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) on the chip's Python model. On the chip's design, through its pins, 46 of those decode again. Over the full set the decoders accepted 67 of 68.
- **Fewer on a board.** Round 6 ran 37 of those transmitters on an FPGA board, against a published prediction of 31 passes. There 19 decoded, 14 failed and 4 hit faults in the test rig. Only one of the two planned judges ran. [The cause](#can-it-run-protocols-nobody-wrote-for-it)
- **Timing you can check.** A solver [proves](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) that data cannot move a pin change to another clock tick. The proof needs a program whose branches and waits ignore the data. 17 of the 48 shipped programs that drive pins are written that way. The other 31 are flagged, because protocols such as CAN and USB must let the data change the timing.
- **A signed-off layout.** [The layout](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) has no design-rule errors, and [static timing passes](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) at 50 MHz under my own constraints.
- **Failures kept.** [4 of the 13 board runs](../test/board/README.md) record a FAIL and stay published.

| Named protocol | Roles | Strongest evidence | Outside hardware | Timing guarantee |
|---|---|---|---|---|
| UART | Transmit, receive | Board, 1,562,500 Bd, 1 MiB sent intact | RP2040 UART | Transmit |
| SPI | Controller, device | Timed gates, simulated | None | Controller |
| I²C | Controller | Board, 100 kHz | Audio codec, RP2040 target | No |
| USB | Low-speed keyboard | Board, typed into a Mac | Mac, with host-chosen descriptors | No |
| Ethernet | 10 Mbit/s, both ways | Board, 10 of 10 pings | lwIP over two logic wires, host-built frames | No |
| JTAG | Probe | Timed gates, simulated | None | No |
| SWD | Probe | Timed gates, simulated | None | No |
| PS/2 | Host, both ways | Timed gates, simulated | None | No |
| CAN | Transmit, receive | Board capture, 1 Mbit/s | Logic analyser, no node acknowledged | No |

Try it in seconds with Python 3.12.

```
git clone https://github.com/jeddfadhley/protocol-emulator-asic && cd protocol-emulator-asic/sw
python3 -m pemu.asm --timing programs/uart_tx.pasm
```

It lists the tick of every pin write and ends with `not flagged`. For `programs/can_tx.pasm`, it names seven lines where data can move an edge.

No silicon yet. Every result comes from simulation, proofs, layout analysis or an FPGA board. [What it does not do](#what-it-does-not-do) · [Check it yourself](#check-it-yourself)

## How it works

A host loads the programs over SPI. On the board, one engine received DMX512 while a second drove WS2812 LEDs, [for 5,000 frames](bridge.md).

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

*Three engines share the pins, each with a 512-instruction memory.*

A **clock** is one 20 ns cycle of the chip clock. A **tick** is `CLKDIV + 1` clocks, and the UART below uses 5. A **pin write** is an instruction that sets a pin. An **edge** is a pin write that changes the level. Every instruction takes exactly `1 + delay` ticks, plus any ticks it spends waiting. [Tick rule](isa.md#21-ticks-and-timing)

This is the whole UART transmitter, as shipped. The host first drives the line high and sets `x` to 7. A number in brackets is a delay in extra ticks.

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

No line asks what the bit is. So the tick of every pin write is a sum, and the assembler's timing tool does the sum. The data decides only which writes become edges. After 0x55, the byte 0x0F has 6 fewer edges, and none moves.

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*Each data bit is 8 ticks, so bit 3 starts at tick 33, whatever the byte.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

The tool also names every line that decides on data. CAN and USB insert stuffing bits, and an Ethernet frame can be any length. Programs like these are flagged. [Reasons, program by program](timing-table.md) · [Every protocol and program](new-protocols.md#every-program-with-its-size)

[Each addition to PIO](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) · [Manual](isa.md#overview)

## What is claimed, and how it is checked

RTL means the chip's design in Verilog. The live tables are on the [Verification](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html) and [Results](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) pages.

| Claim | How it is checked | Result |
|---|---|---|
| Data cannot move a pin change to another clock tick | A solver compares two whole chips running one program with different data. Their branches and waits must agree | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) for runs of any length, on all 15 protocol output pins |
| The timing tool sorts programs correctly | Shipped programs ran with random data. A bounded search tried 3,738,048 program variants | All 210,980 edges fell on a tick the tool listed. The tool passed 2,384,378 variants, and data changed the timing of [none](timing-soundness.md). It left 52,992 unfinished and not passed. Tested, not proved |
| One engine follows the manual | A solver compares its RTL with a spec written from the manual | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) tick by tick, for any instruction word |
| The RTL equals the Python model | Random programs run on both | [Equal on every clock](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550), over 20 million random clocks |
| The gates and the layout equal the RTL | A solver compares the routed gates with the RTL. The layout is read back from the GDS file | [Equal](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) at 2,813 comparison points. The read-back layout [matches the gates](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299) |
| The gates work with delays | The chip tests run with cell delays at three corners, memories untimed. The list later grew by 3. One run adds wire delays and timing checks | At 50 MHz, [178 of 178](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) pass at three corners. At 60 MHz, [181 of 181 do](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48647611197). [181 of 181](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422) pass with wire delays, at 50 MHz and the typical corner. That run's [507 violations](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/gl-slow66.md#60-mhz-and-wire-delays-11-december) all fall in reset or at an input synchroniser |
| Shipped programs run on the gates | The 68 full programs run on the gates with delays. They are shipped firmware, not the decoder attempts | [Every output pin equals the model](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48646348452) on every clock |
| The tests notice bugs | A tool planted 300 bugs in the RTL, in a run declared in advance | They [caught 271 of 300](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043), and 282 after 5 tests were added. Of the 18 left, [15 change no output and 3 were test gaps](verification.md#4a-the-tool-chosen-mutants-that-survived), now closed |
| The layout meets 50 MHz | Static timing under my own constraints, over every corner | The [worst setup slack is +1.399 ns](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) |

[What each proof assumes](verification.md#2-the-timing-guarantee-step-by-step) · [What each check leaves out](verification.md#1-verification-matrix)

## What the checks caught

| Check | What it found | What changed |
|---|---|---|
| Gate-level simulation | A pin fell briefly when reset released it | [The RTL was fixed](verification.md#3-two-bugs-found-by-verification), and a proof now covers the release |
| A board run with datasheet limits | The WS2812 LED program decoded correctly, but its low times were outside the datasheet | [The firmware was retimed](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622). The run's verdict stays FAIL |
| The proofs in CI | After that retiming, the program's proof failed. Its harness described the old waveform | [The harness was updated](https://github.com/jeddfadhley/protocol-emulator-asic/commit/64a7360e), not the chip |
| A review agent | A 7-instruction program broke the headline of the time | [The claim was reworded](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/ai-usage.md#where-the-ai-was-wrong-and-what-caught-it) to the one proved above |

One FAIL has no fix. Chronium's UART receiver took 1 MiB intact, but at the fastest speed 4 stray bytes appeared between blocks. The cause is not found, so [that run stays a FAIL](../test/board/README.md).

## Can it run protocols nobody wrote for it?

Each of sigrok's 68 logic-level decoders became a target for one fresh AI agent. Each agent had the manual, example programs, the model, the judge and the decoder's source. No counted attempt saw a program for its own protocol. The counting rules were fixed before Round 3 and applied to all rounds.

| Where the transmitters ran | New 50 | Rewritten 18 | All 68 |
|---|---|---|---|
| Python model, first attempt | 42 | 18 | 60 |
| Python model, after retries | 49 | 18 | 67 |
| RTL through the SPI pins | 47 | 18 | 65 |
| FPGA board, one judge, 37 run | 9 of 26 | 10 of 11 | 19 of 37 |

The chip had no program for the new 50. The 50 are 43 protocols and 7 measurement decoders. It already ran the other 18. [Every decoder](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Round by round](verification.md#blind-tests-rounds-and-counts)

**Maple Bus**, the Dreamcast controller bus, ends each frame with the XOR of its bytes. The chip has no XOR instruction. The agent set the CRC unit's polynomial to x⁸ + 1, which computes the same value. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus)

- **Seven passes are second attempts.** Five first attempts passed but reached files shared between agents, so they do not count. A fresh agent redid those five, and two that had failed or faulted.
- **The RTL passes fewer.** [Rerun on the RTL](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059), 65 of 68 attempts decode. FlexRay and LFAST need data faster than SPI can feed it, and DCF77 misses its first minute marker. The 47 includes `ir_irmp`, which passed the model only in an uncounted follow-up. So 46 counted new decoders pass on both.
- **The board passes far fewer.** In [Round 6](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/ROUND6-BOARD-RESULTS.md), each host read took 16 ms, against 1 ms in the prediction. The captures show that cause for 6 of the 9 unexpected failures. Round 7b, the same run on a 1 ms link, is [pre-registered](https://github.com/jeddfadhley/protocol-emulator-asic/blob/round7-board/stranger/ROUND7B-BOARD.md) and has no results. Its first setup failed a link check before any attempt ran.
- **Some passes are weaker.** Two use host help, and two declare a slower chip clock.

## Measured on an FPGA board

The same RTL runs on a Basys 3 FPGA board. On 10 December I took it to a university lab. [Every result, each with its weak point](verification.md#lab-session-10-december-every-result) · [Data and logs](../test/board/2026-12-10-lab/README.md)

![Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between](figures/scope-grid.svg)

*Redrawn from one scope session. Top: a flagged tone program, whose edges follow the note. Bottom: the UART transmitter at 54 clocks per tick, whose edges sit only on its 8.64 µs bit grid.*

### A scope and real devices (10 December)

- **An audio codec answered.** It returned its chip ID over I²C and played a melody sent over I²S.
- **An I²C target held the clock too long.** The program trapped, recovered and read correctly again.
- **A network stack answered** every ping.

A second test timed a **reflex**, a program that answers an input edge. [A proof](../formal/lat_reflex.v) predicts a delay band one clock wide. [Method and raw data](board-probe.md)

![Three histograms of the reflex delay on the board, with no traffic, with the host busy talking to the chip, and with the host rewriting a program. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The reflex band is one clock (20.0 ns) wide under host traffic. During program writes, 8 of 20,000 edges came one clock later, the one case the proof allows.*

A USB host wants each answer within 6.5 bit times, so the chip must answer on its own. That evening one engine ran the keyboard program on a Mac's USB port. The Mac accepted every key report. [Records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Chronium typed these 530 characters into a Mac's text editor as a USB keyboard. [Clip of it typing](media/board/usb-keyboard-mac.mp4)*

## How I used AI

I wrote little code. Claude agents, from Anthropic, wrote the RTL, the model, the assembler, the firmware, the tests, the proofs, these documents and the site. Until 9 December I also ran OpenAI's GPT agents on separate branches. They wrote five RTL fixes, a timing restructure, one layout settings change and part of the proof work. Their work was merged only after Claude's review and a CI pass.

My part was direction. I decided what Chronium should do, what to cut, and when a result was strong enough to claim. I reviewed the work in plain language and ran the hardware.

No claim counts until a check passes, preferably one the AI did not write. People outside the project wrote sigrok's decoders, the sign-off tools and the devices on the bench. AI wrote everything around them, including the harnesses, the model, the test benches and the timing tool.

The AI was wrong often. Every row of [What the checks caught](#what-the-checks-caught) is an AI error. In another, a timed gate-level run passed while 1,551 cells carried no delays, and the delay log showed it.

The same model family wrote the chip, the new-protocol attempts and their audits. [The full account, with every mistake found](ai-usage.md)

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout, drawn from the GDS: three engines and four memories. Placed cells take 61.4% of the core.*

Chronium fills 8 × 4 tiles of a Tiny Tapeout chip. The design clock is 50 MHz, and the firmware assumes it. On the Tiny Tapeout demo board, the loader [sets that clock](tt-demoboard.md#the-clock). Input hold slack is negative, as low as -1.37 ns, because an input may change at the clock edge. Every input enters a two-flop synchroniser, so such a change can only land one clock later. Power is [about 13 mW](power.md), estimated from gate-level activity.

![A small block of standard cells with its layers pulled apart: indigo active areas at the bottom, coral polysilicon gates, white contacts, then lilac Metal1, pink Metal2, orange Metal3 and amber Metal4 on top, with white vias between the metals](media/render/exploded/chronium-layers-cells-1600.webp)

*Standard cells from the chip's real layout (GDS), layers pulled apart. Bottom to top: active areas, polysilicon, contacts, then Metal1 to Metal4 with vias. The still is a 96 × 54 µm sample, with heights and gaps exaggerated. The design draws nothing above Metal4.*

Routing sets the limit, not area. Two trials of a fourth engine did not route. [Area table and timing records](verification.md#records-behind-the-write-up) · [Sign-off details](signoff-extra.md) · [Pins](../info.yaml)

## What it does not do

- **The tool is tested, not proved.** Only `uart_tx` is proved end to end. The guarantee fixes when edges can occur, not that the timing meets a protocol.
- **The host chooses the start.** The timing ruler starts when the program takes its byte, and the host decides when that is.
- **The proof stops at the pad.** It leaves out pad delay, glitches, the SPI MISO pin and the memories.
- **The new-protocol tests are narrow.** They were transmit only, judged in simulation, and the agents could read each decoder's source.
- **The board evidence is thin in places.** No SPI device has answered. The keyboard result is two runs on one Mac. The command that drove the scope capture was not logged. The table at the top says what the host supplied.
- **Only 50 MHz passes every timing case.** At 60 MHz, one slow-corner case [misses by 0.101 ns](signoff-extra.md).

[All limits](verification.md#4-known-limits)

## Key takeaways

The checks I thought were just routine taught me the most. A board run failed a program that decoded correctly. A proof went red over a stale harness. I wrote little code, so my work was deciding what counts as evidence. A chip that tells you which programs keep their timing is only worth having if the telling is checked.

## Check it yourself

The easiest way is the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1), where everything is installed. For a local run, install these first.

- macOS: `brew install python@3.12 yosys yices2`
- Ubuntu 24.04: `sudo apt install python3-venv python3-dev iverilog make`, plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH`
- Windows: install [WSL2](https://learn.microsoft.com/windows/wsl/install) with Ubuntu 24.04 (`wsl --install -d Ubuntu-24.04`), then follow the Ubuntu steps inside it. The steps are tested on Ubuntu and macOS, not on Windows.

Once, from the repository root: `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see | Record |
|---|---|---|---|
| 1. A 6-instruction program sends text on a pin (1 s) | `(cd sw && python3 hello_uart.py)` | `Hi` | [Program](../sw/hello_uart.py) |
| 2. Data cannot add a pin-change instant in one engine (1 min) | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` | Whole chip, 47 min: [CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) |
| 3. The RTL equals the Python model on every clock (in CI; 15 min locally with `./reproduce.sh --only cosim -j4`) | open the run | lockstep, 150 random programs x 3,000 clocks per CI run | [Long run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) |
| 4. A protocol written by a fresh agent passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | [sigrok-cli replay](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |
| 5. Shipped firmware passes sigrok's decoders (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` | [sigrok-cli in CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |

All checks at once: `./reproduce.sh -j4`, 30 to 45 minutes on four cores. On macOS, run check 3 in the Codespace.
