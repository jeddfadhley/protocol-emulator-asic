<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a programmable protocol chip that keeps time

Chronium is a programmable protocol chip designed for fabrication on Tiny Tapeout. It learns a new protocol when you load a program.

On a serial link called UART, the receiver reads the wire at regular intervals. If the sender branches on each bit, the longer path can deliver the right bit too late.

With programmable input/output, or PIO, you can count clocks along a path. What holds for every message?

**A solver proved that changing the data cannot move a pin write to another clock tick.** The program must keep its branches and waits independent of the data.

[One proof](../formal/oblivious-chip/RESULTS-2026-12-16.md) covers every such program, the assembler’s timing tool checks yours, and a [counted run](../formal/rule-binding/RESULTS-2026-12-18.md) links its instruction verdicts to the proof. <!-- src: formal/oblivious-chip/RESULTS-2026-12-16.md, docs/timing-soundness.md, formal/rule-binding/RESULTS-2026-12-18.md -->

AI agents new to Chronium wrote transmitters from the manual. In simulation, **[65 of 68 passed](../stranger/ROUND5-RESULTS.md) on the first attempt** without help from the host computer. <!-- src: stranger/ROUND5-RESULTS.md, docs/judges.md -->

The guarantee covers [17 of the 48 programs that drive pins](ni-all2-results.md) in the shipped set. <!-- src: docs/timing-table.md, docs/ni-all2-results.md, docs/site/sitenums.py -->
The tool [flags the others](timing-table.md) because data or the bus can change their timing. The [I²C streaming program](timing-table.md#i2c_stream) waits for a clock pin it drives, so the bus’s rise time can delay the next write. <!-- src: docs/new-protocols.md, docs/timing-soundness.md -->
A flag doesn’t mean the program is broken.

I used a reprogrammable chip called an FPGA for the device tests. [Submission summary](judges.md) · [Limits](#limits) · [Check it yourself](#check-it-yourself)

![UART signals from the Python model. Above, branching on each bit shifts edges away from the dashed lines. Below, the shipped program keeps every edge on a line.](figures/wu-claim.svg)

*An edge is a rise or fall on the wire. In the upper program, written for this comparison, branching can delay an edge. Below, equal neighbouring bits remove an edge. The UART program sets the possible edge times. The data chooses which edges appear.*

## At a glance

<ul class="rounds nine" role="table" aria-label="Chronium at a glance">
<li role="row"><span class="lab" role="rowheader">Engines</span> <b class="big" role="cell">Three</b><!-- src: docs/isa.md, docs/site/sitenums.py --> <p role="cell">Each small processor <a href="isa.md#overview">runs its own program</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Protocol pins</span> <b class="big" role="cell">20 pins</b><!-- src: docs/fpga.md, info.yaml --> <p role="cell"><a href="info.md#pins">Eight bidirectional · seven outputs · five inputs</a></p><!-- src: docs/fpga.md, info.yaml --></li>
<li role="row"><span class="lab" role="rowheader">Program memory per engine</span> <b class="big" role="cell">512 instructions</b><!-- src: docs/isa.md, docs/new-protocols.md --> <p role="cell">Each engine <a href="isa.md#overview">fetches its own instructions</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Chip clock</span> <b class="big" role="cell">50 MHz</b><!-- src: info.yaml, docs/signoff-extra.md --> <p role="cell">The layout <a href="signoff-extra.md">meets the timing limits</a> at this speed.</p></li>
<li role="row"><span class="lab" role="rowheader">SPI write · simulation</span> <b class="big" role="cell">25 MHz</b><!-- src: docs/new-protocols.md, sw/programs/spi_fast.pasm --> <p role="cell">The <a href="../sw/programs/spi_fast.pasm">fast transmitter</a> reads from packet memory. On the FPGA I <a href="lab-2026-12-14.md#spi">set the controller clock</a> as high as 3.125 MHz.</p><!-- src: docs/lab-2026-12-14.md --></li>
<li role="row"><span class="lab" role="rowheader">Ethernet · FPGA</span> <b class="big" role="cell">10 Mbit/s</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">A network stack <a href="../test/board/2026-12-10-lab/README.md">answered pings</a> from the board.</p></li>
<li role="row"><span class="lab" role="rowheader">UART transmit · FPGA</span> <b class="big" role="cell">1,562,500 Bd</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">An external receiver <a href="../test/board/2026-12-09-xiao-uart-hw-forward/README.md">got every byte intact</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Wait timeouts</b> <p role="cell">An engine can <a href="isa.md#22-wait-timeouts-trap">handle a missing reply</a> itself.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">CRC + decoder</b> <p role="cell">Each engine has a <a href="isa.md#23-crc-unit">CRC checksum unit</a> and a <a href="isa.md#26-receive-line-decoding">line decoder</a> to recover bits.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Half-clock edges</b><!-- src: docs/programming.md --> <p role="cell">A program can <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">change a pin on the falling clock edge</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Packet RAM + DMA</b> <p role="cell">Direct memory access <a href="isa.md#3a-packet-ram-and-dma">moves messages</a> between shared memory and the engines.</p></li>
<li role="row"><span class="lab" role="rowheader">Tiny Tapeout</span> <b class="big" role="cell">8 × 4 tiles</b><!-- src: info.yaml, docs/site/sitenums.py --> <p role="cell">Logic and memory <a href="v5-layout-notes.md#lock-layout-sign-off">occupy 61.4% of the core</a>.</p><!-- src: docs/v5-layout-notes.md --></li>
</ul>

<a id="can-it-run-protocols-nobody-wrote-for-it"></a>

## Can it learn a new protocol?

Maple Bus connects a Sega Dreamcast to its controllers. A receiver checks a message by combining its bytes with an operation called XOR. The sender includes that result as a checksum.

Chronium has no XOR instruction. The agent writing the [Maple Bus transmitter](../stranger/maple_bus-r5/handin.py) made the programmable checksum unit do the XOR instead. The decoder [read the message back](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt).

### What the agents could see

To avoid choosing easy protocols, I used every raw signal decoder in sigrok, a toolkit for reading recorded signals. In the blind test each agent [got an assignment](../stranger/ROUND5-PREREG.md#procedure), the manual and programming tools. None had project history, example programs or decoder source code.

A public draw [set the test messages](../stranger/ROUND5-PREREG.md#seed) after the agents submitted their programs. To pass, each transmitter had to meet the timing limits and send a message sigrok could read. It had to run unchanged on the Verilog hardware design, or RTL.

<a id="not-only-protocols"></a>

Some decoders just measure signals. I grouped variants together and counted each protocol once across the project. <!-- src: docs/protocol-coverage.md --> Programs for 64 real-world protocols [passed the RTL tests](protocol-coverage.md#rules). <!-- src: docs/protocol-coverage.md -->
[Later tests](verification.md#later-rounds) included receivers and protocols invented for the occasion.

### Protocols written after the hardware froze

I froze an early version of the hardware. The agents [added these protocols](new-protocols.md#five-protocols-after-the-first-freeze) without changing the RTL.

- [1-Wire temperature sensor](../sw/programs/onewire.pasm) · 26 instructions <!-- src: docs/new-protocols.md -->
- [NEC infrared remote](../sw/programs/nec_ir.pasm) · 21 instructions <!-- src: docs/new-protocols.md -->
- [PS/2 keyboard host](../sw/programs/ps2_host.pasm) · 29 instructions <!-- src: docs/new-protocols.md -->
- [Serial Wire Debug](../sw/programs/swd.pasm) · 13 instructions <!-- src: docs/new-protocols.md -->
- [CAN transmitter with arbitration](../sw/programs/can_tx.pasm) · 21 instructions <!-- src: docs/new-protocols.md -->

The original CAN program could start sending while another device was still talking. The revised program [uses a wait timeout to detect an idle bus](new-protocols.md#what-we-learned-protocol-by-protocol). Activity on the bus restarts the wait. The transmitter starts when the wait expires.

## How it works

The host computer loads programs over SPI, a serial link, then starts the engines. The engines [borrow their basic instructions from PIO](isa.md#overview). They can read a pin, send a bit or jump to another instruction.

I kept the host off the chip. A CPU on the chip would add delays at the pins as it handled interrupts or waited for a shared bus. I wanted the program alone to decide when a pin can change.

![The host loads each engine’s program over SPI. Each engine has a checksum unit and a line decoder. All share the pins, packet memory and a multiply unit.](figures/v5-block-diagram.svg)

*With DMA, an engine can send an entire message without waiting for the host between bytes.*

<a id="two-protocols-at-once"></a>

### Three protocols at once
<!-- src: docs/judges.md, test/board/2026-12-14-lab/swap3/README.md -->

On the FPGA, DMA kept UART and SPI running from packet memory. I [reloaded the remaining engine 20 times](../test/board/2026-12-14-lab/swap3/README.md), alternating between I²C and the WS2812 protocol for LEDs. <!-- src: test/board/2026-12-14-lab/swap3/README.md, docs/judges.md -->

A separate board timed every UART byte and every SPI clock period during the swaps. Every interval [stayed within 10 ns of its mean](../test/board/2026-12-14-lab/swap3/verdict.json), the resolution of the checker. <!-- src: test/board/2026-12-14-lab/swap3/verdict.json, docs/judges.md -->

### Counting out a byte

Here’s the [UART transmitter](../sw/programs/uart_tx.pasm) from the lower trace. The wire starts high. The host sets the counter `X` to seven. <!-- src: sw/programs/uart_tx.pasm -->
An engine tick lasts a whole number of chip clocks. Each instruction takes one tick plus the delay in square brackets and any time spent waiting. <!-- src: docs/isa.md -->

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

The `set` that pulls the wire low adds seven ticks of delay. <!-- src: docs/programming.md -->
That gives the start bit eight ticks. <!-- src: docs/programming.md -->
Inside the loop, `out` sends a bit in one tick. <!-- src: docs/programming.md -->
The jump takes seven ticks including its delay. <!-- src: docs/programming.md -->
Each pass through the loop lasts as long as the start bit. The jump tests the counter alone, so every byte takes the same path.

The stop bit includes the counter reset and the next `pull`. If the next byte arrives late, `pull` waits with the wire high. Try changing the byte in the [UART playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html). Which edges disappear?

### Debugging a program

The host sends [`STEP`](isa.md#21-ticks-and-timing) to advance a stopped engine exactly one tick. You can then read `X` and see which instruction comes next. <!-- src: docs/isa.md, sw/pemu/scenarios.py -->

In your browser, the [X-ray explorer](https://jeddfadhley.github.io/protocol-emulator-asic/xray-explorer/index.html) maps which glitches make the UART receiver misread a byte. You can see when it samples each bit. <!-- src: docs/xray-explorer/index.html -->

With [four instructions](../sw/programs/edge_stamp.pasm), a spare engine becomes a logic analyser, recording the tick of each edge. The host [exports the recording for PulseView](verification-details.md#opening-a-run-in-pulseview-swpemuexport_pulseviewpy), sigrok’s viewer. <!-- src: sw/programs/edge_stamp.pasm, docs/verification-details.md -->

## Does it keep time?

Other designs could drive pins with configurable shifters and timers or a small FPGA fabric. A timed event table could schedule pin writes, while a small CPU could delay them by branching on data.

With a small instruction set, Chronium fits the space on Tiny Tapeout and [runs protocols written after the hardware froze](new-protocols.md#five-protocols-after-the-first-freeze). You can count ticks in the code, and the assembler checks the timing rule.

Imagine two copies of Chronium running the same program with different messages. <!-- src: formal/oblivious-chip/RESULTS-2026-12-16.md -->
Keep the host commands and external signals the same. Can the message change *when* a program writes a pin?

<ul class="rounds" role="table" aria-label="Timing questions: PIO-style timing compared with Chronium">
<li role="row"><span class="lab" role="rowheader">What can a tool check?</span> <b class="big" role="cell">Pin write times</b> <p role="cell"><b>PIO-style timing.</b> It can add <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">instruction times and delays</a> along a chosen path. <b>Chronium.</b> The assembler <a href="timing-table.md">lists write ticks</a> and flags decisions that can move them.</p></li>
<li role="row"><span class="lab" role="rowheader">What is proved on the RTL?</span> <b class="big" role="cell">Same write ticks</b> <p role="cell"><b>PIO-style timing.</b> A cycle count assumes the hardware follows those timings. <b>Chronium.</b> A solver <a href="ni-all2-results.md">proves the pin schedule holds</a> for every pair of data streams and runs of any length.</p></li>
<li role="row"><span class="lab" role="rowheader">What holds for all programs?</span> <b class="big" role="cell">One proof</b> <p role="cell"><b>PIO-style timing.</b> A new path needs its own count. <b>Chronium.</b> The <a href="../formal/oblivious-chip/RESULTS-2026-12-16.md">whole-chip proof</a> covers every program that obeys the rule.</p></li>
</ul>

At each clock the solver can choose any instruction that obeys the rule. It gives both copies that same instruction. That’s how the proof covers programs nobody has written yet.

On each half clock, the solver proves that both copies can write exactly the same set of pins. <!-- src: formal/oblivious-chip/RESULTS-2026-12-16.md -->
That holds even when the engines compete for packet memory. The data decides whether a pin actually changes.

The assembler traces paths through a program. An [independent check](timing-soundness.md#an-independent-check) looks for instructions that let data control a branch or a wait. All the qualifying shipped programs [pass both checks](timing-table.md). <!-- src: docs/timing-table.md -->

A [further check binds the timing tool to the whole-chip proof](../formal/rule-binding/RESULTS-2026-12-18.md). **For all 65,536 instruction words, the tool’s verdict matches the proved rule.** <!-- src: formal/rule-binding/RESULTS-2026-12-18.md -->
The counted run caught **55 of 55 controls**, each a deliberate fault. <!-- src: formal/rule-binding/RESULTS-2026-12-18.md -->

The [whole-chip proof now includes](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) the line decoders and the pad loop, where Chronium reads back its own outputs.
Data still cannot move a pad or flag change to another clock or half clock.
The counted run caught **53 of 53 controls**. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

The solver also [proved the result separately](ni-all2-results.md) for every qualifying shipped program, including UART transmit and the SPI controller.

<a id="named-protocols"></a>
<a id="the-nine-protocols-in-the-brief"></a>
<a id="a-scope-and-real-devices-10-december"></a>

## Measured on an FPGA board

An audio chip [returned its ID over I²C](../test/board/2026-12-10-lab/README.md). <!-- src: docs/judges.md -->
A Mac recognised Chronium as a USB keyboard and accepted the text it typed.

![A Mac text editor displays a chip drawn in text and a greeting typed by Chronium.](media/board/usb-keyboard-mac-textedit.png)

*Chronium [typed the drawing into a Mac](media/board/usb-keyboard-mac.mp4). The engine handled the timing of each USB reply.*

The board exchanged data with real devices over all nine competition protocols. <!-- src: docs/judges.md, docs/figures/data/nine-protocols.md -->
**PS/2 remains a FAIL.** <!-- src: docs/judges.md -->
SPI, JTAG and CAN [passed after earlier failures](lab-2026-12-14.md).

![UART transmit passed, but receive failed at the highest rate. SPI, JTAG and CAN passed after failures. I²C, USB, Ethernet and SWD got replies. PS/2 failed its counted run.](figures/wu-nine-real.svg)
<!-- src: docs/figures/data/nine-protocols.md, docs/judges.md -->

*Each square marks a test start. A reply shows the devices could talk. The squares also show failures along the way.*

### When the host fell behind

I also replayed earlier blind transmitters on the board and recorded their signals. Host reads took longer on the board than in simulation. Some transmitters ran out of data halfway through a message. I switched to a version of `send()` that loaded the whole message into packet memory before transmission. DMA then fed the engine as it ran.

| Board replay | How `send()` fed the engines | Decoded |
|---|---|---|
| [Round 8](verification.md#later-rounds) | Packet RAM and DMA | 36 of 37 <!-- src: stranger/ROUND6B-RESULTS.md, docs/verification.md --> |

The project’s decoder and sigrok [agreed on every result](../stranger/ROUND6B-RESULTS.md).

<a id="hardware-and-area"></a>

## From the design to the layout

![The layout with metal layers lifted above the logic and memory blocks.](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*Lifting the metal layers reveals where the memories sit beside the logic.*

The engines share the 8 × 4 tiles with the memories, host interface and multiply unit. <!-- src: info.yaml, docs/isa.md -->
The four large blocks are static memories, or SRAMs. <!-- src: docs/verification.md -->
Together the SRAMs [occupy 17.8% of the core](verification.md#records-behind-the-write-up). <!-- src: docs/verification.md, docs/site/sitenums.py -->

With the SRAMs included, [utilisation reached 61.4%](v5-layout-notes.md#lock-layout-sign-off). <!-- src: docs/v5-layout-notes.md -->
The layout tools inserted 13,079 timing repair buffers to adjust signal delays. <!-- src: docs/v5-layout-notes.md -->
Those buffers alone occupied about 30% of the standard-cell area. <!-- src: docs/v5-layout-notes.md -->

<a id="what-is-claimed-and-how-it-is-checked"></a>

The agents compared the RTL with a Python model on every clock. Simulating the gates [caught a pin dropping low](verification.md#3-two-bugs-found-by-verification) during reset. The final layout passed the same test after the fix.

The layout [passed the Tiny Tapeout precheck](verification.md#records-behind-the-write-up) and the standard flow’s timing checks at 66 MHz. <!-- src: docs/v5-layout-notes.md, docs/verification.md -->
The layout passed the [stricter checks](signoff-extra.md) in every case at 50 MHz. <!-- src: docs/signoff-extra.md -->
At that clock, every test in the [run with gate and wire delays](gl-slow66.md) passed under typical conditions. A separate check [proved that the layout read back from the final file matches the RTL](layout-eq.md#evidence).

<a id="what-it-does-not-do"></a>

## Limits

- **No silicon.** I tested the design in simulation and on an FPGA with its own memories. I haven’t run the loader on the Tiny Tapeout demo board.
- **Timing proof.** The [whole-chip proof](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) covers digital pin timing for programs that pass the instruction rule. That includes all 17 qualifying shipped programs. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
  The proof covers board wires only when they connect an output directly to its matching input. It assumes the host doesn’t adapt its commands to the data. Each per-program proof fixes the pin map and uses clock divider 0. <!-- src: docs/certify-results.md, docs/judges.md -->
- **Tool limits.** I [tested the tool’s program-level code](../formal/rule-binding/RESULTS-2026-12-18.md). It remains unproved. The assembler can [accept programs outside the stricter instruction rule](verification.md#1-verification-matrix). Across the repository, separate single-engine proofs [succeeded for 67 of 77 accepted programs](certify-results.md). <!-- src: docs/certify-results.md -->
  The rest remain unresolved. The solver found no counterexample.
- **Blind tests.** Claude Opus agents set tasks, wrote transmitters and judged their own work. GPT joined only in [later tests](verification.md#later-rounds). Judging [started late](../stranger/ROUND5-DEVIATIONS.md) with the inputs already public. Three passes needed reruns after a test rig fault. <!-- src: stranger/ROUND5-RESULTS.md -->
  Six deliberately wrong signals [passed every check](../stranger/ROUND5-CONTROLS-RESULTS.md). <!-- src: stranger/ROUND5-CONTROLS-RESULTS.md -->
  Some programs in the [real-world protocol count](protocol-coverage.md#rules) needed help from the host computer.
- **Board tests.** CAN ran without transceivers and Ethernet used logic wires. USB missed electrical requirements. The host built CAN checksums, USB descriptors and Ethernet frames. <!-- src: docs/judges.md -->
  UART receive failed at the highest tested rate with [unexplained stray bytes](uart-rx-limits.md). The PS/2 rerun fixed the typing error but left the LED command failures unexplained. <!-- src: docs/lab-2026-12-14.md, docs/judges.md -->
  The separate board replay used programs whose authors could read decoder code. Before the counted engine swap, I [ran five trials](../test/board/declarations/2026-12-14-swap3.md). The agents fixed the checker and I revised the test plan. <!-- src: docs/writeup.md, test/board/declarations/2026-12-14-swap3.md -->
- **Layout checks.** I excluded the SRAMs when calculating the timing buffers’ share of standard-cell area. The layout proof excludes memory contents. The simulator [reported timing violations](gl-slow66.md) only during reset and where external inputs first enter the clocked logic.

[Full limits and rerun rules](verification.md#4-known-limits) · [Blind tests and judging records](verification.md#blind-tests-rounds-and-counts)

## How I used AI

I set the goals, made the design decisions, ran the board tests and edited the write-up. AI agents wrote all the code. Claude Opus built most of the hardware, software, tests and proofs. Claude Fable reviewed claims and proposed designs. OpenAI’s GPT contributed to the RTL, timing, layout, proofs and much of this text. I’ve [listed their mistakes and the checks that caught them](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it).

## Key takeaways

- **Branch on the counter.** Changing a bit can’t lengthen the UART loop.
- **Buffer the message.** Loading packet memory first lets the engine send without waiting for the host between bytes.
- **Measure the pulses.** A decoder accepted LED pulses outside the maker’s limits. A separate board [confirmed the corrected pulses met those limits](../test/board/2026-12-14-lab/swap3/README.md).

## Check it yourself

Open the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1) and run these commands from the repository root. The tools are already installed. Continuous integration checks the quoted UART timing verdict.

| Check | Run | You should see |
| --- | --- | --- |
| 1. UART | `(cd sw && python3 hello_uart.py)` | `Hi` <!-- src: docs/writeup.md --> |
| 2. Engine proof | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` <!-- src: docs/writeup.md, docs/verification.md --> |
| 3. Clock comparison | `./reproduce.sh --only cosim -j4` | Pins match, 1,000 runs × 20,000 clocks in [CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) <!-- src: docs/writeup.md, docs/site/sitenums.py --> |
| 4. Maple Bus decoder, earlier program | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` <!-- src: docs/writeup.md --> |
| 5. Decoders | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` <!-- src: docs/writeup.md --> |
| 6. UART timing | `(cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm)` | `not flagged (X = 7): data cannot move a pin write to another tick` <!-- src: docs/writeup.md, docs/verification.md --> |

