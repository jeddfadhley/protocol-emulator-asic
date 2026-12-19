<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a programmable protocol chip that keeps time

Chronium is a programmable protocol chip designed for fabrication on Tiny Tapeout. It learns a new protocol when you load a program into one of its three small processors.

On the [Why page](judges.md), a sender garbled 37 of 256 bytes because its data decided how long each bit took. Here we’ll write one whose data can’t. Then we’ll check it with a tool and see how the timing is proved. <!-- src: docs/site/uart-all-bytes.json -->

**If a program never branches or waits on its data, the data can’t change when it writes a pin.** A solver proved that, under [a few conditions](#limits). **17 of 48** shipped programs that drive pins qualify.

I gave the manual and tools to 68 AI agents who’d never seen Chronium. Each wrote a transmitter for a different decoder in sigrok, a toolkit for reading recorded signals. In simulation, **65 of 68** passed the blind test.

No chip has been made. I ran the device tests on an FPGA, a reprogrammable chip.

## What do people use today?

Most chips use a fixed circuit per protocol. It keeps time but can’t learn new protocols. Firmware can, but longer code paths can delay bits, as they did on that UART, a one-wire serial link.

![UART signals from the Python model. Above, branching on each bit shifts edges away from the dashed lines. Below, the shipped program keeps every edge on a line.](figures/wu-claim.svg)

*An edge is a rise or fall on the wire. In the upper example, written for comparison, a branch can delay an edge. Below, the program fixes the possible edge times.*

The Raspberry Pi Pico runs small programs that drive pins using programmable I/O, or PIO. Each program step takes a known number of clocks. You can write a UART with a single path on a Pico too. Chronium’s pin processor [grew out of that design](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) and keeps its instruction format. <!-- src: docs/isa.md Overview, docs/programming.md appendix -->

What if the device never replies? PIO waits indefinitely. The Pico’s main processor often handles missing replies and calculates checksums, values used to check messages. I wanted the pin program to handle both itself, and I wanted to prove the timing. <!-- src: docs/programming.md appendix, "PIO waits forever" -->

![Two cards. On a Raspberry Pi Pico the pin program sends the bits, and the processor often handles a checksum or a device that does not reply. On Chronium the pin program can handle all three, and its timing can be proved](figures/wu-pico.svg)

*Both send the same message. Each Chronium processor can calculate the checksum and stop waiting after a set time.*

You can buy a Pico today. I’m comparing only the pin program and how you check its timing.

[Why Chronium?](judges.md) · [Limits](#limits) · [Check it yourself](#check-it-yourself)

<a id="how-it-works"></a>

## What’s inside an engine?

I call each pin processor an **engine**. A host computer loads programs over SPI, a serial link, then starts the engines. Why keep the host off the chip? An on-chip processor would delay pin writes while handling interrupts or waiting for a shared bus.

The host sets the number of whole chip clocks per **tick**. <!-- src: docs/isa.md 2.1 -->
Each program step, or **instruction**, takes one tick, plus any delay in square brackets and any waiting. <!-- src: docs/isa.md 2.1 -->

- Registers **X and Y** usually serve as counters. <!-- src: docs/isa.md Overview -->
- An output **shift register** holds a word and hands it out one bit at a time. Another collects incoming bits. <!-- src: docs/programming.md, The model in one paragraph -->
- A **FIFO** queues up to four words between host and engine, first in, first out. <!-- src: docs/programming.md, "The TX FIFO holds 4 words" -->

We’ll use four [instructions borrowed from PIO](isa.md#overview).

| Instruction | What it does | Ticks |
|---|---|---|
| `pull` | Moves the next word from the FIFO into the shift register | 1, plus any wait for a word |
| `out pins, 1` | Puts the shift register’s next bit on a pin | 1 |
| `set pins, 0` | Writes a fixed value to a pin, and `set x, 7` loads a counter | 1 |
| `jmp x--, label` | Jumps if X isn’t zero, then counts X down | 1 |
<!-- src: docs/programming.md Instructions, docs/isa.md 2.1 -->

<!-- engine-model -->

![The host loads each engine’s program over SPI. Each engine has a checksum unit and a line decoder. All share the pins, packet memory and a multiply unit.](figures/v5-block-diagram.svg)

*Direct memory access, or DMA, feeds messages from packet memory so the engine needn’t wait for the host between bytes.*

## At a glance

<ul class="rounds nine" role="table" aria-label="Chronium at a glance">
<li role="row"><span class="lab" role="rowheader">Engines</span> <b class="big" role="cell">Three</b><!-- src: docs/isa.md, docs/site/sitenums.py --> <p role="cell">Each small processor <a href="isa.md#overview">runs its own program</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Protocol pins</span> <b class="big" role="cell">20 pins</b><!-- src: docs/fpga.md, info.yaml --> <p role="cell"><a href="info.md#pins">Eight bidirectional · seven outputs · five inputs</a></p><!-- src: docs/fpga.md, info.yaml --></li>
<li role="row"><span class="lab" role="rowheader">Program memory per engine</span> <b class="big" role="cell">512 instructions</b><!-- src: docs/isa.md, docs/new-protocols.md --> <p role="cell">Each engine <a href="isa.md#overview">fetches its own instructions</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Chip clock</span> <b class="big" role="cell">50 MHz</b><!-- src: info.yaml, docs/signoff-extra.md --> <p role="cell">Every <a href="signoff-extra.md">setup check passes</a> at this speed.</p></li>
<li role="row"><span class="lab" role="rowheader">SPI write · simulation</span> <b class="big" role="cell">25 MHz</b><!-- src: docs/new-protocols.md, sw/programs/spi_fast.pasm --> <p role="cell">The <a href="../sw/programs/spi_fast.pasm">fast transmitter</a> reads from packet memory, and on the FPGA the controller <a href="lab-2026-12-14.md#spi">passed at a 3.125 MHz setting</a>.</p><!-- src: docs/lab-2026-12-14.md --></li>
<li role="row"><span class="lab" role="rowheader">Ethernet · FPGA</span> <b class="big" role="cell">10 Mbit/s</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">A network stack <a href="../test/board/2026-12-10-lab/README.md">answered pings</a> from the board.</p></li>
<li role="row"><span class="lab" role="rowheader">UART transmit · FPGA</span> <b class="big" role="cell">1,562,500 Bd</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">An external receiver <a href="../test/board/2026-12-09-xiao-uart-hw-forward/README.md">got every byte intact</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Wait timeouts</b> <p role="cell">An engine can <a href="isa.md#22-wait-timeouts-trap">handle a missing reply</a> itself.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">CRC + decoder</b> <p role="cell">Each engine has a <a href="isa.md#23-crc-unit">CRC checksum unit</a> and a <a href="isa.md#26-receive-line-decoding">line decoder</a> to recover bits.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Half-clock edges</b><!-- src: docs/programming.md --> <p role="cell">A program can <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">change a pin on the falling clock edge</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Packet RAM + DMA</b> <p role="cell">Direct memory access <a href="isa.md#3a-packet-ram-and-dma">moves messages</a> between shared memory and the engines.</p></li>
<li role="row"><span class="lab" role="rowheader">Tiny Tapeout</span> <b class="big" role="cell">8 × 4 tiles</b><!-- src: info.yaml, docs/site/sitenums.py --> <p role="cell">Logic and memory <a href="v5-layout-notes.md#lock-layout-sign-off">occupy 61.4% of the core</a>.</p><!-- src: docs/v5-layout-notes.md --></li>
</ul>

<a id="counting-out-a-byte"></a>

## Write your first program, tick by tick

The sender on the Why page kept two checklists, one for a 0 and one for a 1. Keeping them the same length was the whole problem. Ours has one list for every bit:

- Put the next bit on the wire, whatever it is. That takes one tick.
- Count it, wait, and go round again. That takes seven.

<!-- one-list -->

Here’s the same idea as code, in the shipped [UART transmitter](../sw/programs/uart_tx.pasm). The two lines after `bitloop` are our list. A start bit goes before the data and a stop bit after it, each eight ticks long. <!-- src: sw/programs/uart_tx.pasm -->

The wire starts high. The host sets `X` to seven once, and the program resets it after each byte.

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

At tick 0, `pull` fetches the byte. For the start bit, `set` drives the wire low. That’s one tick for `set` and seven for its delay. <!-- src: docs/programming.md -->

Why start `X` at seven? We send a bit before testing `X`, so seven jumps back give us eight data bits.

Where are the stop bit’s eight ticks? Driving the wire high takes six including the delay. Resetting `X` takes one. `.wrap` takes no time. It returns us to `pull` for the last tick. If the next byte is late, the wire stays high.

<!-- tick-stepper -->

Add one to the host’s clock divider setting to get chip clocks per tick. <!-- src: docs/programming.md, Worked example -->
What setting gives us about 115,200 baud? With a 50 MHz clock, divide 50,000,000 by `8 × 115,200` and subtract one. Round 53.25 to 53. Each bit lasts 432 clocks. That’s 0.47% fast, within a UART receiver’s tolerance. <!-- src: docs/programming.md, Worked example -->

Count from `pull` at tick 0 with a byte ready. When does the stop bit start?

<details><summary>Answer</summary>

The start bit begins at tick 1. Data starts at tick 9. Eight data bits take 64 ticks. That puts the stop bit at tick 73. <!-- src: output of python3 -m pemu.asm --timing programs/uart_tx.pasm -->

</details>

Change the byte in the [UART playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html). Which edges disappear?

### Debugging a program

The [X-ray explorer](https://jeddfadhley.github.io/protocol-emulator-asic/xray-explorer/index.html) shows when the receiver looks at each bit. <!-- src: docs/xray-explorer/index.html -->

With [four instructions](../sw/programs/edge_stamp.pasm), a spare engine records the tick of each edge [for PulseView](verification-details.md#opening-a-run-in-pulseview-swpemuexport_pulseviewpy), sigrok’s signal viewer. <!-- src: sw/programs/edge_stamp.pasm, docs/verification-details.md -->

<a id="can-it-run-protocols-nobody-wrote-for-it"></a>

## Can it learn a new protocol?

You’ve now seen a program. Could someone who’d never met the chip write a harder one? One AI agent got Maple Bus, the link between a Sega Dreamcast and its controllers. Each message ends with a checksum made by combining bytes with XOR. XOR sets a bit wherever two bytes differ. Chronium has no XOR instruction. How would you do it?

The agent [used the chip’s CRC checksum unit](../stranger/maple_bus-r5/handin.py). <!-- src: stranger/maple_bus-r5/handin.py, stranger/maple_bus-r5/NOTES.md -->
The manual lists only standard checksums. The agent [worked the rest out](../stranger/maple_bus-r5/NOTES.md). <!-- src: stranger/maple_bus-r5/NOTES.md, "isa.md §2.3 ... I worked it out" -->

Picture the checksum register shifting left. The unit XORs the bit that falls off the top with the incoming bit. A setting called the polynomial tells it where to feed the result back. <!-- src: docs/isa.md 2.3 -->
With x⁸ + 1 the result goes back only at the bottom. After eight shifts, each old bit is back in place, XORed with its partner in the new byte.

Try the first two bytes of a real message. Start at `00`. Feed in `01` and the register holds `01`. Feed in `3F` and it holds `3E`, the result of `01` XOR `3F`. Six more bytes give the checksum `EF`. <!-- src: docs/site/maple-frame.json (bytes 01 3F 2C 51 23 7B F1 05, checksum EF); the running values are my arithmetic -->

<!-- maple-sum -->

sigrok’s decoder [read back the message with the correct checksum](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt).

The [Maple Bus preset](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple) uses an earlier agent’s transmitter with the same trick. <!-- src: docs/playground/presets.js, stranger/maple_bus/maple_tx.pasm -->
Change the last byte from `05` to `04`. What happens to `EF`? Press Run to see `EE`.

### What the agents could see

I used all 68 raw signal decoders in sigrok to avoid picking easy ones. In Round 5 each agent [got an assignment](../stranger/ROUND5-PREREG.md#procedure) and could test on the Python model. I withheld project history, example programs and decoder source code. <!-- src: stranger/ROUND5-PREREG.md, stranger/ROUND5-EFFORT.md -->

Once all 68 submissions were in, a public draw [set the test messages](../stranger/ROUND5-PREREG.md#seed). Each transmitter had to meet timing limits and run unchanged on the RTL without host help. <!-- src: stranger/ROUND5-RESULTS.md -->
Only [first submissions](../stranger/ROUND5-RESULTS.md) counted, and sigrok had to recover the message. <!-- src: stranger/ROUND5-RESULTS.md, docs/judges.md -->

![One blind test, left to right: a fresh AI agent with the manual and programming tools writes a transmitter program. The program runs on the Python model, 68 of 68 decoded in Round 5, on the RTL, 66 of 68 in Round 5, and on an FPGA board, 36 of 37 in Round 8. sigrok's decoder must recover the message. Notes below: 65 of 68 pass every judge in Round 5. In Round 8 packet RAM and DMA carried send(); over USB the same 37 gave 19 in Round 6, 21 in Round 7c and 27 in Round 7d](figures/wu-blind-flow-r5.svg)
*sigrok decoded all 68 transmissions on the Python model. It decoded 66 on the RTL. One needed host help, leaving 65. On the board, sigrok decoded 36 of 37 earlier transmitters fed from on-chip memory.*

<!-- round5-grid -->

*Each tile represents a decoder. Green means a pass. Pink crosses mark both RTL failures. The orange plus marks host help. The failing `spi` was a blind submission. The project ships a different SPI program.*

I published my predictions before each test.

| Blind test | What the agents wrote | Passed | Predicted |
|---|---|---|---|
| [Transmitter test](../stranger/ROUND5-RESULTS.md) | Transmitters for all 68 sigrok decoders | 65 of 68 | 50 |
| [Receive test](../stranger/RECEIVE-RESULTS.md) | Receivers for 8 randomly chosen decoders | 8 of 8 | 3 |
| [GPT, a different AI family](../stranger/XVENDOR-RESULTS.md) | Receivers for 30 decoders | 29 of 30 | 17 |
| [Invented protocols](../stranger/INVENTED-RESULTS.md) | Programs for protocols invented for the test | Claude 27 of 30, GPT 23 of 30 | 21 and 19 |

<a id="not-only-protocols"></a>

Programs for 64 distinct real-world protocols [passed the RTL tests](protocol-coverage.md#rules). The project’s programs covered 27 and blind submissions added the rest. [Later tests](verification.md#later-rounds) included receivers. <!-- src: docs/protocol-coverage.md -->

### Protocols nobody had published

Could the agents have remembered the protocols? After the design froze, Claude sessions that had never seen Chronium [invented new ones](../stranger/INVENTED-PREREG.md). <!-- src: stranger/INVENTED-PREREG.md, stranger/INVENTED-RESULTS.md -->
A public draw picked 30. Claude and GPT agents each tried every protocol using the manual. [Claude passed 27 of 30 and GPT passed 23 of 30](../stranger/INVENTED-RESULTS.md). The other ten attempts passed only with lookup tables built by the host. <!-- src: stranger/INVENTED-RESULTS.md -->

### Protocols written after the hardware froze

I froze an early design and the project’s agents [wrote five protocols](new-protocols.md#five-protocols-after-the-first-freeze), from 1-Wire to a CAN transmitter. We built the test devices too, so this test wasn’t blind. Four fitted. [A full CAN receiver needed arithmetic](new-protocols.md#what-we-learned-protocol-by-protocol) the engines lacked. That [led to hardware changes](new-protocols.md#history), and the final design receives CAN. <!-- src: docs/new-protocols.md -->

After the final RTL freeze, [five more programs](new-protocols.md#spi-modes-1-to-3-and-an-i2c-target) added the other three SPI controller modes, an SPI device and an I²C target. In gate simulations of the final layout, all five [matched the model clock for clock](../test/gl-added/RESULTS.md). The timing tool flags two that follow an external clock. <!-- src: docs/new-protocols.md, test/gl-added/RESULTS.md -->

<a id="does-it-keep-time"></a>

## The rule, and the tool that checks it

Back to our UART sender. What keeps its edges in place? One rule: **no branch or wait may depend on the data.** Our jump tests only `X`.

Doesn’t `pull` wait for data? It waits for a byte to arrive. The byte’s value makes no difference.

You needn’t count by hand. The assembler, which turns programs into machine code, has a timing tool that lists the tick of every pin write. Find the stop bit below.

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

The last line is the verdict, “not flagged”. Now give the tool the faulty sender from the Why page. It points at the line that asks whether the bit is a 0:

```
; DATA CAN MOVE A PIN WRITE OR AN EVENT:
;   line 12 `jmp !y, zero` decides on Y: one copy writes nothing, the other SET pins (value) on the same tick
```
<!-- src: output of (cd sw && python3 -m pemu.asm --timing ../docs/site/scrolly_branchy.pasm), last two lines, 19 Dec -->

How does it know? The bit was just loaded into `Y`, so the data decides that jump. The tool imagines two copies of the program sending different bits and compares them tick by tick.

On the Why page we fixed that sender by changing a 5 to a 4, then broke it by adding a line. The tool agrees:

| The sender | What the tool says | Bytes misread |
|---|---|---|
| As first written | Flagged at line 12 | 37 of 256 |
| With the 5 changed to a 4 | Not flagged | None |
| With one more line added | Flagged at line 12 | 37 of 256 |
<!-- src: the timing tool on scrolly_branchy.pasm, on it with [4] -> [3] on the 1 path, and on that plus `mov x, x`; docs/site/uart-all-bytes.json, docs/site/how/uart-extra.json -->

So you can balance two paths by hand, and the tool will check your counting. The tool is tested, not proved. The proof below is about the chip, and covers only programs that never branch on their data.

A flag isn’t always a fault. In the [tone program](../sw/programs/tone.pasm) the data sets each note’s length, so it should move the edges.

You can [check which 17 of the 48 programs qualify](ni-all2-results.md). <!-- src: docs/timing-table.md, docs/ni-all2-results.md, docs/site/sitenums.py -->
Here’s why it [flags some competition protocols](timing-table.md). <!-- src: docs/timing-table.md -->

| Why the tool flags it | Examples |
|---|---|
| The protocol makes timing depend on data | USB’s bit stuffing changes the packet length. A CAN transmitter stops driving when it loses arbitration. |
| The host’s word sets a length or a count | Ethernet’s frame length, JTAG’s cycle count, SWD’s bit count and direction |
| The program waits on the bus | I²C waits for the clock line, so the bus’s rise time can move later edges. |
<!-- src: docs/verification.md, "Pin timing is fixed by the program", table of flagged required protocols -->

## How the proof works

Picture two copies of the Verilog hardware design, called the RTL. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
Run the same program on both, with identical host commands and outside signals. Give each copy any data you like.

<!-- two-copies -->

Pins can change on either edge of the clock, so check every half clock. Note which pins each copy writes. If the notes match, the copies are in step, even when the values differ.

I used a solver, a maths tool that checks all possible cases. Could the copies ever fall out of step?

One matching clock didn’t give the solver enough to go on. Given [four clocks in step](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md), the solver proved the next one matches. It also checked the first four. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md, criterion 2 (k = 4) and the k = 1 FAIL row; k = 2 also passed -->
Slide that window forward one clock. We have four matching clocks again, so we can repeat the argument indefinitely.

So far that’s one program. To cover them all, the solver doesn’t run a program from a file. On each clock it may pick any instruction that obeys the rule, and it looks for a way to break the timing. It found none, even with engines competing for packet memory. So the result holds for every program that obeys the rule. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
The [whole-chip proof covers](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) line decoders and the path that reads back the chip’s outputs.

The proof leaves out the multiply unit, the memories, the host link’s serial timing and outside circuits that echo an output. It says nothing about delays in the layout.

Could it pass for the wrong reason? The agents tested this with deliberate faults called controls. When they dropped the instruction rule, the solver [found a counterexample in 1.3 seconds](../formal/oblivious-chip-loop/results/counted-eb978e6d/controls.json). <!-- src: formal/oblivious-chip-loop/results/counted-eb978e6d/controls.json and ctl/rule_off.diff, control rule_off -->
The counted run caught **53 of 53 controls**. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

A [separate test compares](../formal/rule-binding/RESULTS-2026-12-18.md) the software’s instruction check with the proof’s rule. They agree on **all 65,536 instruction words**. That run caught **55 of 55 controls** of its own. <!-- src: formal/rule-binding/RESULTS-2026-12-18.md -->

The solver [proved the timing result separately](ni-all2-results.md) for each qualifying shipped program, including [UART transmit](ni-all-results.md) and the SPI controller.

<ul class="rounds" role="table" aria-label="Timing questions: PIO-style timing compared with Chronium">
<li role="row"><span class="lab" role="rowheader">What can a tool check?</span> <b class="big" role="cell">Pin write times</b> <p role="cell">With PIO, <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">add up delays</a> along one path. Chronium’s assembler <a href="timing-table.md">lists each write tick</a> and flags what could shift it.</p></li>
<li role="row"><span class="lab" role="rowheader">What is proved on the RTL?</span> <b class="big" role="cell">Same write ticks</b> <p role="cell">Counting cycles assumes the hardware follows the schedule. For a qualifying program, a solver <a href="ni-all2-results.md">proves the pin schedule holds</a> for any data and any run length.</p></li>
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
Then `send()` loaded whole messages into packet memory for DMA to deliver.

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
Setup checks ask whether data arrives early enough before a clock edge. Under my stricter constraints the layout [passed every setup check](signoff-extra.md) at 50 MHz. It fell short at 66 MHz. <!-- src: docs/signoff-extra.md -->
At 50 MHz under typical conditions, every test [with gate and wire delays](gl-slow66.md) passed. A separate check [proved the layout read back from the final file matches the RTL](layout-eq.md#evidence).

<a id="key-takeaways"></a>
<a id="what-the-checks-caught"></a>

## What broke, and how it was found

**The timing tool passed a program it should have flagged.** An input bit decided whether pins toggled. A review against the proof’s rule found the tool [read one instruction’s source from the wrong bits](timing-soundness-2026-12-16-oblivious-fix.md). The fix left every shipped program’s verdict unchanged. The [new tests reject that program](timing-soundness-2026-12-16-oblivious-fix.md#the-fix). <!-- src: docs/timing-soundness-2026-12-16-oblivious-fix.md, sw/tests/test_timing_sound.py -->

**A pin dipped when reset ended.** In a simulation of the layout’s gates, a pin driven high [briefly went low](verification.md#3-two-bugs-found-by-verification). The RTL had passed the same test. The final layout passed after the fix. <!-- src: docs/verification.md -->

**An LED pulse was too short.** sigrok [decoded the board’s LED signal](../test/board/2026-12-09-capture-ws2812/README.md). The datasheet showed the pulse stayed low for [less than the maker’s current minimum](spec-audit.md#ws2812b-led-data). A separate board [confirmed the corrected timings met those limits](../test/board/2026-12-14-lab/swap3/README.md) without an LED attached. <!-- src: docs/verification.md, docs/spec-audit.md, test/board/2026-12-14-lab/swap3/README.md -->

<a id="what-it-does-not-do"></a>

## Limits

- **No silicon.** I used simulation and an FPGA with its own memories. I haven’t run the loader on the Tiny Tapeout demo board.
- **Timing proof.** The [whole-chip proof](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) covers digital pin timing under the instruction rule, including all 17 qualifying shipped programs. It excludes layout delays, memories, the multiply unit and host SPI timing. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
  Host commands must be independent of data. Only direct wires from outputs to matching inputs qualify. External circuits that echo outputs don’t. Each program’s separate proof fixes the pin map and uses clock divider 0. <!-- src: docs/certify-results.md, docs/judges.md -->
- **Tool limits.** The program check [has tests but no proof](../formal/rule-binding/RESULTS-2026-12-18.md). The assembler can [accept programs outside the stricter instruction rule](verification.md#1-verification-matrix). Across the repository, single-engine proofs [succeeded for 67 of 77 accepted programs](certify-results.md). <!-- src: docs/certify-results.md -->
  The rest remain unresolved. Nobody found a counterexample.
- **Blind tests.** Claude Opus agents set tasks and judged their own transmitters. GPT joined in [later tests](verification.md#later-rounds), some on protocols Claude invented. Judging [started late](../stranger/ROUND5-DEVIATIONS.md), after the inputs became public. Three passes needed reruns after a test rig fault. <!-- src: stranger/ROUND5-RESULTS.md -->
  The checks [rejected 514 of 607](../stranger/ROUND5-CONTROLS-RESULTS.md) deliberately altered copies. Most of the 93 accepted stayed within limits or left judged behaviour unchanged. Six were wrong and still passed. <!-- src: stranger/ROUND5-CONTROLS-RESULTS.md -->
  GPT’s 29 of 30 follows a ruling made before the draw. It lets the host turn a decoded number into a name. A [literal reading](../stranger/XVENDOR-RESULTS.md#the-reviewers-decisions-and-the-literal-reading) gives 24 of 30. <!-- src: stranger/XVENDOR-RESULTS.md, docs/judges.md -->
  Some programs in the [real-world protocol count](protocol-coverage.md#rules) needed host help.
- **Board tests.** CAN ran without transceivers. Ethernet used logic wires. USB missed electrical requirements. The host built CAN checksums, USB descriptors and Ethernet frames. <!-- src: docs/judges.md -->
  UART receive failed at the highest tested rate with [unexplained stray bytes](uart-rx-limits.md). The PS/2 rerun fixed the typing error but left LED command failures unexplained. <!-- src: docs/lab-2026-12-14.md, docs/judges.md -->
  The replayed programs’ authors could read decoder code. I [ran five trials](../test/board/declarations/2026-12-14-swap3.md) before the counted engine swap. Agents fixed the checker and I revised the plan. <!-- src: docs/writeup.md, test/board/declarations/2026-12-14-swap3.md -->
- **Layout checks.** [Input hold slack is negative](signoff-extra.md#what-the-negative-input-hold-means). The chip could capture an input one clock early if it changes at a clock edge. The layout proof excludes memory contents. The simulator [reported timing violations](gl-slow66.md) only during reset and where external inputs first enter clocked logic.

[Full limits and rerun rules](verification.md#4-known-limits) · [Blind tests and judging records](verification.md#blind-tests-rounds-and-counts)

## Records

| Claim | Record |
|---|---|
| Blind programs work | [Procedure](../stranger/ROUND5-PREREG.md#procedure), [programming time](../stranger/ROUND5-EFFORT.md) |
| Programs keep time | [First run](ni-all-results.md), [follow-up plan](../formal/niall2/PRENOTE.md), [follow-up results](ni-all2-results.md) |
| Swapping programs preserves timing | [Amended plan](../test/board/declarations/2026-12-14-swap3.md), [measurements](../test/board/2026-12-14-lab/swap3/README.md) |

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