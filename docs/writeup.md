<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a programmable protocol chip that keeps time

Chronium is a programmable protocol chip designed for fabrication on Tiny Tapeout. It learns a new protocol when you load a program into one of its three small processors.

How far does that stretch? Maple Bus links a Sega Dreamcast to its controllers, and each message ends with a checksum made by an operation called XOR. Chronium has no XOR instruction, so how would you compute that checksum with just the manual?

An AI agent new to Chronium [used the chip’s CRC checksum unit](../stranger/maple_bus-r5/handin.py). <!-- src: stranger/maple_bus-r5/handin.py, stranger/maple_bus-r5/NOTES.md -->
With the polynomial x⁸ + 1, that unit computes a running XOR. A decoder from sigrok, a toolkit for reading recorded signals, [read back the message with the correct checksum](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt).

The [Maple Bus preset](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple) runs an earlier agent’s transmitter, not the newcomer’s, built on the same trick. <!-- src: docs/playground/presets.js, stranger/maple_bus/maple_tx.pasm -->
Change the last byte from `05` to `04`. What happens to the checksum `EF`? Press Run to see `EE`.

The newcomer was one of 68 agents in a blind test, each writing a transmitter for a different sigrok decoder. In simulation, **[65 of 68 first submissions passed](../stranger/ROUND5-RESULTS.md)** without help from the host computer. <!-- src: stranger/ROUND5-RESULTS.md, docs/judges.md -->
On protocols invented after the design was locked, [Claude agents passed 27 of 30 and GPT agents 23 of 30](../stranger/INVENTED-RESULTS.md). The other ten submissions passed with host help. <!-- src: stranger/INVENTED-RESULTS.md -->
After that lock, [five more programs](new-protocols.md#spi-modes-1-to-3-and-an-i2c-target) added the other three SPI modes and an I²C target. <!-- src: docs/new-protocols.md, test/gl-added/RESULTS.md -->

Will the bits arrive on time? If a sender on a UART serial link branches on each bit, the longer path can deliver the right bit late.

**A solver proved that changing the data cannot move a pin write to another clock tick.** This holds with the same host commands and outside signals when the program’s branches and waits ignore the data.

[One proof](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) covers all such programs, and the assembler’s timing tool checks yours. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md, docs/timing-soundness.md -->
In the shipped set, [17 of the 48 programs that drive pins](ni-all2-results.md) qualify. <!-- src: docs/timing-table.md, docs/ni-all2-results.md, docs/site/sitenums.py -->
The tool [flags the rest](timing-table.md) because data or the bus can shift their timing. A flagged program can still work. <!-- src: docs/timing-table.md -->

No chip has been made, so device tests used an FPGA, a reprogrammable chip. [Submission summary](judges.md) · [Limits](#limits) · [Check it yourself](#check-it-yourself)

![UART signals from the Python model. Above, branching on each bit shifts edges away from the dashed lines. Below, the shipped program keeps every edge on a line.](figures/wu-claim.svg)

*An edge is a rise or fall on the wire. In the upper program, written for this comparison, branching can delay an edge. Below, equal neighbouring bits remove an edge. The UART program sets the possible edge times. The data chooses which edges appear.*

## At a glance

<ul class="rounds nine" role="table" aria-label="Chronium at a glance">
<li role="row"><span class="lab" role="rowheader">Engines</span> <b class="big" role="cell">Three</b><!-- src: docs/isa.md, docs/site/sitenums.py --> <p role="cell">Each small processor <a href="isa.md#overview">runs its own program</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Protocol pins</span> <b class="big" role="cell">20 pins</b><!-- src: docs/fpga.md, info.yaml --> <p role="cell"><a href="info.md#pins">Eight bidirectional · seven outputs · five inputs</a></p><!-- src: docs/fpga.md, info.yaml --></li>
<li role="row"><span class="lab" role="rowheader">Program memory per engine</span> <b class="big" role="cell">512 instructions</b><!-- src: docs/isa.md, docs/new-protocols.md --> <p role="cell">Each engine <a href="isa.md#overview">fetches its own instructions</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Chip clock</span> <b class="big" role="cell">50 MHz</b><!-- src: info.yaml, docs/signoff-extra.md --> <p role="cell">Every <a href="signoff-extra.md">setup check passes</a> at this speed.</p></li>
<li role="row"><span class="lab" role="rowheader">SPI write · simulation</span> <b class="big" role="cell">25 MHz</b><!-- src: docs/new-protocols.md, sw/programs/spi_fast.pasm --> <p role="cell">The <a href="../sw/programs/spi_fast.pasm">fast transmitter</a> reads from packet memory. On the FPGA, the controller <a href="lab-2026-12-14.md#spi">passed at a 3.125 MHz setting</a>.</p><!-- src: docs/lab-2026-12-14.md --></li>
<li role="row"><span class="lab" role="rowheader">Ethernet · FPGA</span> <b class="big" role="cell">10 Mbit/s</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">A network stack <a href="../test/board/2026-12-10-lab/README.md">answered pings</a> from the board.</p></li>
<li role="row"><span class="lab" role="rowheader">UART transmit · FPGA</span> <b class="big" role="cell">1,562,500 Bd</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">An external receiver <a href="../test/board/2026-12-09-xiao-uart-hw-forward/README.md">got every byte intact</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Wait timeouts</b> <p role="cell">An engine can <a href="isa.md#22-wait-timeouts-trap">handle a missing reply</a> itself. PIO is the RP2040 microcontroller’s programmable I/O.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">CRC + decoder</b> <p role="cell">Each engine has a <a href="isa.md#23-crc-unit">CRC checksum unit</a> and a <a href="isa.md#26-receive-line-decoding">line decoder</a> to recover bits.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Half-clock edges</b><!-- src: docs/programming.md --> <p role="cell">A program can <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">change a pin on the falling clock edge</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Packet RAM + DMA</b> <p role="cell">Direct memory access <a href="isa.md#3a-packet-ram-and-dma">moves messages</a> between shared memory and the engines.</p></li>
<li role="row"><span class="lab" role="rowheader">Tiny Tapeout</span> <b class="big" role="cell">8 × 4 tiles</b><!-- src: info.yaml, docs/site/sitenums.py --> <p role="cell">Logic and memory <a href="v5-layout-notes.md#lock-layout-sign-off">occupy 61.4% of the core</a>.</p><!-- src: docs/v5-layout-notes.md --></li>
</ul>

<a id="can-it-run-protocols-nobody-wrote-for-it"></a>

## Can it learn a new protocol?

### What the agents could see

To avoid favouring easy protocols, I used every raw signal decoder in sigrok. For the blind test in Round 5, each agent [got an assignment](../stranger/ROUND5-PREREG.md#procedure), the manual and programming tools. None saw project history, example programs or decoder source code. Agents could test on the Python model, but only first submissions counted. <!-- src: stranger/ROUND5-PREREG.md, stranger/ROUND5-EFFORT.md -->

After everyone submitted, a public draw [set the test messages](../stranger/ROUND5-PREREG.md#seed). To pass, transmitters had to meet timing limits and send a message sigrok could read. They also had to run unchanged on the Verilog hardware design, or RTL. Two failed there, and a third leaned on the host. <!-- src: stranger/ROUND5-RESULTS.md -->

<a id="not-only-protocols"></a>

Across the project, programs for 64 real-world protocols [passed the RTL tests](protocol-coverage.md#rules), counting each protocol once. [Later tests](verification.md#later-rounds) included receivers. <!-- src: docs/protocol-coverage.md -->

### Protocols nobody had published

Could the agents have remembered protocols they’d read about? Once the design was locked, Claude sessions that never saw Chronium [invented new ones](../stranger/INVENTED-PREREG.md), and a public draw picked 30. <!-- src: stranger/INVENTED-PREREG.md, stranger/INVENTED-RESULTS.md -->
A Claude agent and a GPT agent each programmed every protocol from the manual. When a submission needed host help, the host built a lookup table. <!-- src: stranger/INVENTED-RESULTS.md -->

### Protocols written after the hardware froze

What could we add in firmware alone? I froze an early hardware design and the project’s agents [wrote five protocols](new-protocols.md#five-protocols-after-the-first-freeze), from 1-Wire to a CAN transmitter. We built the test devices too, so this was not a blind test. Four fitted, but [a full CAN receiver needed arithmetic](new-protocols.md#what-we-learned-protocol-by-protocol) the engines lacked. That gap and three others [led to hardware changes](new-protocols.md#history), so the shipped chip receives CAN. <!-- src: docs/new-protocols.md -->

After the final RTL lock, five programs added the other three SPI controller modes, an SPI device for any mode and an I²C target. All five [matched the model clock for clock](../test/gl-added/RESULTS.md) in gate simulation of the final layout. The timing tool flags two because they follow an outside clock. <!-- src: docs/new-protocols.md, test/gl-added/RESULTS.md -->

## How it works

The host loads programs over a serial link called SPI, then starts the engines. Each engine uses [instructions borrowed from PIO](isa.md#overview) to read a pin, send a bit or jump.

Why keep the host off the chip? An on-chip CPU would delay pin writes while handling interrupts or waiting for a shared bus.

![The host loads each engine’s program over SPI. Each engine has a checksum unit and a line decoder. All share the pins, packet memory and a multiply unit.](figures/v5-block-diagram.svg)

*With DMA, an engine can send an entire message without waiting for the host between bytes.*

<a id="two-protocols-at-once"></a>

### Three protocols at once
<!-- src: docs/judges.md, test/board/2026-12-14-lab/swap3/README.md -->

On the FPGA, DMA kept UART and SPI running from packet memory. Meanwhile, I [reloaded the third engine 20 times](../test/board/2026-12-14-lab/swap3/README.md), alternating between I²C and the WS2812 LED protocol. <!-- src: test/board/2026-12-14-lab/swap3/README.md, docs/judges.md -->
A separate board timed every UART byte and SPI clock period. Every interval [stayed within 10 ns of its mean](../test/board/2026-12-14-lab/swap3/verdict.json), the checker’s resolution. <!-- src: test/board/2026-12-14-lab/swap3/verdict.json, docs/judges.md -->

### Counting out a byte

Here’s the [UART transmitter](../sw/programs/uart_tx.pasm) behind the lower trace. The wire starts high and the host sets counter `X` to seven. <!-- src: sw/programs/uart_tx.pasm -->
Each engine tick spans a whole number of chip clocks. Count one tick per instruction, then add the delay in square brackets and any wait. <!-- src: docs/isa.md -->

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
<!-- src: sw/programs/uart_tx.pasm, docs/programming.md -->

How long is the start bit? `set` pulls the wire low and takes one tick plus seven of delay, making eight. <!-- src: docs/programming.md -->
In the loop, `out` takes one tick per bit. The jump takes seven including its delay, so each data bit lasts eight ticks too. <!-- src: docs/programming.md -->
Since the jump tests only the counter, every byte follows the same path.

The stop bit includes the counter reset and next `pull`. If the next byte is late, `pull` waits with the wire high. Which edges disappear when you change the byte in the [UART playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html)?

### Debugging a program

The [X-ray explorer](https://jeddfadhley.github.io/protocol-emulator-asic/xray-explorer/index.html) shows when the UART receiver samples each bit and which glitches make it misread a byte. <!-- src: docs/xray-explorer/index.html -->

With [four instructions](../sw/programs/edge_stamp.pasm), a spare engine becomes a logic analyser. It records the tick of each edge [for PulseView](verification-details.md#opening-a-run-in-pulseview-swpemuexport_pulseviewpy), sigrok’s viewer. <!-- src: sw/programs/edge_stamp.pasm, docs/verification-details.md -->

## Does it keep time?

Give two copies of Chronium the same program but different messages. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
With the same host commands and outside signals, can the messages change *when* either copy writes a pin?

<ul class="rounds" role="table" aria-label="Timing questions: PIO-style timing compared with Chronium">
<li role="row"><span class="lab" role="rowheader">What can a tool check?</span> <b class="big" role="cell">Pin write times</b> <p role="cell">With PIO, <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">add up delays</a> along one path. Chronium’s assembler <a href="timing-table.md">lists each write tick</a> and flags what could shift it.</p></li>
<li role="row"><span class="lab" role="rowheader">What is proved on the RTL?</span> <b class="big" role="cell">Same write ticks</b> <p role="cell">Counting cycles assumes the hardware follows the schedule. For a qualifying program, a solver <a href="ni-all2-results.md">proves the pin schedule holds</a> for any data and any run length.</p></li>
<li role="row"><span class="lab" role="rowheader">What holds for all programs?</span> <b class="big" role="cell">One proof</b> <p role="cell">Each PIO path needs its own count. <a href="../formal/oblivious-chip-loop/RESULTS-2026-12-18.md">One proof</a> covers every Chronium program whose branches and waits ignore the data.</p></li>
</ul>

At each clock the solver gives both copies the same instruction. It can choose any instruction that rule allows, so the proof covers programs nobody’s written yet.

The solver proves that both copies can write the same pins on each half clock, even when the engines compete for packet memory. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
The data only decides whether a pin actually changes.

A [separate test compares the toolchain’s instruction-by-instruction check with the whole-chip proof’s rule](../formal/rule-binding/RESULTS-2026-12-18.md). **For all 65,536 instruction words, its verdict matches the proved rule.** <!-- src: formal/rule-binding/RESULTS-2026-12-18.md -->
The counted run caught **55 of 55 controls**, each a deliberate fault. <!-- src: formal/rule-binding/RESULTS-2026-12-18.md -->

The [whole-chip proof covers](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) the line decoders and the pad loop where Chronium reads back its outputs.
Its counted run caught **53 of 53 controls**. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

The solver also [proved the timing result separately](ni-all2-results.md) for each qualifying shipped program, including [UART transmit](ni-all-results.md) and the SPI controller.

<a id="named-protocols"></a>
<a id="the-nine-protocols-in-the-brief"></a>
<a id="a-scope-and-real-devices-10-december"></a>

## Measured on an FPGA board

Over I²C, an audio chip [returned its ID](../test/board/2026-12-10-lab/README.md). <!-- src: docs/judges.md -->
A Mac recognised Chronium as a USB keyboard and accepted what it typed.

![A Mac text editor displays a chip drawn in text and a greeting typed by Chronium.](media/board/usb-keyboard-mac-textedit.png)

*Chronium [typed the drawing into a Mac](media/board/usb-keyboard-mac.mp4). The engine handled the timing of each USB reply.*

Real devices exchanged data with Chronium over all nine competition protocols. <!-- src: docs/judges.md, docs/figures/data/nine-protocols.md -->
But **PS/2 remains a FAIL**, with one fault still unexplained. <!-- src: docs/judges.md -->
SPI, JTAG and CAN [passed after earlier failures](lab-2026-12-14.md).

![UART transmit passed, but receive failed at the highest rate. SPI, JTAG and CAN passed after failures. I²C, USB, Ethernet and SWD got replies. PS/2 failed its counted run.](figures/wu-nine-real.svg)
<!-- src: docs/figures/data/nine-protocols.md, docs/judges.md -->

*Each square marks a test start, failures included. A reply shows the devices could talk.*

### When the host fell behind

I replayed transmitters from earlier tests on the board. Fed one word at a time, slower than in simulation, some ran out of data mid-message and [21 of 37 decoded](lab-2026-12-14.md#round-7c). <!-- src: docs/lab-2026-12-14.md, stranger/ROUND6B-RESULTS.md -->
Loading whole messages into packet memory with `send()` let DMA feed the engines.

| Board replay | How `send()` fed the engines | Decoded |
|---|---|---|
| [Round 8](verification.md#later-rounds) | Packet RAM and DMA | 36 of 37 <!-- src: stranger/ROUND6B-RESULTS.md, docs/verification.md --> |

sigrok and the project’s decoder [agreed on every result](../stranger/ROUND6B-RESULTS.md).

<a id="hardware-and-area"></a>

## From the design to the layout

![The layout with metal layers lifted above the logic and memory blocks.](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*Lifting the metal layers reveals where the memories sit beside the logic.*

The engines, memories, host interface and multiply unit share 8 × 4 tiles. <!-- src: info.yaml, docs/isa.md -->
The four large blocks are static memories, or SRAMs, <!-- src: docs/verification.md -->
and together they [occupy 17.8% of the core](verification.md#records-behind-the-write-up). <!-- src: docs/verification.md, docs/site/sitenums.py -->

<a id="what-is-claimed-and-how-it-is-checked"></a>

The layout [passed Tiny Tapeout’s precheck](verification.md#records-behind-the-write-up) and the standard flow’s timing checks at 66 MHz. <!-- src: docs/v5-layout-notes.md, docs/verification.md -->
Under my stricter constraints, it [passed every setup check](signoff-extra.md) at 50 MHz but not at 66 MHz. <!-- src: docs/signoff-extra.md -->
At 50 MHz, every test in the [run with gate and wire delays](gl-slow66.md) passed under typical conditions. A separate check [proved the layout read back from the final file matches the RTL](layout-eq.md#evidence).

<a id="key-takeaways"></a>

## What the checks caught

**A review found a hole in the timing tool.** Comparing the toolchain’s code with the proof’s rule revealed that it [read one instruction’s source from the wrong bits](timing-soundness-2026-12-16-oblivious-fix.md). The tool had passed a short program where an input bit decided whether the pins toggled at all. The fix left every shipped program’s verdict unchanged, and [new tests reject that program](timing-soundness-2026-12-16-oblivious-fix.md#the-fix). <!-- src: docs/timing-soundness-2026-12-16-oblivious-fix.md, sw/tests/test_timing_sound.py -->

**Gate simulation caught a pin dip.** In a routed layout, a pin the chip was driving high [briefly went low](verification.md#3-two-bugs-found-by-verification) as reset released it. The RTL had passed the same test, and after the fix the final layout passed too. <!-- src: docs/verification.md -->

**A datasheet caught what a decoder passed.** sigrok [decoded the board’s LED signal](../test/board/2026-12-09-capture-ws2812/README.md), but the pulse stayed low for [less than the maker’s current minimum](spec-audit.md#ws2812b-led-data). A separate board [confirmed the corrected pulse timings met those limits](../test/board/2026-12-14-lab/swap3/README.md), with no LED attached. <!-- src: docs/verification.md, docs/spec-audit.md, test/board/2026-12-14-lab/swap3/README.md -->

<a id="what-it-does-not-do"></a>

## Limits

- **No silicon.** I tested the design in simulation and on an FPGA with its own memories. I haven’t run the loader on the Tiny Tapeout demo board.
- **Timing proof.** The [whole-chip proof](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) covers digital pin timing for programs that pass the instruction rule. It excludes the multiply unit, host SPI timing and the memories. That includes all 17 qualifying shipped programs. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
  The proof covers board wires only when they connect an output directly to its matching input. It assumes the host doesn’t adapt its commands to the data. Each per-program proof fixes the pin map and uses clock divider 0. <!-- src: docs/certify-results.md, docs/judges.md -->
- **Tool limits.** The tool’s program-level code is [tested, not proved](../formal/rule-binding/RESULTS-2026-12-18.md). The assembler can [accept programs outside the stricter instruction rule](verification.md#1-verification-matrix). Across the repository, separate single-engine proofs [succeeded for 67 of 77 accepted programs](certify-results.md). <!-- src: docs/certify-results.md -->
  The rest remain unresolved, with no counterexample found.
- **Blind tests.** Claude Opus agents set tasks, wrote transmitters and judged their own work. GPT joined only in [later tests](verification.md#later-rounds), some on protocols Claude had invented. Judging [started late](../stranger/ROUND5-DEVIATIONS.md) with the inputs already public. Three passes needed reruns after a test rig fault. <!-- src: stranger/ROUND5-RESULTS.md -->
  Six deliberately wrong cases [got past the judges](../stranger/ROUND5-CONTROLS-RESULTS.md). <!-- src: stranger/ROUND5-CONTROLS-RESULTS.md -->
  Some programs in the [real-world protocol count](protocol-coverage.md#rules) needed help from the host computer.
- **Board tests.** CAN ran without transceivers and Ethernet used logic wires. USB missed electrical requirements. The host built CAN checksums, USB descriptors and Ethernet frames. <!-- src: docs/judges.md -->
  UART receive failed at the highest tested rate with [unexplained stray bytes](uart-rx-limits.md). The PS/2 rerun fixed the typing error but left the LED command failures unexplained. <!-- src: docs/lab-2026-12-14.md, docs/judges.md -->
  The separate board replay used programs whose authors could read decoder code. Before the counted engine swap, I [ran five trials](../test/board/declarations/2026-12-14-swap3.md). The agents fixed the checker and I revised the test plan. <!-- src: docs/writeup.md, test/board/declarations/2026-12-14-swap3.md -->
- **Layout checks.** [Input hold slack is negative](signoff-extra.md#what-the-negative-input-hold-means), so an input that changes right at a clock edge can be captured one clock early. The layout proof excludes memory contents. The simulator [reported timing violations](gl-slow66.md) only during reset and where external inputs first enter the clocked logic.

[Full limits and rerun rules](verification.md#4-known-limits) · [Blind tests and judging records](verification.md#blind-tests-rounds-and-counts)

## How I used AI

I set the goals, made the design decisions, ran the board tests and edited the write-up. AI agents wrote all the code. Claude Opus built most of the hardware, software, tests and proofs. Claude Fable reviewed claims and proposed designs. OpenAI’s GPT contributed to the RTL, timing, layout, proofs and much of this text. I’ve [listed their mistakes and the checks that caught them](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it).

## Check it yourself

Open the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1) and run these commands from the repository root. The tools are already installed.

| Check | Run | You should see |
| --- | --- | --- |
| 1. UART | `(cd sw && python3 hello_uart.py)` | `Hi` <!-- src: docs/writeup.md --> |
| 2. Engine proof | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` <!-- src: docs/writeup.md, docs/verification.md --> |
| 3. Clock comparison | `./reproduce.sh --only cosim -j4` | Pins match, 1,000 runs × 20,000 clocks in [CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) <!-- src: docs/writeup.md, docs/site/sitenums.py --> |
| 4. Maple Bus decoder, earlier program | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` <!-- src: docs/writeup.md --> |
| 5. Decoders | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` <!-- src: docs/writeup.md --> |
| 6. UART timing | `(cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm)` | `not flagged (X = 7): data cannot move a pin write to another tick` <!-- src: docs/writeup.md, docs/verification.md --> |
