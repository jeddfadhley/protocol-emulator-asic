<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a programmable protocol chip that keeps time

Chronium is designed for fabrication on Tiny Tapeout. To teach it a new protocol, load a program into one of its three small processors.

On the [Why page](judges.md), the reader misread 37 of 256 bytes because a 1 took longer to send than a 0. Here I’ll write a sender that can’t do that, check it with a tool, then explain the proof. <!-- src: docs/site/uart-all-bytes.json -->

**If a program never branches or waits on its data, the data can’t change when it writes a pin.** The proof holds under [these conditions](#limits). **17 of 48** shipped programs that drive pins qualify.

I gave the manual and tools to 68 AI agents who’d never seen Chronium. Each wrote a transmitter for a different decoder in sigrok, a toolkit for reading recorded signals. In simulation, **65 of 68** passed the blind test.

No chip has been made. I ran the device tests on an FPGA, a reprogrammable chip.

## What do people use today?

Most chips use a fixed circuit per protocol. It keeps time but can’t learn new protocols. You can change protocols in firmware, the code a processor runs. Longer paths can delay bits, as on this UART link, which sends bits down one wire.

![UART signals in the Python model. Above, some edges miss the dashed lines. Below, every edge falls on a line.](figures/wu-claim.svg)

*An edge is a rise or fall on the wire. Above, the comparison program branches and can delay an edge. Below, the shipped program fixes the possible edge times.*

The Raspberry Pi Pico’s programmable I/O (PIO) runs small programs to drive pins. Each step takes a known number of clocks. A Pico can send a UART with one path too. Chronium’s pin processor [grew out of PIO](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) and keeps its instruction format. <!-- src: docs/isa.md Overview, docs/programming.md appendix -->

What if a device never replies? PIO can wait indefinitely. The Pico’s main processor often handles missing replies and calculates checksums, values used to check messages. I wanted the pin program to handle both. Could I prove its timing too? <!-- src: docs/programming.md appendix, "PIO waits forever" -->

![On the Pico the processor often helps the pin program. On Chronium the pin program can handle missing replies and checksums itself.](figures/wu-pico.svg)

*Both send the same message. Each Chronium processor can calculate the checksum and stop waiting after a set time.*

You can buy a Pico today. I’m comparing only pin programs and how you check their timing.

[Why Chronium?](judges.md) · [Limits](#limits) · [Check it yourself](#check-it-yourself)

<a id="how-it-works"></a>

## What’s inside an engine?

I call each pin processor an **engine**. A host computer loads programs over SPI, a serial link, then starts the engines.

Why keep the host off the chip? An on-chip processor driving pins could pause to handle an urgent request or wait for a shared connection.

The host sets the number of whole chip clocks per **tick**. <!-- src: docs/isa.md 2.1 -->
Each program step, or **instruction**, takes one tick plus any wait and any delay in square brackets. <!-- src: docs/isa.md 2.1 -->

How does the engine know when it’s sent a byte? It counts bits. **X and Y** are small stores called registers, often used as counters. I’ll use **X**. <!-- src: docs/isa.md Overview -->

While **X** counts, the output **shift register** feeds the pin one bit at a time. It holds a group of bits called a word. Another shift register collects incoming bits. <!-- src: docs/programming.md, The model in one paragraph -->

Where does the next word wait? The host queues up to four words in a **FIFO**. The first word in comes out first. <!-- src: docs/programming.md, "The TX FIFO holds 4 words" -->

I’ll use four [instructions borrowed from PIO](isa.md#overview).

| Instruction | What it does | Ticks |
|---|---|---|
| `pull` | Moves the next word from the FIFO into the shift register | 1, plus any wait for a word |
| `out pins, 1` | Puts the shift register’s next bit on a pin | 1 |
| `set pins, 0` | Drives the pin low. `set x, 7` loads the counter instead. | 1 |
| `jmp x--, label` | Jumps to `label` if X isn’t zero, then counts X down | 1 |
<!-- src: docs/programming.md Instructions, docs/isa.md 2.1 -->

<!-- engine-model -->

![The host loads programs over SPI. Engines have their own checksum units and line decoders. They share pins, packet memory and a multiply unit.](figures/v5-block-diagram.svg)

*Direct memory access (DMA) feeds messages from packet memory so the engine needn’t wait for the host between bytes.*

## At a glance

<ul class="rounds nine" role="table" aria-label="Chronium at a glance">
<li role="row"><span class="lab" role="rowheader">Engines</span> <b class="big" role="cell">Three</b><!-- src: docs/isa.md, docs/site/sitenums.py --> <p role="cell">Each small processor <a href="isa.md#overview">runs its own program</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Protocol pins</span> <b class="big" role="cell">20 pins</b><!-- src: docs/fpga.md, info.yaml --> <p role="cell"><a href="info.md#pins">Eight work both ways · seven outputs · five inputs</a></p><!-- src: docs/fpga.md, info.yaml --></li>
<li role="row"><span class="lab" role="rowheader">Program memory per engine</span> <b class="big" role="cell">512 instructions</b><!-- src: docs/isa.md, docs/new-protocols.md --> <p role="cell">Each engine <a href="isa.md#overview">fetches its own instructions</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Chip clock</span> <b class="big" role="cell">50 MHz</b><!-- src: info.yaml, docs/signoff-extra.md --> <p role="cell">Every <a href="signoff-extra.md">setup check passes</a>. These checks ask whether data arrives early enough before a clock edge.</p></li>
<li role="row"><span class="lab" role="rowheader">SPI write · simulation</span> <b class="big" role="cell">25 MHz</b><!-- src: docs/new-protocols.md, sw/programs/spi_fast.pasm --> <p role="cell">The <a href="../sw/programs/spi_fast.pasm">fast transmitter</a> reads from packet memory. On the FPGA, the controller <a href="lab-2026-12-14.md#spi">passed at a 3.125 MHz setting</a>.</p><!-- src: docs/lab-2026-12-14.md --></li>
<li role="row"><span class="lab" role="rowheader">Ethernet · FPGA</span> <b class="big" role="cell">10 Mbit/s</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">A network stack <a href="../test/board/2026-12-10-lab/README.md">answered pings</a> from the board.</p></li>
<li role="row"><span class="lab" role="rowheader">UART transmit · FPGA</span> <b class="big" role="cell">1,562,500 Bd</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">An external receiver <a href="../test/board/2026-12-09-xiao-uart-hw-forward/README.md">got every byte intact</a>. Here baud means bits per second.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Wait timeouts</b> <p role="cell">An engine can <a href="isa.md#22-wait-timeouts-trap">handle a missing reply</a> itself.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">CRC + decoder</b> <p role="cell">Each engine has a <a href="isa.md#23-crc-unit">CRC checksum unit</a> and a <a href="isa.md#26-receive-line-decoding">line decoder</a> to recover bits.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Half-clock edges</b><!-- src: docs/programming.md --> <p role="cell">A program can <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">change a pin on the falling clock edge</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Packet RAM + DMA</b> <p role="cell">Direct memory access <a href="isa.md#3a-packet-ram-and-dma">moves messages</a> between shared memory and the engines.</p></li>
<li role="row"><span class="lab" role="rowheader">Tiny Tapeout</span> <b class="big" role="cell">8 × 4 tiles</b><!-- src: info.yaml, docs/site/sitenums.py --> <p role="cell">Logic and memory <a href="v5-layout-notes.md#lock-layout-sign-off">occupy 61.4% of the core</a>.</p><!-- src: docs/v5-layout-notes.md --></li>
</ul>

<a id="counting-out-a-byte"></a>

## Write your first program, tick by tick

The sender on the Why page kept two checklists, one for a 0 and one for a 1. This one uses the same list for every bit.

- Write the next bit to the pin. That takes one tick.
- Count it and wait before repeating. That takes seven ticks.

<!-- one-list -->

Find those two lines after `bitloop` in the shipped [UART transmitter](../sw/programs/uart_tx.pasm). A start bit comes before the data and a stop bit after it. Each lasts eight ticks. <!-- src: sw/programs/uart_tx.pasm -->

The wire starts high. The host sets `X` to seven once and the program resets it after each byte.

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

At tick 0, `pull` fetches the byte if it’s ready. For the start bit, `set` drives the wire low for one tick plus seven ticks of delay. <!-- src: docs/programming.md -->

Why start `X` at seven? The program sends a bit before testing `X`, so seven jumps back give eight data bits.

Where are the stop bit’s eight ticks? Driving the wire high takes six including the delay. Resetting `X` takes one. `.wrap` returns instantly to `pull` for the last tick. If the next byte is late, the wire stays high.

<!-- tick-stepper -->

Add one to the host’s clock divider setting to get chip clocks per tick. <!-- src: docs/programming.md, Worked example -->
What setting gives about 115,200 baud? With a 50 MHz clock, divide 50,000,000 by `8 × 115,200` and subtract one. Round 53.25 to 53. Each bit lasts 432 clocks. That’s 0.47% fast, within a UART receiver’s tolerance. <!-- src: docs/programming.md, Worked example -->

With a byte ready at tick 0, when does the stop bit start?

<details><summary>Answer</summary>

The start bit begins at tick 1 and the data at tick 9. Eight bits take 64 ticks, so the stop bit starts at tick 73. <!-- src: output of python3 -m pemu.asm --timing programs/uart_tx.pasm -->

</details>

Change the byte in the [UART playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html). Which edges disappear?

### Debugging a program

The [X-ray explorer](https://jeddfadhley.github.io/protocol-emulator-asic/xray-explorer/index.html) shows when the receiver looks at each bit. <!-- src: docs/xray-explorer/index.html -->

With [four instructions](../sw/programs/edge_stamp.pasm), a spare engine records the tick of each edge [for PulseView](verification-details.md#opening-a-run-in-pulseview-swpemuexport_pulseviewpy), sigrok’s signal viewer. <!-- src: sw/programs/edge_stamp.pasm, docs/verification-details.md -->

<a id="can-it-run-protocols-nobody-wrote-for-it"></a>

## Can it learn a new protocol?

Could a newcomer program a trickier protocol? One agent got Maple Bus, the link between a Sega Dreamcast and its controllers. Each message ends with a checksum made by combining bytes with XOR. XOR sets a bit wherever two bytes differ.

Chronium has no XOR instruction. What would you use?

The agent [used the chip’s CRC checksum unit](../stranger/maple_bus-r5/handin.py). <!-- src: stranger/maple_bus-r5/handin.py, stranger/maple_bus-r5/NOTES.md -->
The manual lists only standard checksums. The agent [worked out the setting](../stranger/maple_bus-r5/NOTES.md). <!-- src: stranger/maple_bus-r5/NOTES.md, "isa.md §2.3 ... I worked it out" -->

Picture the checksum register shifting left. The unit XORs the bit that falls off the top with the incoming bit. A setting called the polynomial tells it where to feed the result back. <!-- src: docs/isa.md 2.3 -->
With x⁸ + 1 the result goes back only at the bottom. After eight shifts, each old bit is back in place, XORed with its partner in the new byte.

Try it on a real message, feeding in each byte high bit first. Start at `00` in hex. `01` gives `01`, then `3F` gives `3E`. The rest, `2C 51 23 7B F1 05`, give the checksum `EF`. <!-- src: docs/site/maple-frame.json (bytes 01 3F 2C 51 23 7B F1 05, checksum EF); the running values are my arithmetic -->

<!-- maple-sum -->

sigrok [read back the message with the correct checksum](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt).

The [Maple Bus preset](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple) uses an earlier agent’s transmitter with the same trick. <!-- src: docs/playground/presets.js, stranger/maple_bus/maple_tx.pasm -->
Change the last byte from `05` to `04`. What happens to `EF`? Press Run to see `EE`.

### What the agents could see

I used all 68 raw signal decoders in sigrok to avoid picking easy ones. In Round 5 each agent [got an assignment](../stranger/ROUND5-PREREG.md#procedure) and could test on the Python model. I withheld project history, example programs and decoder source code. <!-- src: stranger/ROUND5-PREREG.md, stranger/ROUND5-EFFORT.md -->

Once all 68 submissions were in, a public draw [set the messages](../stranger/ROUND5-PREREG.md#seed). Each transmitter had to meet timing limits and run unchanged on the simulated hardware design (RTL) without host help. <!-- src: stranger/ROUND5-RESULTS.md -->
Only [first submissions](../stranger/ROUND5-RESULTS.md) counted. sigrok had to recover the message. <!-- src: stranger/ROUND5-RESULTS.md, docs/judges.md -->

![sigrok decoded 68 of 68 on the Python model in Round 5 and 66 of 68 on the RTL in Round 5. On the FPGA, sigrok decoded 36 of 37 earlier transmitters in Round 8. Overall, 65 of 68 passed every judge in Round 5. In Round 8 send() used packet RAM and DMA. Over USB the same 37 gave 19 in Round 6, 21 in Round 7c and 27 in Round 7d.](figures/wu-blind-flow-r5.svg)
*sigrok decoded all 68 on the Python model and 66 on the RTL. One of those needed host help, leaving 65 passes.*

The FPGA replay used **earlier transmitters**. With messages in on-chip memory, sigrok decoded 36 of 37.

<!-- round5-grid -->

*Of 68 transmitters, 65 passed (green), two failed in hardware simulation (pink crosses) and one needed host help (orange plus).*

The failed `spi` was a blind submission. The project ships a different SPI program.

I published each prediction before the test.

| Blind test | What the agents wrote | Passed | Predicted |
|---|---|---|---|
| [Transmitter test](../stranger/ROUND5-RESULTS.md) | Transmitters for all 68 sigrok decoders | 65 of 68 | 50 |
| [Receive test](../stranger/RECEIVE-RESULTS.md) | Receivers for 8 randomly chosen decoders | 8 of 8 | 3 |
| [GPT, a different AI family](../stranger/XVENDOR-RESULTS.md) | Receivers for 30 decoders | 29 of 30 | 17 |
| [Invented protocols](../stranger/INVENTED-RESULTS.md) | Programs for new protocols | Claude 27 of 30, GPT 23 of 30 | Claude 21, GPT 19 |

<a id="not-only-protocols"></a>

Programs for 64 distinct real-world protocols [passed the RTL tests](protocol-coverage.md#rules) across the project. Project programs covered 27 and blind submissions added the rest. [Later tests](verification.md#later-rounds) included receivers. <!-- src: docs/protocol-coverage.md -->

### Protocols nobody had published

Could the agents have remembered the protocols? After the design froze, Claude sessions unfamiliar with Chronium [invented new ones](../stranger/INVENTED-PREREG.md). <!-- src: stranger/INVENTED-PREREG.md, stranger/INVENTED-RESULTS.md -->
A public draw picked 30. Both AI families tried each protocol with the manual. [Claude passed 27 of 30 and GPT passed 23 of 30](../stranger/INVENTED-RESULTS.md). The other ten attempts passed only with lookup tables built by the host. <!-- src: stranger/INVENTED-RESULTS.md -->

### Protocols written after the hardware froze

After I froze an early design, project agents [wrote five protocols](new-protocols.md#five-protocols-after-the-first-freeze), from 1-Wire to a CAN transmitter. The project built the test devices too, so this wasn’t blind.

Four fitted in full. The chip could send CAN frames, but [a full receiver needed arithmetic](new-protocols.md#what-we-learned-protocol-by-protocol) the engines lacked. That [led to hardware changes](new-protocols.md#history), and the final design receives CAN. <!-- src: docs/new-protocols.md -->

After the final RTL freeze, [five more programs](new-protocols.md#spi-modes-1-to-3-and-an-i2c-target) added the other three SPI controller modes, an SPI device and an I²C target. All five [matched the model clock for clock](../test/gl-added/RESULTS.md) in gate simulations of the final layout. The timing tool flags two that follow an external clock. <!-- src: docs/new-protocols.md, test/gl-added/RESULTS.md -->

<a id="does-it-keep-time"></a>

## The rule, and the tool that checks it

What keeps the UART sender on time? **No branch or wait depends on the data.** The jump tests only `X`.

Doesn’t `pull` wait for data? It waits for a byte to arrive. The byte’s value makes no difference.

The assembler turns the program into machine code. Its timing tool lists when each pin write can happen. Can you find the stop bit?

```
; timing: uart_tx (6 words; config: X = 7)
; after restart (first tick = 0):
;   line    8 pull                             waits for TX FIFO word (pull): from tick 0
; after `pull` (line 8) completes:
;   line    9 set pins, 0      [7]             SET pins (value): tick 1
;   line   11 out pins, 1                      OUT pins (value): tick 9 + 8k (k = 0..7)
;   line   13 set pins, 1      [5]             SET pins (value): tick 73
;   line    8 pull                             waits for TX FIFO word (pull): from tick 80
; not flagged (X = 7): data cannot move a pin write to another tick; it chooses only the values written and, through a `skip`, whether a listed write happens. Tested, not proved: docs/timing-soundness.md
```
<!-- src: output of (cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm), run in the worktree 19 Dec -->

The verdict is “not flagged”. For the faulty sender, the tool points to the line that asks whether the bit is a 0.

```
; DATA CAN MOVE A PIN WRITE OR AN EVENT:
;   line 12 `jmp !y, zero` decides on Y: one copy writes nothing, the other SET pins (value) on the same tick
```
<!-- src: output of (cd sw && python3 -m pemu.asm --timing ../docs/site/scrolly_branchy.pasm), last two lines, 19 Dec -->

Why that jump? `Y` holds the bit. The tool compares two copies sending different bits, tick by tick. Here only one copy writes the pin.

On the Why page I shortened one step from five ticks to four (`[4]` becomes `[3]`). Then one more line broke it again. What does the tool say?

| The sender | What the tool says | Bytes misread |
|---|---|---|
| As first written | Flagged at line 12 | 37 of 256 |
| With the 5 changed to a 4 | Not flagged | None |
| With one more line added | Flagged at line 12 | 37 of 256 |
<!-- src: the timing tool on scrolly_branchy.pasm, on it with [4] -> [3] on the 1 path, and on that plus `mov x, x`; docs/site/uart-all-bytes.json, docs/site/how/uart-extra.json -->

In the middle row the paths balance. The jump still depends on the bit, so this sender falls outside the proof.

**The timing tool is tested, not proved.** The hardware proof requires both branches and waits to be independent of the data.

A flag isn’t always a fault. In the [tone program](../sw/programs/tone.pasm) the data sets each note’s length, so it should move the edges.

See [which 17 of the 48 programs qualify for proof](ni-all2-results.md). <!-- src: docs/timing-table.md, docs/ni-all2-results.md, docs/site/sitenums.py -->
Why does the tool [flag some competition protocols](timing-table.md)? <!-- src: docs/timing-table.md -->

| Why the tool flags it | Examples |
|---|---|
| The protocol makes timing depend on data | USB’s bit stuffing adds bits, changing packet length. A CAN transmitter stops driving when another wins control of the bus. |
| The host’s word sets a length or a count | Ethernet’s frame length, JTAG’s cycle count, SWD’s bit count and direction |
| The program waits on the bus | I²C waits for the clock line to rise. A slow rise can delay later edges. |
<!-- src: docs/verification.md, "Pin timing is fixed by the program", table of flagged required protocols -->

## How the proof works

Picture two copies of the RTL, the hardware design written in Verilog. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
Give them the same program, host commands and outside signals. Let the data vary freely.

<!-- two-copies -->

Pins can change on either clock edge, so check every half clock. The copies are in step if they write the same pins, even with different values.

Could the copies ever fall out of step? I used a solver, a maths tool that checks every possible case.

One matching clock didn’t give the solver enough to go on. It checked the first four clocks and proved that [four clocks in step](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) guarantee the next one matches. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md, criterion 2 (k = 4) and the k = 1 FAIL row; k = 2 also passed -->
Slide forward one clock. You have four matches again, so the argument repeats indefinitely.

How can one proof cover every qualifying program? At each clock the solver can choose any instruction that obeys the rule. It found no timing mismatch, even when engines competed for packet memory. So the result holds for every program that obeys the rule. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

What about the memories themselves? The proof excludes them and the multiply unit.

The [whole-chip proof covers](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) line decoders and the path that reads back the chip’s outputs. Only direct wires to matching inputs qualify. External circuits that echo outputs don’t.

It also leaves out the host link’s serial timing and layout delays.

Would the solver catch a fault? Agents introduced deliberate faults called controls. With the instruction rule removed, the solver [found a counterexample in 1.3 seconds](../formal/oblivious-chip-loop/results/counted-eb978e6d/controls.json). <!-- src: formal/oblivious-chip-loop/results/counted-eb978e6d/controls.json and ctl/rule_off.diff, control rule_off -->
The counted run caught **53 of 53 controls**. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

In a [separate test](../formal/rule-binding/RESULTS-2026-12-18.md), the software’s instruction check agreed with the proof’s rule on **all 65,536 instruction words**. That run caught **55 of 55 controls** of its own. <!-- src: formal/rule-binding/RESULTS-2026-12-18.md -->

The solver also [proved timing separately](ni-all2-results.md) for each qualifying shipped program, including [UART transmit](ni-all-results.md) and the SPI controller.

<ul class="rounds" role="table" aria-label="Timing questions: PIO-style timing compared with Chronium">
<li role="row"><span class="lab" role="rowheader">What can a tool check?</span> <b class="big" role="cell">Pin write times</b> <p role="cell">With PIO, <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">add up delays</a> along one path. Chronium’s assembler <a href="timing-table.md">lists each write tick</a> and flags what could shift it.</p></li>
<li role="row"><span class="lab" role="rowheader">What is proved on the RTL?</span> <b class="big" role="cell">Same write ticks</b> <p role="cell">For qualifying programs, a solver <a href="ni-all2-results.md">proves that changing only the data never moves a pin write</a>, however long they run.</p></li>
<li role="row"><span class="lab" role="rowheader">What holds for all programs?</span> <b class="big" role="cell">One proof</b> <p role="cell">Each PIO path needs its own count. <a href="../formal/oblivious-chip-loop/RESULTS-2026-12-18.md">One proof</a> covers every Chronium program whose branches and waits ignore the data.</p></li>
</ul>

<a id="named-protocols"></a>
<a id="the-nine-protocols-in-the-brief"></a>
<a id="a-scope-and-real-devices-10-december"></a>

## Measured on an FPGA board

Did real devices answer? An audio chip [returned its ID](../test/board/2026-12-10-lab/README.md) over I²C. <!-- src: docs/judges.md -->
A Mac recognised Chronium as a USB keyboard.

![A Mac text editor displays a chip drawn in text and a greeting typed by Chronium.](media/board/usb-keyboard-mac-textedit.png)

*Chronium [typed this drawing into a Mac](media/board/usb-keyboard-mac.mp4). The engine timed each USB reply.*

Real devices exchanged data over all nine competition protocols. <!-- src: docs/judges.md, docs/figures/data/nine-protocols.md -->
SPI, JTAG and CAN [passed after failures](lab-2026-12-14.md). **PS/2 remains a FAIL**, with one fault unexplained. <!-- src: docs/judges.md -->

![UART transmit passed, but receive failed at the highest rate. SPI, JTAG and CAN passed after failures. I²C, USB, Ethernet and SWD got replies. PS/2 failed its counted run.](figures/wu-nine-real.svg)
<!-- src: docs/figures/data/nine-protocols.md, docs/judges.md -->

*Each square marks a test start, including failures. A reply means the devices could talk.*

<a id="two-protocols-at-once"></a>

### Three protocols at once
<!-- src: docs/judges.md, test/board/2026-12-14-lab/swap3/README.md -->

While DMA fed UART and SPI from packet memory, I [reloaded the third engine 20 times](../test/board/2026-12-14-lab/swap3/README.md). I alternated between I²C and the WS2812 LED protocol. <!-- src: test/board/2026-12-14-lab/swap3/README.md, docs/judges.md -->
Another board timed every UART byte and SPI clock period. Each interval [stayed within 10 ns of its mean](../test/board/2026-12-14-lab/swap3/verdict.json), the checker’s resolution. <!-- src: test/board/2026-12-14-lab/swap3/verdict.json, docs/judges.md -->

### When the host fell behind

I fed earlier transmitters one word at a time. Only [21 of 37 decoded](lab-2026-12-14.md#round-7c). A wiring error caused seven failures. Others ran out of data mid-message. <!-- src: docs/lab-2026-12-14.md, stranger/ROUND6B-RESULTS.md -->

In the later replay, `send()` loaded whole messages into packet memory for DMA to deliver.

| Board replay | How `send()` fed the engines | Decoded |
|---|---|---|
| [Round 8](verification.md#later-rounds) | Packet RAM and DMA | 36 of 37 <!-- src: stranger/ROUND6B-RESULTS.md, docs/verification.md --> |

sigrok and the project’s decoder [agreed on every result](../stranger/ROUND6B-RESULTS.md).

<a id="hardware-and-area"></a>

## From the design to the layout

![The layout with metal layers lifted above the logic and memory blocks.](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*Lift the metal layers to see the memories beside the logic.*

The layout shows the factory where every gate and wire goes. The engines share 8 × 4 tiles with the memories, host interface and multiply unit. <!-- src: info.yaml, docs/isa.md -->
The four large blocks are static memories, or SRAMs. <!-- src: docs/verification.md -->
Together they [occupy 17.8% of the core](verification.md#records-behind-the-write-up). <!-- src: docs/verification.md, docs/site/sitenums.py -->

<a id="what-is-claimed-and-how-it-is-checked"></a>

The layout [passed Tiny Tapeout’s precheck](verification.md#records-behind-the-write-up) and standard timing checks at 66 MHz. <!-- src: docs/v5-layout-notes.md, docs/verification.md -->

Under my stricter constraints the layout [passed every setup check](signoff-extra.md) at 50 MHz. It fell short at 66 MHz. <!-- src: docs/signoff-extra.md -->

At 50 MHz under typical conditions, every test [with gate and wire delays](gl-slow66.md) passed. A separate check [proved the layout read back from the final file matches the RTL](layout-eq.md#evidence), excluding memory contents.

<a id="key-takeaways"></a>
<a id="what-the-checks-caught"></a>

## What broke, and how it was found

**The timing tool passed a program it should have flagged.** An input bit decided whether pins toggled. A review against the proof’s rule found the tool [read one instruction’s source from the wrong bits](timing-soundness-2026-12-16-oblivious-fix.md). The fix left every shipped program’s verdict unchanged. The [new tests reject that program](timing-soundness-2026-12-16-oblivious-fix.md#the-fix). <!-- src: docs/timing-soundness-2026-12-16-oblivious-fix.md, sw/tests/test_timing_sound.py -->

**A pin dipped when reset ended.** In a simulation of the layout’s gates, a pin driven high [briefly went low](verification.md#3-two-bugs-found-by-verification). The RTL had passed the same test. The final layout passed after the fix. <!-- src: docs/verification.md -->

**An LED pulse was too short.** sigrok [decoded the board’s LED signal](../test/board/2026-12-09-capture-ws2812/README.md). The datasheet showed the pulse stayed low for [less than the maker’s current minimum](spec-audit.md#ws2812b-led-data). A separate board [confirmed the corrected timings met those limits](../test/board/2026-12-14-lab/swap3/README.md) without an LED attached. <!-- src: docs/verification.md, docs/spec-audit.md, test/board/2026-12-14-lab/swap3/README.md -->

<a id="what-it-does-not-do"></a>

## Limits

**No chip has been made.** I used simulation and an FPGA with its own memories. I haven’t run the loader on the Tiny Tapeout demo board.

**Timing proof**

- The [whole-chip proof](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) covers digital pin timing when branches and waits ignore data. All 17 qualifying shipped programs meet that rule.
- It excludes layout delays, memories, the multiply unit and host SPI timing. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
- Host commands must be independent of data.
- Only direct wires from outputs to matching inputs qualify. External circuits that echo outputs don’t.
- Each program’s separate proof fixes the pin map and uses clock divider 0. <!-- src: docs/certify-results.md, docs/judges.md -->

**Tool limits**

- The timing tool is [tested, not proved](../formal/rule-binding/RESULTS-2026-12-18.md). The assembler can [accept programs outside the stricter instruction rule](verification.md#1-verification-matrix).
- Across the repository, single-engine proofs [succeeded for 67 of 77 accepted programs](certify-results.md). <!-- src: docs/certify-results.md -->
  The rest remain unresolved, with no known counterexample.

**Blind tests**

- Claude Opus agents set tasks and **judged their own transmitters**. GPT joined [later tests](verification.md#later-rounds), some on protocols Claude invented.
- Judging [started late](../stranger/ROUND5-DEVIATIONS.md), after the inputs became public. **Three passes needed reruns** after a test rig fault. <!-- src: stranger/ROUND5-RESULTS.md -->
- The checks [rejected 514 of 607](../stranger/ROUND5-CONTROLS-RESULTS.md) deliberately altered copies. Most of the 93 accepted stayed within limits or left judged behaviour unchanged. **Six were wrong and still passed.** <!-- src: stranger/ROUND5-CONTROLS-RESULTS.md -->
- **GPT’s 29 of 30** follows a ruling made before the draw. It lets the host turn a decoded number into a name. A [literal reading](../stranger/XVENDOR-RESULTS.md#the-reviewers-decisions-and-the-literal-reading) gives 24 of 30. <!-- src: stranger/XVENDOR-RESULTS.md, docs/judges.md -->
- Some programs in the [real-world protocol count](protocol-coverage.md#rules) needed **host help**.

**Board tests**

- CAN ran without transceivers. Ethernet used logic wires and USB missed electrical requirements.
- The host built CAN checksums, USB descriptors and Ethernet frames. <!-- src: docs/judges.md -->
- **UART receive failed** at the highest tested rate with [unexplained stray bytes](uart-rx-limits.md).
- The **PS/2 rerun** fixed the typing error. LED command failures remain unexplained. <!-- src: docs/lab-2026-12-14.md, docs/judges.md -->
- The replayed programs’ authors could read decoder code.
- I [ran five trials](../test/board/declarations/2026-12-14-swap3.md) before the counted engine swap. Agents fixed the checker and I revised the plan. <!-- src: docs/writeup.md, test/board/declarations/2026-12-14-swap3.md -->

**Layout checks**

- [Input hold slack is negative](signoff-extra.md#what-the-negative-input-hold-means). The chip could capture an input one clock early if it changes at a clock edge.
- The layout proof excludes memory contents.
- The simulator [reported timing violations](gl-slow66.md) only during reset and where external inputs first enter clocked logic.

[Full limits and rerun rules](verification.md#4-known-limits) · [Blind tests and judging records](verification.md#blind-tests-rounds-and-counts)

## Records

| Claim | Record |
|---|---|
| Blind transmitter test | [Procedure](../stranger/ROUND5-PREREG.md#procedure), [programming time](../stranger/ROUND5-EFFORT.md) |
| Pin timing proofs | [First run](ni-all-results.md), [follow-up plan](../formal/niall2/PRENOTE.md), [follow-up results](ni-all2-results.md) |
| Timing during the engine swap | [Amended plan](../test/board/declarations/2026-12-14-swap3.md), [measurements](../test/board/2026-12-14-lab/swap3/README.md) |

<a id="everything-the-competition-asks-for"></a>

## Where to find everything

| To find | Open |
|---|---|
| Competition requirements | [requirements and answers](asked-where.md) |
| Writing a program | [Instruction set](isa.md), [programming guide](programming.md) |
| Evidence and limits | [Checks](verification.md#1-verification-matrix), [layout proof excluding memory contents](layout-eq.md#evidence), [full limits](verification.md#4-known-limits) |
| Repeating a test | [Commands](#check-it-yourself), [verification](verification.md), [board self-test](../test/board/2026-12-15-bringup/README.md) |

## How I used AI

I set the goals, made design decisions, ran board tests and edited this write-up. AI agents wrote all the code. Claude Opus built most of the hardware, software, tests and proofs. Claude Fable reviewed claims and proposed designs. OpenAI’s GPT contributed to the RTL, timing, layout, proofs and much of this text. I’ve [listed their mistakes and the checks that caught them](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it).

## Check it yourself

Open the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1) and run these commands from the repository root. The tools are installed.

| Check | Run | You should see |
| --- | --- | --- |
| 1. UART | `(cd sw && python3 hello_uart.py)` | `Hi` <!-- src: docs/writeup.md --> |
| 2. Engine proof | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` <!-- src: docs/writeup.md, docs/verification.md --> |
| 3. Clock comparison | `./reproduce.sh --only cosim -j4` | Pins match, 1,000 runs × 20,000 clocks in [CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) <!-- src: docs/writeup.md, docs/site/sitenums.py --> |
| 4. Maple Bus decoder, earlier program | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` <!-- src: docs/writeup.md --> |
| 5. Decoders | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` <!-- src: docs/writeup.md --> |
| 6. UART timing | `(cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm)` | `not flagged (X = 7): data cannot move a pin write to another tick` <!-- src: docs/writeup.md, docs/verification.md --> |
