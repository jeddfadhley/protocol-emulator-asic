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
there first. The introduction and problem statement were edited for the site.
The site (docs/site/front.py) puts the paragraphs before the first figure under the title, above the scroll moment, and
what follows the figure (what I have today, the try-it line) right below it. It links these "## " headings:
Measured on an FPGA board, Hardware and area, What it does not do, Check it yourself, and the "### " heading A scope and
real devices (10 December). Keep those names. tools/readme_literal.py and the repro-check workflow run the "Check it
yourself" install lines, the "Once" line and the table literally.
The page is web only: no PDF is built or linked (owner, 11 Dec).
The first figure becomes the page's opening picture. docs/figures/make_writeup_figures.py draws every wu-*.svg.
-->

# Chronium: a verified protocol emulator that keeps time

Chronium is one chip that speaks many hardware protocols, each as a short program. The design runs on an FPGA. All nine protocols in the competition brief run in simulation. Fresh AI agents wrote transmitters for 50 sigrok decoders with no existing Chronium program. The agents could read each decoder’s source and run the judge, and [49 worked](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) after retries on the Python model.

A sigrok decoder reads a waveform and recovers a message or measurement. This test covers transmitting only, judged by software rather than a real device.

A protocol is a timing agreement. A fixed circuit keeps only the protocol it was built for. Firmware can change protocol, but if it takes longer to send a 1 than a 0, the receiver can read the wrong bit. I wanted to change protocols by loading a program and still know when each pin could change.

[PIO](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf), the RP2040's programmable I/O block, already gives every instruction a fixed time, and Chronium follows it. Chronium adds a tool that names each line where data can move an edge. It adds a proof that data moves no edge when branches and waits ignore it. A CRC unit, line decoder and packet memory keep the USB and Ethernet programs short.

An edge is a change of a pin's level, and a tick is the chip's unit of time. Below, a late edge is the fault. An absent edge is only different data.

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*A constructed contrast. Top: branching firmware written for this figure, not shipped. Bottom: Chronium's shipped UART transmitter.*

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*The shipped transmitter on its ruler. A tick is 5 chip clocks here. Each data bit is 8 ticks, so bit 3 starts at tick 33, whatever the byte.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

**What I have today**

- **Many protocols.** On the Verilog design, 46 of the 49 decode again. Across the full model test the decoders accepted 67 of 68.
- **Fewer on a board.** Round 6 ran 37 of those transmitters from the full set on an FPGA board, against a published prediction of 31 passes. There 19 decoded, 14 failed and 4 hit faults in the test rig. One of two planned judges ran. [The cause](#can-it-run-protocols-nobody-wrote-for-it)
- **Timing you can check.** When branches and waits ignore data, a solver [proves](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) that data cannot move a pin change to another clock tick. 17 of the 48 shipped programs that drive pins qualify. The other 31 are flagged.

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

Real device means data exchanged with a real part. Waveform on the board means FPGA output decoded with no peer.

Try it with Python 3.12.

```
git clone https://github.com/jeddfadhley/protocol-emulator-asic && cd protocol-emulator-asic/sw
python3 -m pemu.asm --timing programs/uart_tx.pasm
```

It lists the tick of every pin write and ends with `not flagged`.

No silicon yet. [What it does not do](#what-it-does-not-do) · [Check it yourself](#check-it-yourself)

## How it works

A host loads the programs over SPI.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

*Three engines share the pins, each with a 512-instruction memory.*

A **clock** is one 20 ns cycle of the chip clock. A **tick** is `CLKDIV + 1` clocks. A **pin write** is an instruction that sets a pin. An **edge** is a pin write that changes the level. Every instruction takes exactly `1 + delay` ticks, plus any ticks it spends waiting. [Tick rule](isa.md#21-ticks-and-timing)

This is the whole shipped UART transmitter. The host first drives the line high and sets `x` to 7. A number in brackets is a delay in extra ticks.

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

No line asks what the bit is. So the tick of every pin write is a sum, and the assembler's timing tool does the sum. After 0x55, the byte 0x0F has 6 fewer edges, and none moves.

CAN and USB insert stuffing bits, and an Ethernet frame can be any length. The tool flags programs like these and names the lines.

![Flow diagram: a program goes into the timing tool in the assembler. Not flagged, 17 of 48: no branch or wait reads data, so data cannot move an edge. Flagged, 31 of 48: the tool names each line where data can move an edge](figures/wu-timing-flow.svg)

*Every program gets one of two answers.*

[Reasons](timing-table.md) · [Every program](new-protocols.md#every-program-with-its-size)

[Each addition to PIO](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) · [Manual](isa.md#overview)

## What is claimed, and how it is checked

RTL means the chip's design in Verilog.

| Claim | How it is checked, and the result |
|---|---|
| Data cannot move a pin change to another clock tick | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) for runs of any length, on all 15 protocol output pins. A solver compares two whole chips with different data. Their host accesses, branches and waits must agree. On the routed netlist with wire delays, data [moved no edge](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/gl-claim.md) |
| The timing tool sorts programs correctly | Tested, not proved. All 210,980 edges of shipped programs fell on a tick the tool listed. A bounded search tried 3,738,048 program variants. The tool passed 2,384,378 variants, and data changed the timing of [none](timing-soundness.md). It left 52,992 unfinished and not passed. The rest were flagged or write no pins |
| One engine's instructions follow the manual | [Proved](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) tick by tick, for any instruction word. Host accesses, tick scheduling and the shared core are outside the proof |
| The RTL core equals the Python model | [Equal on every clock](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) of 20 million random clocks. The bench bypasses SPI, and both were written from one spec |
| The gates and the layout equal the RTL | [Equal](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) at 2,813 comparison points. The GDS layout [matches the gates](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299) |
| The gates work with delays | Chip tests with cell delays, memories untimed, long bit-error tests excluded. At 50 MHz, [178 of 178](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) pass at three corners. At 60 MHz, [181 of 181 do](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48647611197). [181 of 181](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422) pass with wire delays at 50 MHz, typical corner. Its [507 violations](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/gl-slow66.md#60-mhz-and-wire-delays-11-december) all fall in reset or on synchronisers |
| Shipped firmware runs on the gates | The 68 full programs ran with cell delays at 50 MHz, typical corner. [Every compared output pin equals the model](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48646348452) on every clock. MISO and the 4 shortened variants are left out |
| The tests notice bugs | A tool planted 300 bugs in a run declared in advance. The tests [caught 271 of 300](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043), and 282 after 5 tests were added. Of the 18 left, [15 change no output and 3 were test gaps](verification.md#4a-the-tool-chosen-mutants-that-survived), now closed |
| The layout meets 50 MHz setup | Under my own constraints, the [worst setup slack is +1.399 ns](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) over every corner |

[What each proof assumes](verification.md#2-the-timing-guarantee-step-by-step) · [What each check leaves out](verification.md#1-verification-matrix) · [Results](https://jeddfadhley.github.io/protocol-emulator-asic/results.html)

## What the checks caught

- **Gate-level simulation** saw a pin fall when reset released it. [The RTL was fixed](verification.md#3-two-bugs-found-by-verification).
- **A board run** failed the WS2812 program on datasheet limits, though it decoded. [The firmware was retimed](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622), and the verdict stays FAIL.
- **A proof** of that program then failed over a stale harness. [The harness was updated](https://github.com/jeddfadhley/protocol-emulator-asic/commit/64a7360e), not the chip.
- **One FAIL has no fix.** At the fastest speed, Chronium's UART receiver saw 4 stray bytes and 1 overflow. The cause remains unknown. On 9–10 December, [4 of the 13 published board records](../test/board/README.md) were FAILs, one deliberate. A later [paced receive test](../test/board/2026-12-11-uart-debugprobe-paced-57870/README.md) passed at 57,870 Bd.

## Can it run protocols nobody wrote for it?

Each of sigrok's 68 logic-level decoders became a target for one fresh AI agent. Each agent had the manual, example programs, the model, the judge and the decoder's source. No counted attempt saw a program for its own protocol. The counting rules were fixed before Round 3.

![Flow diagram: a fresh AI agent with the manual, example programs and the decoder's source writes a transmitter program. It runs on the model, where 67 of 68 decode, on the RTL, 65 of 68, and on a board, 19 of 37. sigrok's own decoder reads the waveform and gives PASS or FAIL](figures/wu-blind-flow.svg)

*One test, agent to verdict.*

| Where the transmitters ran | New 50 | Rewritten 18 | All 68 |
|---|---|---|---|
| Python model, first attempt | 42 | 18 | 60 |
| Python model, after retries | 49 | 18 | 67 |
| RTL through the SPI pins | 47 | 18 | 65 |
| FPGA board, one judge, 37 run | 9 of 26 | 10 of 11 | 19 of 37 |

The 50 are 43 protocols and 7 measurement decoders. [Every decoder](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Round by round](verification.md#blind-tests-rounds-and-counts)

**Maple Bus**, the Dreamcast controller bus, ends each frame with the XOR of its bytes, and the chip has no XOR instruction. The agent set the CRC unit's polynomial to x⁸ + 1, which computes the same value. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus)

- **Seven passes are second attempts.** Five first attempts passed but reached files shared between agents, so they do not count. Fresh agents redid those five and two that had failed or faulted.
- **The RTL passes fewer.** [Rerun on the RTL](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059), 65 of 68 attempts decode. FlexRay and LFAST need data faster than SPI can feed it, and DCF77 misses its first minute marker at its declared 10 kHz clock. The 47 includes `ir_irmp`, an uncounted follow-up on the model, so 46 counted ones pass on both.
- **The board passes far fewer.** In [Round 6](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/ROUND6-BOARD-RESULTS.md), each host read took 16 ms, against 1 ms in the prediction. The captures show that cause for 6 of the 9 unexpected failures. Round 7b, the same run on a 1 ms link, is [pre-registered](https://github.com/jeddfadhley/protocol-emulator-asic/blob/round7-board/stranger/ROUND7B-BOARD.md) and has no results.
- **Some passes are weaker.** Two use host help, and two declare a slower chip clock.

## Two protocols at once

One engine receives DMX512 while a second drives a WS2812 LED strip. The host is idle after setup. The programs fix the delay from input to output at 1,982 to 1,988 clocks. Across 5,000 FPGA frames, the probe recorded 39.655 to 39.775 µs. The first prediction was one clock late. The probe checked timing only. [Measurements](board-probe.md) · [The translator](bridge.md)

## Measured on an FPGA board

The same RTL runs on a Basys 3 FPGA board. On 10 December I took it to a university lab. [Every result](verification.md#lab-session-10-december-every-result) · [Logs](../test/board/2026-12-10-lab/README.md)

![Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between](figures/scope-grid.svg)

*Redrawn from one session. Top: a flagged tone program. Bottom: the UART transmitter at 54 clocks per tick, with edges only on its 8.64 µs bit grid.*

### A scope and real devices (10 December)

A second test timed a **reflex**, a program that answers an input edge. [Method and data](board-probe.md)

![Three histograms of the reflex delay on the board, with no traffic, with the host busy talking to the chip, and with the host rewriting a program. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The band is one clock (20.0 ns) wide under host traffic, plus one 5 ns sample as drawn, as [a proof](../formal/lat_reflex.v) predicts. During program writes, 8 of 20,000 edges came one clock later, as allowed.*

One engine then ran the keyboard program on a Mac's USB port, and the Mac accepted every key report. [Records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Typed by Chronium. [Clip](media/board/usb-keyboard-mac.mp4)*

## How I used AI

I wrote none of the code. Claude agents, from Anthropic, wrote the RTL, the model, the assembler, the firmware, the tests, the proofs, these documents and the site. Until 9 December OpenAI's GPT agents worked on separate branches. They wrote five RTL fixes, a timing restructure, one layout settings change and part of the proof work, merged only after Claude's review and a CI pass. OpenAI models reviewed this write-up. Codex also edited the site and write-up.

I decided what Chronium should do, what to cut, and when a result was strong enough to claim. I reviewed the work in plain language and ran the hardware.

No claim counts until a check passes, preferably one the AI did not write. People outside the project wrote sigrok's decoders, the sign-off tools and the devices on the bench. AI wrote everything around them, harnesses included.

The AI was wrong often. The first three items of [What the checks caught](#what-the-checks-caught) are AI errors.

The same model family wrote the chip, the new-protocol attempts and their audits. [The full account](ai-usage.md)

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout, drawn from the GDS: three engines and four memories. Placed cells take 61.4% of the core.*

Chronium fills 8 × 4 tiles of a Tiny Tapeout chip, and [the layout](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) has no design-rule errors. The design clock is 50 MHz. The TT demo board [can supply 50 MHz](tt-demoboard.md#the-clock) (confirmed by the Tiny Tapeout team, Dec 2026). Input hold slack is negative, as low as -1.37 ns, so an input can be captured one clock early. Each data input feeds only a two-flop synchroniser, and reset is [not synchronised](signoff-extra.md).

![A small block of standard cells with its layers pulled apart: indigo active areas at the bottom, coral polysilicon gates, white contacts, then lilac Metal1, pink Metal2, orange Metal3 and amber Metal4 on top, with white vias between the metals](media/render/exploded/chronium-layers-cells-1600.webp)

*Standard cells from the chip's real layout (GDS), layers pulled apart. Bottom to top: active areas, polysilicon, contacts, then Metal1 to Metal4 with vias. The still is a 96 × 54 µm sample, with heights and gaps exaggerated. The design draws nothing above Metal4.*

Routing sets the limit, not area. Two trials of a fourth engine did not route. [Area table and timing records](verification.md#records-behind-the-write-up) · [Pins](../info.yaml)

## What it does not do

- **The tool is tested, not proved.** [9 of the 17](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079) unflagged programs are proved end to end. The other 8 ran out of time, so they are not proved. The guarantee fixes when edges can occur, not that the timing meets a protocol.
- **The proof stops at the pad.** It leaves out pad delay, glitches, the SPI MISO pin and the memories. Its ruler starts when the program takes its byte, and the host decides when.
- **The new-protocol tests are narrow.** They were transmit only, and the agents could read each decoder's source. All 68 were judged in simulation, and 37 on the board by one judge.
- **The board evidence is thin.** The keyboard result is two runs on one Mac. The command that drove the scope capture was not logged.
- **Of the clocks tested, only 50 MHz passes every setup case.** At 60 MHz, one slow-corner case [misses by 0.101 ns](signoff-extra.md).

[All limits](verification.md#4-known-limits)

## Key takeaways

The checks I thought were just routine taught me the most. A board run failed a program that decoded correctly. A proof went red over a stale harness. I wrote none of the code, so my work was deciding what counts as evidence. A chip that tells you which programs keep their timing is only worth having if the telling is checked.

## Check it yourself

The [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1) has everything installed. For a local run, install these.

- macOS: `brew install python@3.12 yosys yices2`
- Ubuntu 24.04: `sudo apt install python3-venv python3-dev iverilog make`, plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH`
- Windows: [WSL2](https://learn.microsoft.com/windows/wsl/install) with Ubuntu 24.04, then the Ubuntu steps. Not tested on Windows.

Once, from the repository root: `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see |
| --- | --- | --- |
| 1. A 6-instruction program sends text on a pin (1 s) | `(cd sw && python3 hello_uart.py)` | `Hi` |
| 2. Data cannot add a pin-change instant in one engine (1 min) | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` |
| 3. The RTL equals the Python model on every clock (in CI; 15 min locally with `./reproduce.sh --only cosim -j4`) | open [the run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) | lockstep, 150 random programs x 3,000 clocks per CI run |
| 4. A protocol written by a fresh agent passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` |
| 5. Shipped firmware passes sigrok's decoders (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` |

All checks: `./reproduce.sh -j4`, 30 to 45 minutes. On macOS, run check 3 in the Codespace.
