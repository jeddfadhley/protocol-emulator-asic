<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition. It is the story, in the owner's first person:
at most 2,500 words as a reader sees them, tables included, and no sentence in the opening (everything above
"How it works") longer than 25 words (tools/selfcheck.py checks the opening and the prose count).
Rules: private/drafts/WRITING-GUIDE.md. Caveats have one home here: "What it does not do". Records, run tables and the
long limits list live in docs/verification.md.
Numbers are sitenums values; tools/selfcheck.py checks the numbers, not the wording.
The story's counts: 49 of the 50 decoders the chip had no program for (67 of 68 over the full set), 17 of the 48
programs that drive pins, one clock, 50 MHz. Other counts sit in tables.
The site (docs/site/front.py) puts the paragraphs before the first figure under the title, above the scroll moment, and
what follows the figure (what I have today, the try-it line) right below it. It links these "## " headings: Protocols,
Measured on an FPGA board, Hardware and area, What it does not do, Check it yourself, and the "### " heading A scope and
real devices (10 December). Keep those names. tools/readme_literal.py and the repro-check workflow run the "Check it
yourself" install lines, the "Once" line and the table literally.
The first figure becomes the page's opening picture. docs/figures/make_writeup_figures.py draws every wu-*.svg.
-->

# Chronium: a chip that runs protocols as programs and tells you which ones keep their timing

A hardware protocol is a timing agreement, and a fixed circuit keeps only the one it was built for. A small processor can learn a new protocol, but its firmware takes different paths for a 1 and a 0. The edges then drift with the data, and the receiver reads the wrong bit. I wanted one chip that learns a protocol as a short program and still puts every edge where the program says.

Chronium is that chip, laid out for IHP's 130 nm process. For programs whose branches and waits ignore the data, a solver proves one thing. Data cannot move a pin change to another clock tick. 17 of the 48 shipped programs that drive pins are written that way. The other 31 are flagged, because protocols such as CAN and USB must let the data change the timing. That is the design trade-off. The chip runs any program, and a tool tells you which ones carry the guarantee.

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*Top: a demonstration program, not shipped, that branches on each bit. Its edges land up to 400 ns late. Bottom: Chronium's shipped UART transmitter, where no edge moves.*

**What I have today**

- A solver [proves the timing claim](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) on the whole chip, for all 15 protocol output pins.
- sigrok is an open-source logic-analyser toolkit, and the chip had no program for 50 of its decoders. Fresh AI agents wrote a transmitter for each, and [the decoders accepted 49](https://jeddfadhley.github.io/protocol-emulator-asic/results.html). Over the full set they accepted 67 of 68.
- The [signed-off layout](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) has no design-rule errors, and [timing closes](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) at 50 MHz.
- On an FPGA board, an audio codec, an I²C target and a network stack answered. A Mac accepted the board as a USB keyboard.
- [4 of the 13 board runs](../test/board/README.md) record a FAIL, and all four stay published.

Try it in seconds, with Python 3.12 and nothing else.

```
git clone https://github.com/jeddfadhley/protocol-emulator-asic && cd protocol-emulator-asic/sw
python3 -m pemu.asm --timing programs/uart_tx.pasm
```

It lists the tick of every pin write and ends with `not flagged`. Run it on `programs/can_tx.pasm`, and it names seven lines where data can move an edge.

No silicon yet. Every result comes from simulation, proofs, layout analysis or an FPGA board. [What it does not do](#what-it-does-not-do) · [Check it yourself](#check-it-yourself)

## How it works

Three identical engines share the pins. A host loads the programs over SPI, and three protocols can run at once.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

*Three engines share the pins. Each has its own memory of 512 instructions.*

An engine counts **ticks**. One tick is `CLKDIV + 1` chip clocks. Every instruction takes exactly `1 + delay` ticks, plus any ticks it spends waiting. Changing a pin costs no time. [Tick rule](isa.md#21-ticks-and-timing)

This is the whole UART transmitter, as shipped. A number in brackets is a delay in extra ticks.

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

No line asks what the bit is. The loop counts bits in `x` and never tests one. So every edge time is a sum, and the assembler's timing tool does the sum.

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*Each data bit is 8 ticks, so bit 3 starts at tick 33, whatever the byte.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

The tool also names every line that decides on data. CAN and USB insert stuffing bits, and an Ethernet frame can be any length. Programs like these are flagged. [Reasons, program by program](timing-table.md)

The instruction set follows PIO, the RP2040's programmable I/O block, and keeps its fixed instruction timing. It adds a line decoder, a CRC unit, a packet memory, half-clock pin writes and wait timeouts. With them, USB and Ethernet fit in short programs. [Each addition](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) · [Manual](isa.md#overview)

## What is claimed, and how it is checked

AI agents wrote the code, so I count no claim until a check confirms it. RTL means the chip's design in Verilog. The live tables are on the [Verification](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html) and [Results](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) pages.

| Claim | How it is checked | Result |
|---|---|---|
| Data cannot move a pin change to another clock tick | A solver compares two copies of the whole chip running one program with different data. Their branches and waits must agree | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) for runs of any length, on all 15 protocol output pins |
| The timing tool sorts programs correctly | Shipped programs ran on the model with random data. A bounded search tried 3,738,048 program variants | All 210,980 edges fell on a tick the tool listed. Data changed the timing of [no variant it passed](timing-soundness.md). Tested, not proved |
| One engine follows the manual | A solver compares its RTL with a spec written from the manual | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) tick by tick, for any instruction word |
| The RTL equals the Python model | Random programs run on both | [Equal on every clock](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550), over 20 million random clocks |
| The gates and the layout equal the RTL | A solver compares the routed gates with the RTL, without delays. The layout is read back from the GDS file, with the SRAMs as black boxes | [Equal](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) at 2,813 comparison points. The read-back layout [matches the gates](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299) |
| The gates work with delays | The chip tests run with cell delays at 50 MHz. One run adds wire delays and setup and hold checks | [178 of 178](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) pass at three corners. [181 of 181](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422) pass with wire delays, at the typical corner |
| Shipped programs run on the gates | The 68 full programs run on the gates with delays. The 4 machine-shortened variants do not | [Every output pin equals the model](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48646348452) on every clock |
| Power-on is safe | Every flip-flop and memory word starts unknown | [No unknown value reaches a pin](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445324960) after reset, in 212 simulations |
| The tests notice bugs | A tool planted 300 bugs in the RTL, in a run declared in advance | The tests [caught 271 of 300](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043), and 282 after 5 tests were added |
| The layout meets 50 MHz | Static timing over every corner, pad delay and duty cycle | The [worst setup slack is +1.399 ns](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) |

[What each proof assumes](verification.md#2-the-timing-guarantee-step-by-step) · [What each check leaves out](verification.md#1-verification-matrix)

## What the checks caught

A check earns trust when it fails. Each of these failures changed something.

| Check | What it found | What changed |
|---|---|---|
| Gate-level simulation | A pin fell briefly when reset released it. RTL simulation cannot see this | [The RTL was fixed](verification.md#3-two-bugs-found-by-verification), and a proof now covers the release |
| A board run with datasheet limits | The WS2812 LED program decoded correctly, but its low times were outside the datasheet | [The firmware was retimed](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622). The run's verdict stays FAIL |
| The proofs in CI | After that program changed again, its proof failed. Its harness still described the old waveform | [The harness was updated](https://github.com/jeddfadhley/protocol-emulator-asic/commit/64a7360e). The chip was not at fault |
| A 60 MHz gate-level run | Every test failed at 0 ns. The test bench needs a clock period with an even number of picoseconds | [The bench was fixed](gl-slow66.md#60-mhz-and-wire-delays-11-december), not the chip. The rerun passes at three corners |
| A review agent | A 7-instruction program broke the headline of the time. Data could cancel one pin write and leave a later one | [The claim was reworded](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it) to the one proved above |
| An overnight run on the board | The USB library reset the link's latency timer to about 12 ms | [No page calls it a faster link](board-soak-2026-12-11.md). Its counts stand |

One FAIL has no fix. A microcontroller's UART sent 1 MiB into Chronium's receiver at three speeds, and every block arrived intact. At the fastest speed, 4 stray bytes appeared between blocks. The cause is not found, so [that run stays a FAIL](../test/board/README.md).

## Can it run protocols nobody wrote for it?

That is the competition's main question.

Each of sigrok's 68 logic-level decoders became a target for one fresh AI agent. Each agent had the manual, example programs, the model, the judge and the decoder's source. None saw a program for its own protocol. The counting rules were fixed before Round 3 and applied to all rounds.

| Targets | Transmitters sigrok accepted |
|---|---|
| 50 decoders the chip had no program for | 49 |
| 18 protocols the chip already ran, rewritten | 18 |
| All 68 | 67, of which 60 by the first agent and 7 by a second, fresh agent |

The 50 are 43 protocols and 7 measurement decoders. [Every decoder](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Round by round](verification.md#blind-tests-rounds-and-counts)

**Maple Bus**, the Dreamcast controller bus, shows an agent using the chip in a way nobody designed. Each frame ends with the XOR of its bytes, and the chip has no XOR instruction. The agent set the CRC unit's polynomial to x⁸ + 1, which computes the same value. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus)

The misses matter as much.

- **The RTL passes fewer.** The counts above come from the Python model. [Rerun on the RTL](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059) through the SPI pins, 65 of 68 attempts decode. FlexRay and LFAST need data faster than SPI can feed it.
- **The board passes far fewer.** Round 6 ran 37 of the attempts on the FPGA board's pins. The prediction, published first, was 31 passes. [19 decoded](../stranger/ROUND6-BOARD-RESULTS.md), because the host link was slower than predicted. The second planned judge never ran, and Round 6 adds nothing to the count.
- **Some passes are weaker.** Two use host help, and two declare a slower chip clock.

## Protocols

The competition names nine protocols. Each has at least one direction as a short program, and two carry the timing guarantee. [What checks each one](verification.md#1-verification-matrix) · [Catalogue of 27 protocols](new-protocols.md#every-program-with-its-size)

| Protocol | Program (instructions) | Guarantee |
|---|---|---|
| UART | `uart_tx` 6, `uart_rx` 11 | `uart_tx` |
| SPI controller and device | `spi_master` 4, `spi_device` 19 | `spi_master` |
| I²C controller | `i2c_master` 27 | flagged |
| USB low speed | `usb_ls_tx` 8, `usb_ls_rx` 10; device 346; keyboard 363 | flagged |
| USB full speed, receive | `usb_fs_rx` 36 | drives no pin |
| 10BASE-T Ethernet | `eth_tx_fcs` 31, `eth_rx_line` 31 | flagged |
| JTAG, SWD, PS/2 | 7, 13, 29 | flagged |
| CAN | `can_tx` 21, `can_rx_line` 42 | flagged |

## Measured on an FPGA board

The same RTL runs on a Basys 3 FPGA board. On 10 December I took the board to a university lab, with an oscilloscope and real devices. [Every result, each with its weak point](verification.md#lab-session-10-december-every-result) · [Data and logs](../test/board/2026-12-10-lab/README.md)

![Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between](figures/scope-grid.svg)

*Redrawn from one scope session. Top: a flagged tone program, whose edges follow the note. Bottom: the UART transmitter, whose edges sit only on its 8.64 µs bit grid.*

### A scope and real devices (10 December)

- **An audio codec answered.** Chronium configured an SGTL5000 codec over I²C and sent it audio over I²S. The codec returned its chip ID, and a melody played through its headphone output.
- **An I²C target answered while holding the clock.** A XIAO RP2040 microcontroller was the target. When it held the clock too long, the program trapped, recovered and read correctly again.
- **A network stack answered.** Chronium sent pings as 10 Mbit/s Ethernet frames to the lwIP stack on the XIAO. The stack answered all of them.

A second test timed a **reflex**, a program that answers an input edge. It measures delay, not data independence. [A proof](../formal/lat_reflex.v) predicts a delay band one clock wide, with one exception. [Method and raw data](board-probe.md)

![Three histograms of the reflex delay on the board, with no traffic, with the host busy talking to the chip, and with the host rewriting a program. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The measured reflex band is one clock (20.0 ns) wide, and host traffic did not move it. During program writes, 8 of 20,000 edges came one clock later, as the proof allows.*

A USB host wants each answer within 6.5 bit times, so the chip must answer on its own. That evening I wired the board to a Mac's USB port, and one engine ran the shipped keyboard program. The Mac recognised a low-speed USB keyboard and accepted every key report. [Records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Chronium typed these 530 characters into a Mac's text editor as a USB keyboard. [Clip of it typing](media/board/usb-keyboard-mac.mp4)*

## How I used AI

AI agents wrote nearly all of it. Claude wrote nearly all the RTL, the model, the assembler, the firmware, the tests, the proofs and these documents. OpenAI's GPT wrote five RTL fixes, a timing restructure, one layout settings change and part of the proof work.

I wrote no code. I decided what Chronium should do, what it guarantees, what to cut, and when a result was strong enough to claim. I also ran the hardware, from the FPGA board to the scope in the lab.

One rule makes that trustworthy. No claim counts until a check passes, preferably one the AI did not write. Three checks are independent of the AI: sigrok's decoders, the sign-off tools and the board.

The rest are not independent. AI wrote the model, the test benches, the proof harness and the timing tool. The same model family wrote the chip, the new-protocol attempts and the audits of those attempts. [The full account, with every AI mistake found](ai-usage.md)

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout, drawn from the GDS: three engines and four memories. Placed cells take 61.4% of the core.*

Chronium fills 8 × 4 tiles of a Tiny Tapeout chip. The guaranteed clock is 50 MHz, and the firmware assumes it. The layout has no DRC, LVS or antenna errors. Power is [about 13 mW](power.md), estimated from gate-level activity.

![A small block of standard cells with its layers pulled apart: indigo active areas at the bottom, coral polysilicon gates, white contacts, then lilac Metal1, pink Metal2, orange Metal3 and amber Metal4 on top, with white vias between the metals](media/render/exploded/chronium-layers-cells-1600.webp)

*Standard cells from the chip's real layout (GDS), layers pulled apart. Bottom to top: active areas, polysilicon, contacts, then Metal1 to Metal4 with vias. The still is a 96 × 54 µm sample, with heights and gaps exaggerated. The design draws nothing above Metal4.*

The cells fit, and the wires did not. Routing sets the limit, not area, and two trials of a fourth engine did not route. [Area table and timing records](verification.md#records-behind-the-write-up) · [Sign-off details](signoff-extra.md) · [Pins](../info.yaml)

## What it does not do

The smaller limits are in [All limits](verification.md#4-known-limits).

- **The tool is tested, not proved.** The timing tool decides which programs qualify, and only `uart_tx` is proved end to end. The guarantee fixes when edges can occur. It does not show that the timing meets a protocol.
- **The host starts the clock.** Edge times count from the moment the program takes its data, and the host decides that moment.
- **The proof stops at the pad.** It leaves out pad delay, glitches, the SPI MISO pin and the memories.
- **The new-protocol tests are narrow.** They were transmit only, judged in simulation, and the agents could read each decoder's source.
- **The board evidence is thin in places.** No SPI device has answered. The network stack answered over two logic wires, with frames the host built. The keyboard result is two runs on one Mac, with descriptors and key codes chosen by Python. The command that drove the scope capture was not logged.
- **50 MHz is the only guaranteed clock.** At 60 MHz, one slow-corner case [misses by 0.101 ns](signoff-extra.md).

## What I took away

The checks I expected least from taught me the most. A board run failed a program that decoded correctly. A proof went red over a stale harness. I wrote no code, so my work was deciding what counts as evidence. A chip that tells you which programs keep their timing is only worth having if the telling is checked.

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
| 4. A protocol written by a fresh agent passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | [sigrok-cli replay](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |
| 5. Shipped firmware passes sigrok's decoders (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` | [sigrok-cli in CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |

All checks at once: `./reproduce.sh -j4`, which takes 30 to 45 minutes on four cores. Check 3 needs Icarus Verilog 12, so on macOS run it in the Codespace.

## Links

- **The project.** [Site](https://jeddfadhley.github.io/protocol-emulator-asic/) · [Results](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Verification](verification.md) · [Repository](https://github.com/jeddfadhley/protocol-emulator-asic)
- **The records.** [Board runs](../test/board/README.md) · [New-protocol rules](../stranger/README.md#the-rules) · [AI usage](ai-usage.md)
- **What it is built on.** [RP2040 datasheet, chapter 3](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) · [sigrok](https://sigrok.org) · [The competition](https://blog.janestreet.com/protocol-emulator-asic-competition/)
