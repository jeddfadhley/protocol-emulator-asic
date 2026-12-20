<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a programmable protocol chip that keeps time

Chronium is a chip you teach. It has three small processors that drive pins, and each runs its own program. To teach it a new protocol, you load a new program. It’s designed for fabrication on Tiny Tapeout.

I gave the manual and tools to 68 AI agents who’d never seen it. Each wrote a transmitter for a different decoder in sigrok, a toolkit for reading recorded signals. In simulation, **65 of 68** passed the blind test. <!-- src: stranger/ROUND5-RESULTS.md -->

Then I tried protocols invented after the design froze, which no agent could remember. Claude agents [passed 27 of 30](#protocols-nobody-had-published), and GPT agents passed 23. <!-- src: stranger/INVENTED-RESULTS.md -->

A new program also has to keep time. **In any program, every instruction takes exactly the time written beside it, plus any waiting.** A solver [proved that for one engine](verification.md#pin-timing-is-fixed-by-the-program). **And if a program never branches or waits on its data, the data can’t change when it writes a pin.** That’s proved under [a few conditions](#what-it-leaves-out). **17 of 48** shipped programs that drive pins follow that rule. Nearly all the others need the data to set their timing. <!-- src: docs/timing-table.md, every flagged program branches or waits on data; ws2812_bridge is the one that needn’t -->

No chip has been made. I ran the device tests on an FPGA, a reprogrammable chip.

## What do people use today?

Most chips use a fixed circuit per protocol. It keeps time but can’t learn a new one. Firmware, the code a processor runs, can. But a longer path can delay a bit, as on this UART link.

![UART signals in the Python model. Above, some edges miss the dashed lines. Below, every edge falls on a line.](figures/wu-claim.svg)

*An edge is a rise or fall on the wire.*

The Raspberry Pi Pico’s programmable I/O (PIO) runs small programs to drive pins. Each step takes a known number of clocks. A Pico can send a UART with one path too. Chronium’s pin processor [grew out of PIO](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) and keeps its instruction format. <!-- src: docs/isa.md Overview, docs/programming.md appendix -->

What if a device never replies? On a Pico, the main processor often handles that, and works out checksums. I wanted the pin program to do both. <!-- src: docs/programming.md appendix, "PIO waits forever" -->

![On both chips the pin program sends the bits. On the Pico the processor often handles checksums and missing replies. On Chronium the pin program can do both.](figures/wu-pico.svg)

*Both can send the same message.*

<a id="how-it-works"></a>

## What’s inside an engine?

I call each pin processor an **engine**. A host computer loads programs over SPI, a serial link, then starts the engines.

Why not let the host drive the pins? Its software can pause for other work. An engine only runs its pin program. <!-- src: docs/programming.md, The model in one paragraph -->

The host sets how many chip clocks make one **tick**. <!-- src: docs/isa.md 2.1 -->
Each program step, or **instruction**, takes one tick plus any wait and any delay in square brackets. <!-- src: docs/isa.md 2.1 -->

How does the engine know when it’s sent a byte? It counts bits. **X and Y** are small stores called registers. I’ll count in **X**. <!-- src: docs/isa.md Overview -->

While **X** counts, the output **shift register** feeds the pin one bit at a time. It holds a group of bits called a word. Another, the input shift register `isr`, collects incoming bits. <!-- src: docs/programming.md, The model in one paragraph; docs/isa.md Overview -->

Where does the next word wait? The host queues up to four words in a **FIFO**: first in, first out. <!-- src: docs/programming.md, "The TX FIFO holds 4 words" -->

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

<a id="counting-out-a-byte"></a>

## Write your first program, tick by tick

The sender on the Why page kept two checklists, one for a 0 and one for a 1. This one uses the same list for every bit.

- Write the next bit to the pin. That takes one tick.
- Count it and wait before repeating. That takes seven ticks.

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

Why start `X` at seven? The program sends a bit before testing `X`, so seven jumps give eight bits.

Where are the stop bit’s eight ticks? Driving the wire high takes six including the delay. Resetting `X` takes one. `.wrap` returns instantly to `pull` for the last tick. If the next byte is late, the wire stays high.

<!-- tick-stepper -->

Add one to the host’s clock divider setting to get chip clocks per tick. <!-- src: docs/programming.md, Worked example -->
What setting gives about 115,200 baud? With a 50 MHz clock, divide 50,000,000 by `8 × 115,200` and subtract one. Round 53.25 to 53. Each bit lasts 432 clocks. That’s 0.47% fast, within a UART receiver’s tolerance. <!-- src: docs/programming.md, Worked example -->

Try it in the [UART playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html).

### Debugging, and signals you don’t know

The same engines can listen. One [short program](new-protocols.md#record-and-replay-protocols-nobody-wrote) records when each edge of an unknown signal arrives, and another plays it back. In simulation, every interval came back exact to the clock. <!-- src: docs/new-protocols.md, Record and replay -->

The [X-ray explorer](https://jeddfadhley.github.io/protocol-emulator-asic/xray-explorer/index.html) shows when a receiver looks at each bit. <!-- src: docs/xray-explorer/index.html -->

A spare engine can [log each edge](../sw/programs/edge_stamp.pasm) [for PulseView](verification-details.md#opening-a-run-in-pulseview-swpemuexport_pulseviewpy), sigrok’s signal viewer. <!-- src: sw/programs/edge_stamp.pasm, docs/verification-details.md -->

### When nothing answers

A DHT22 temperature sensor should answer by pulling the wire low. What if it’s unplugged? [Chronium’s program](../sw/programs/dht22.pasm) says where to go: <!-- src: sw/programs/dht22.pasm -->

```
.trap start             ; on a timeout
wait 0 pin 0 timeout    ; wait for low
```

If the time runs out, the [engine jumps back to `start`](isa.md#22-wait-timeouts-trap) by itself. PIO’s `wait` has no time limit. <!-- src: docs/isa.md 2.2, docs/programming.md appendix, "PIO waits forever" -->

<a id="can-it-run-protocols-nobody-wrote-for-it"></a>

## Can it learn a new protocol?

### Protocols nobody had published

Claude sessions that had never seen Chronium [invented new protocols](../stranger/INVENTED-PREREG.md) after the design froze. A public draw picked 30. <!-- src: stranger/INVENTED-PREREG.md, stranger/INVENTED-RESULTS.md -->

One was [TURNSTILE](../stranger/inv/f04b/SPEC.md), the dial on the Why page. Two wires step the dial forward for a 1 and back for a 0. Three 0s in a row add a step forward. Chronium has no dial instruction. What would you do?

[Claude’s program](../stranger/f04b-inv-claude/turnstile_tx.pasm) holds the dial in `isr`, as `0011` repeated. Its last two bits are the wires. `in isr, 1` takes a bit off one end of `isr` and puts it back at the other, so the pattern just turns. One place steps the dial back. Three step it forward. <!-- src: stranger/f04b-inv-claude/turnstile_tx.pasm header and NOTES.md, "How the wire state is held" (IN_RIGHT, rotate 1 = back, 3 = forward, 4 = no change); docs/isa.md 2.4 and Sources (IN takes the low n bits of ISR); docs/isa.md 2.5 -->

<!-- dial -->

```
out x, 1       ; next bit
in isr, 1      ; turn one place: back
skip !xodd     ; if it’s a 0, skip
in isr, 2      ; a 1: two more, so forward
mov pins, isr  ; write both wires
```

`skip` cancels the next line if its test passes. Here `!xodd` tests whether the bit is a 0. A skipped line [still takes its tick](isa.md#25-conditions-skip-wake-and-add), so either bit takes five. <!-- src: docs/isa.md 2.5; docs/site/how/make_dial.py -->

### A checksum it has no instruction for

One agent got Maple Bus, the link between a Sega Dreamcast and its controllers. Each message ends with a checksum made by combining bytes with XOR. XOR sets a bit wherever two bytes differ.

Chronium has no XOR instruction. What would you use?

The agent [used the chip’s CRC checksum unit](../stranger/maple_bus-r5/handin.py). <!-- src: stranger/maple_bus-r5/handin.py, stranger/maple_bus-r5/NOTES.md -->
The manual lists only standard checksums, so it [worked out the setting](../stranger/maple_bus-r5/NOTES.md). <!-- src: stranger/maple_bus-r5/NOTES.md, "isa.md §2.3 ... I worked it out" -->

The unit shifts its register left. It XORs the bit that falls off the top with the incoming bit, and a setting called the polynomial says where the result goes back in. <!-- src: docs/isa.md 2.3 -->
With x⁸ + 1 it goes back only at the bottom. After eight shifts, every old bit has been XORed with its partner in the new byte.

An [earlier agent](../stranger/maple_bus/maple_tx.pasm) used the same trick. Try its message below. <!-- src: docs/site/maple-frame.json -->

<!-- maple-sum -->

sigrok [read back the message with the correct checksum](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt).

Try it in the [playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple). <!-- src: docs/playground/presets.js, stranger/maple_bus/maple_tx.pasm -->

### What the agents could see

I used all 68 raw signal decoders in sigrok. In Round 5, each agent got the manual and a [one-page task sheet](../stranger/ROUND5-PREREG.md#procedure) describing its signal. It could test on the Python model. I withheld project history, example programs and decoder source code. <!-- src: stranger/ROUND5-PREREG.md, stranger/ROUND5-EFFORT.md -->

After the last submission, a public draw [set the messages](../stranger/ROUND5-PREREG.md#seed). Each transmitter had to meet its protocol’s timing limits, which the decoders don’t check, and run unchanged on the simulated hardware design (RTL). <!-- src: stranger/ROUND5-RESULTS.md -->
Only [first submissions](../stranger/ROUND5-RESULTS.md) counted. <!-- src: stranger/ROUND5-RESULTS.md, docs/judges.md -->

**65 of 68** passed. [See all 68](judges.md#that-was-one-program-here-are-68-more). <!-- src: stranger/ROUND5-RESULTS.md -->

I published each prediction before the test.

| Blind test | What the agents wrote | Passed | Predicted |
|---|---|---|---|
| [Transmitter test](../stranger/ROUND5-RESULTS.md) | Transmitters for all 68 sigrok decoders | 65 of 68 | 50 |
| [Receive test](../stranger/RECEIVE-RESULTS.md) | Receivers for 8 randomly chosen decoders | 8 of 8 | 3 |
| [GPT, a different AI family](../stranger/XVENDOR-RESULTS.md) | Receivers for 30 decoders | 29 of 30 | 17 |
| [Invented protocols](../stranger/INVENTED-RESULTS.md) | Programs for new protocols | Claude 27 of 30, GPT 23 of 30 | Claude 21, GPT 19 |

For the last row, 60 of 60 programs also [passed on the final layout’s simulated gates](../stranger/INVENTED-GATELEVEL-RESULTS.md), without wire delays. Ten had host help. <!-- src: stranger/INVENTED-GATELEVEL-RESULTS.md -->

### Which number is which

<a id="not-only-protocols"></a>

<ul class="rounds nine" role="table" aria-label="Which number is which">
<li role="row"><span class="lab" role="rowheader">sigrok’s decoders</span> <b class="big" role="cell">68</b> <p role="cell">Each got one blind transmitter. 65 of 68 passed.</p></li>
<li role="row"><span class="lab" role="rowheader">Real-world protocols</span> <b class="big" role="cell">64</b> <p role="cell">At least one program for each, mine or an agent’s, <a href="protocol-coverage.md#rules">passed on the simulated hardware</a>.</p><!-- src: docs/protocol-coverage.md, Totals and Rules --></li>
<li role="row"><span class="lab" role="rowheader">My programs that drive pins</span> <b class="big" role="cell">48</b> <p role="cell">Of 72 programs covering 27 protocols. 17 have <a href="ni-all2-results.md">proved timing</a>.</p><!-- src: docs/timing-table.md --></li>
</ul>

<a id="the-chips-job"></a>

### What’s the chip’s job?

A host always loads the program and picks the message. **Host help** means it also did protocol work, such as a checksum. Here’s the split for my own programs. <!-- src: stranger/ROUND5-PREREG.md, stranger/INVENTED-PREREG.md -->

<!-- split -->

### What it couldn’t do

On sigrok’s decoders:

- **The SPI and Wiegand programs failed.** They needed pins that start high. The agents [switched that on](../stranger/ROUND5-DEVIATIONS.md) in a way only the Python model allowed. <!-- src: stranger/ROUND5-DEVIATIONS.md, 8 -->
- **AVR PDI needed host help.** The host turned each command’s name into its code. <!-- src: stranger/results-round5/review.md, avr_pdi -->

On the invented protocols, a separate test:

- **Ten attempts needed host help.** Their hosts built lookup tables, such as one for a check digit. <!-- src: stranger/INVENTED-RESULTS.md, Shared misses -->

### Protocols written after the hardware froze

After I froze an early design, project agents [wrote five protocols](new-protocols.md#five-protocols-after-the-first-freeze). Four fitted, but receiving CAN [needed a hardware change](new-protocols.md#history). <!-- src: docs/new-protocols.md -->
After the final freeze, [five more programs](new-protocols.md#spi-modes-1-to-3-and-an-i2c-target) needed none. <!-- src: docs/new-protocols.md, test/gl-added/RESULTS.md -->

<a id="does-it-keep-time"></a>

<a id="the-rule-and-the-tool-that-checks-it"></a>

## The rule and the timing tool

What keeps the UART sender on time? **No branch or wait depends on the data.** The jump tests only `X`.

`pull` waits for a byte to arrive, whatever its value.

For longer programs, the assembler has a tool. Here are four senders. Can you beat it?

<!-- tool-hunt -->

How does the tool know? It compares two copies sending different bits, tick by tick. When only one of them writes the pin, it names the line that split them. <!-- src: docs/site/how/make_tool.py runs the timing tool on all four -->

It also lists when each pin write can happen. Here’s Chronium’s sender. Can you find the stop bit?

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

The tool and the rule aren’t the same:

- **The tool** asks whether data can move a pin write. It passes your balanced sender. It’s tested, not proved.
- **The rule** is stricter: no branch or wait on the data at all. A skip counts as a branch. Your balanced sender breaks it, so the proof below doesn’t cover it.

[17 of the 48 shipped programs](ni-all2-results.md) that drive pins pass both. For the rest, the tool still lists every pin write and names the lines where the data can move one.

TURNSTILE is flagged, and should be. Its extra steps depend on the message, so some messages take longer. The tool names the line just after those five, which counts the 0s: <!-- src: pemu.asm --timing on stranger/f04b-inv-claude/turnstile_tx.pasm; stranger/inv/f04b/SPEC.md -->

```
;   line 30 `skip !xodd` decides on X: one copy writes OUT pins (value), the other nothing on the same tick
```

| Why the tool flags it | Examples |
|---|---|
| The protocol makes timing depend on data | USB’s bit stuffing adds bits, changing packet length. A CAN transmitter stops driving when another wins control of the bus. |
| The host’s word sets a length or a count | Ethernet’s frame length, JTAG’s cycle count, SWD’s bit count and direction |
| The program waits on the bus | I²C waits for the clock line to rise. A slow rise can delay later edges. |
<!-- src: docs/verification.md, "Pin timing is fixed by the program", table of flagged required protocols -->

## How the proof works

You’ve seen a few bytes keep time. What about every byte?

Picture two copies of the chip running the same program, with the same host commands and outside signals. Only the message is different. That’s the **data**, with anything worked out from it. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

Say the copies are in step now, on the same line at the same tick. Can you choose an instruction that makes one of them late?

<!-- proof-break -->

If you follow the rule, you can’t. A maths tool called a **solver** checked that the copies stay in step whatever comes next. It used the chip’s real hardware design and every possible value of the data. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

Think of dominoes. If the copies match now, they match on the next clock, and then the next.

But the solver may start the copies in any matching state, even one no real run reaches. Two cars side by side in one photo might be overtaking. Four photos in a row rule that out. So I had it [start from four matching clocks in a row](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md). From one, the proof failed. Pins can change on either clock edge, so a second run checked every half clock. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md, criteria 2 and 3 (k = 4 clocks, 8 half clocks) and the k = 1 FAIL row; k = 2 also passed -->

We never said which program, so **one proof covers every program that follows the rule**. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

The domino step is called k-induction. I ran it on the Verilog with Yosys and the Yices solver. The method is borrowed. [ct-verif](https://www.usenix.org/conference/usenixsecurity16/technical-sessions/presentation/almeida) compares two copies to check that secret data can’t change how software runs. [UPEC](https://arxiv.org/abs/2108.01979) does it for processors. I asked when the pins change. <!-- src: formal/oblivious-chip-loop/run.sh; docs/verification-details.md, Prior work -->

### Would it notice a fault?

A check that never fails might not be checking anything, so agents weakened the proof’s rules and assumptions on purpose. With the main rule switched off, the solver [found a counterexample in 1.3 seconds](../formal/oblivious-chip-loop/results/counted-eb978e6d/controls.json). It caught **53 of 53** of these controls. None is a bug planted in the chip. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md; controls.json and ctl/rule_off.diff, control rule_off -->

The software has to apply the same rule as the proof. [The two agreed](../formal/rule-binding/RESULTS-2026-12-18.md) on **all 65,536 instruction words**. <!-- src: formal/rule-binding/RESULTS-2026-12-18.md -->

### What it leaves out

The proof covers the chip’s digital design, including its line decoders.

- Host commands must ignore the data too.
- It leaves out layout delays, the memories, the multiply unit and the host’s SPI timing. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
- An output may feed back only by a direct wire to its matching input. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

That proof is about the rule. The solver also [proved timing separately](ni-all2-results.md) for my 17 programs that qualify, including [UART transmit](ni-all-results.md).

<a id="named-protocols"></a>
<a id="the-nine-protocols-in-the-brief"></a>
<a id="a-scope-and-real-devices-10-december"></a>

## Measured on an FPGA board

An audio chip [returned its ID](../test/board/2026-12-10-lab/README.md) over I²C. <!-- src: docs/judges.md -->

![A Mac text editor displays a chip drawn in text and a greeting typed by Chronium.](media/board/usb-keyboard-mac-textedit.png)

*Chronium [typed this drawing into a Mac](media/board/usb-keyboard-mac.mp4). The engine timed each USB reply.*

All nine competition protocols exchanged data with another device. <!-- src: docs/judges.md, docs/figures/data/nine-protocols.md -->
SPI, JTAG and CAN [passed after failures](lab-2026-12-14.md). PS/2 failed once, then passed on a rerun. I made a typo, and the board’s keyboard chip [most likely lost a command](lab-2026-12-14.md#ps2). <!-- src: docs/judges.md, docs/lab-2026-12-14.md -->

![UART transmit passed, but receive failed at the highest rate. SPI, JTAG and CAN passed after failures. I²C, USB, Ethernet and SWD got replies. PS/2 failed its counted run, then passed on a rerun.](figures/wu-nine-real.svg)
<!-- src: docs/figures/data/nine-protocols.md, docs/judges.md -->

*Each square marks a test start, including failures.*

<a id="two-protocols-at-once"></a>

### Three protocols at once
<!-- src: docs/judges.md, test/board/2026-12-14-lab/swap3/README.md -->

While DMA fed UART and SPI from packet memory, I [reloaded the third engine 20 times](../test/board/2026-12-14-lab/swap3/README.md), alternating between I²C and WS2812 LEDs. <!-- src: test/board/2026-12-14-lab/swap3/README.md, docs/judges.md -->
Another board timed every UART byte and SPI clock period. Each interval [stayed within 10 ns of its mean](../test/board/2026-12-14-lab/swap3/verdict.json), the checker’s resolution. <!-- src: test/board/2026-12-14-lab/swap3/verdict.json, docs/judges.md -->

### When the host fell behind

I fed earlier transmitters one word at a time, and only [21 of 37 decoded](lab-2026-12-14.md#round-7c). A wiring error caused seven failures. Others ran out of data. <!-- src: docs/lab-2026-12-14.md, stranger/ROUND6B-RESULTS.md -->

In a rerun (Round 8), whole messages waited on the chip, and sigrok [decoded **36 of 37**](../stranger/ROUND6B-RESULTS.md). <!-- src: stranger/ROUND6B-RESULTS.md, docs/verification.md -->

<a id="key-takeaways"></a>
<a id="what-the-checks-caught"></a>

## What broke, and how it was found

### The pin that dipped

I told the chip to hold a pin high, then reset it. At a reset the chip lets go of its pins, and a pull-up resistor keeps this one high. So it should never go low.

In the design, it didn’t. In a simulation of the layout’s gates, [it did](verification.md#3-two-bugs-found-by-verification). Same test, so what changed? <!-- src: docs/verification.md, section 3 -->

The reset also clears the pin’s data. Which comes first?

<!-- pin-dip -->

The fixed layout passed. The simulation can’t say how long the dip would last on a real chip. <!-- src: docs/verification.md, section 3 -->

### Two more

**The timing tool passed a program it should have flagged.** A review against the proof’s rule found the tool [read one instruction’s source from the wrong bits](timing-soundness-2026-12-16-oblivious-fix.md). No shipped program’s verdict changed, and [new tests reject that program](timing-soundness-2026-12-16-oblivious-fix.md#the-fix). <!-- src: docs/timing-soundness-2026-12-16-oblivious-fix.md, sw/tests/test_timing_sound.py -->

**An LED pulse was too short.** sigrok [decoded the board’s LED signal](../test/board/2026-12-09-capture-ws2812/README.md). But it stayed low for [less than the maker’s minimum](spec-audit.md#ws2812b-led-data). A separate board [confirmed the corrected timings met those limits](../test/board/2026-12-14-lab/swap3/README.md) without an LED attached. <!-- src: docs/verification.md, docs/spec-audit.md, test/board/2026-12-14-lab/swap3/README.md -->

## At a glance

<ul class="rounds nine" role="table" aria-label="Chronium at a glance">
<li role="row"><span class="lab" role="rowheader">Engines</span> <b class="big" role="cell">Three</b><!-- src: docs/isa.md, docs/site/sitenums.py --> <p role="cell">Each small processor <a href="isa.md#overview">runs its own program</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Protocol pins</span> <b class="big" role="cell">20 pins</b><!-- src: docs/fpga.md, info.yaml --> <p role="cell"><a href="info.md#pins">Eight work both ways · seven outputs · five inputs</a></p><!-- src: docs/fpga.md, info.yaml --></li>
<li role="row"><span class="lab" role="rowheader">Program memory per engine</span> <b class="big" role="cell">512 instructions</b><!-- src: docs/isa.md, docs/new-protocols.md --> <p role="cell">Each engine <a href="isa.md#overview">fetches its own instructions</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Chip clock</span> <b class="big" role="cell">50 MHz</b><!-- src: info.yaml, docs/signoff-extra.md --> <p role="cell">Every <a href="signoff-extra.md">setup check passes</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Fastest SPI write · simulation</span> <b class="big" role="cell">25 MHz</b><!-- src: docs/new-protocols.md, sw/programs/spi_fast.pasm --> <p role="cell">The <a href="../sw/programs/spi_fast.pasm">fast transmitter</a> reads from packet memory. On the FPGA, the controller <a href="lab-2026-12-14.md#spi">passed at a 3.125 MHz setting</a>.</p><!-- src: docs/lab-2026-12-14.md --></li>
<li role="row"><span class="lab" role="rowheader">Ethernet · FPGA</span> <b class="big" role="cell">10 Mbit/s</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">A network stack <a href="../test/board/2026-12-10-lab/README.md">answered pings</a> from the board.</p></li>
<li role="row"><span class="lab" role="rowheader">UART transmit · FPGA</span> <b class="big" role="cell">1,562,500 Bd</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">An external receiver <a href="../test/board/2026-12-09-xiao-uart-hw-forward/README.md">got every byte intact</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Wait timeouts</b> <p role="cell">An engine can <a href="isa.md#22-wait-timeouts-trap">handle a missing reply</a> itself.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">CRC + decoder</b> <p role="cell">Each engine has a <a href="isa.md#23-crc-unit">CRC checksum unit</a> and a <a href="isa.md#26-receive-line-decoding">line decoder</a> to recover bits.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Half-clock edges</b><!-- src: docs/programming.md --> <p role="cell">A program can <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">change a pin on the falling clock edge</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Packet RAM + DMA</b> <p role="cell">Direct memory access <a href="isa.md#3a-packet-ram-and-dma">moves messages</a> between shared memory and the engines.</p></li>
<li role="row"><span class="lab" role="rowheader">Tiny Tapeout</span> <b class="big" role="cell">8 × 4 tiles</b><!-- src: info.yaml, docs/site/sitenums.py --> <p role="cell">Logic and memory <a href="v5-layout-notes.md#lock-layout-sign-off">occupy 61.4% of the core</a>.</p><!-- src: docs/v5-layout-notes.md --></li>
</ul>

<a id="hardware-and-area"></a>

## From the design to the layout

![The layout with metal layers lifted above the logic and memory blocks.](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*Metal layers lifted, so the memories show.*

<!-- src: info.yaml, docs/isa.md -->
The four large blocks, all memories, [occupy 17.8% of the core](verification.md#records-behind-the-write-up). <!-- src: docs/verification.md, docs/site/sitenums.py -->

<a id="what-is-claimed-and-how-it-is-checked"></a>

The layout [passed Tiny Tapeout’s precheck](verification.md#records-behind-the-write-up) and standard timing checks at 66 MHz. <!-- src: docs/v5-layout-notes.md, docs/verification.md -->

With my stricter constraints, [every setup check passed](signoff-extra.md) at 50 MHz but not at 66 MHz. <!-- src: docs/signoff-extra.md -->

At 50 MHz under typical conditions, every test I ran [with gate and wire delays](gl-slow66.md) passed. Three long error-rate tests were left out, and the memories had no delays. A separate check [proved the layout read back from the final file matches the RTL](layout-eq.md#evidence), excluding memory contents.

<a id="what-it-does-not-do"></a>

## Limits

**No chip has been made.** I used simulation and an FPGA with its own memories. I haven’t tried the Tiny Tapeout demo board.

**Timing proof**

- It covers only programs that follow the rule, under [its conditions](#what-it-leaves-out).
- Each program’s separate proof fixes the pins and the clock divider. <!-- src: docs/certify-results.md, docs/judges.md -->
- The half-clock run uses a rewritten clock model. I [compared it with the original](verification.md#1-verification-matrix) only for the first few clocks after a reset.
- The timing tool is [tested, not proved](../formal/rule-binding/RESULTS-2026-12-18.md). A solver [confirmed 67 of the 77 programs](certify-results.md) it accepts across the repository. The rest are unresolved, with no known counterexample. <!-- src: docs/certify-results.md -->

**Blind tests**

- **In the main test, one AI family did every job.** Claude Opus agents wrote the task sheets, the hidden tests and the transmitters.
- Task sheet writers could read the decoders and chose how much of a protocol to ask for. The Z80 bus left out its address lines. <!-- src: stranger/ROUND5-PREREG.md, stranger/r5/z80/TASK.md -->
- Judging [started late](../stranger/ROUND5-DEVIATIONS.md), after the test messages were public. **Three passes needed reruns** because my test rig failed. <!-- src: stranger/ROUND5-RESULTS.md -->
- The checks [rejected 514 of 607](../stranger/ROUND5-CONTROLS-RESULTS.md) deliberately altered copies. Most of the 93 accepted stayed within limits or left judged behaviour unchanged. **Six were wrong and still passed.** <!-- src: stranger/ROUND5-CONTROLS-RESULTS.md -->
- **GPT’s 29 of 30** follows a ruling made before the draw. It lets the host turn a decoded number into a name. A [literal reading](../stranger/XVENDOR-RESULTS.md#the-reviewers-decisions-and-the-literal-reading) gives 24 of 30. <!-- src: stranger/XVENDOR-RESULTS.md, docs/judges.md -->
- GPT joined [later tests](verification.md#later-rounds), some on protocols Claude invented.
- Some of the [64 real-world protocols](protocol-coverage.md#rules) needed **host help**.

**Board tests**

- The 37 earlier transmitters came from agents who could read sigrok’s code.
- CAN ran without transceivers. Ethernet used logic wires and USB missed electrical requirements.
- The host [built some checksums and parity bits](#the-chips-job). <!-- src: docs/judges.md -->
- **UART receive failed** at the highest tested rate. The message arrived, plus four stray bytes. [Glitches on the pin](uart-rx-limits.md) are the likely cause, not proven.
- **I still count PS/2 as a FAIL.** The likely cause was only worked out after the rerun, and nobody recorded the wires. <!-- src: docs/lab-2026-12-14.md, docs/judges.md -->
- Reloading the third engine took [five practice runs](../test/board/declarations/2026-12-14-swap3.md), with fixes to the checker and the plan. <!-- src: docs/writeup.md, test/board/declarations/2026-12-14-swap3.md -->

**Layout checks**

- [Input hold slack is negative](signoff-extra.md#what-the-negative-input-hold-means). The chip could capture an input one clock early if it changes at a clock edge.
- The simulator [reported timing violations](gl-slow66.md) only during reset and where external inputs first enter clocked logic.

[Full limits and rerun rules](verification.md#4-known-limits) · [Blind tests and judging records](verification.md#blind-tests-rounds-and-counts)

## Records

| Claim | Record |
|---|---|
| Blind transmitter test | [Programming time](../stranger/ROUND5-EFFORT.md) |
| Pin timing proofs | [First run](ni-all-results.md), [follow-up plan](../formal/niall2/PRENOTE.md), [follow-up results](ni-all2-results.md) |
| Timing during the engine swap | [Amended plan](../test/board/declarations/2026-12-14-swap3.md), [measurements](../test/board/2026-12-14-lab/swap3/README.md) |

<a id="everything-the-competition-asks-for"></a>

## Where to find everything

| To find | Open |
|---|---|
| Competition requirements | [requirements and answers](asked-where.md) |
| Writing a program | [Instruction set](isa.md), [programming guide](programming.md) |
| Testing a board | [Board self-test](../test/board/2026-12-15-bringup/README.md) |

## How I used AI

I set the goals, made design decisions, ran board tests and edited this write-up. AI agents wrote all the code. Claude Opus built most of the hardware, software, tests and proofs. Claude Fable reviewed claims and proposed designs. OpenAI’s GPT contributed to the RTL, timing, layout, proofs and much of this text. I’ve [listed their mistakes and the checks that caught them](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it).

## Check it yourself

Open the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1), which has the tools, and run these from the repository root. Check 2 reruns an older one-engine proof. The whole-chip proof takes hours.

| Check | Run | You should see |
| --- | --- | --- |
| 1. UART | `(cd sw && python3 hello_uart.py)` | `Hi` <!-- src: docs/writeup.md --> |
| 2. Engine proof | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` <!-- src: docs/writeup.md, docs/verification.md --> |
| 3. Clock comparison | `./reproduce.sh --only cosim -j4` | Pins match, 1,000 runs × 20,000 clocks in [CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) <!-- src: docs/writeup.md, docs/site/sitenums.py --> |
| 4. Maple Bus decoder, earlier program | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` <!-- src: docs/writeup.md --> |
| 5. Decoders | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` <!-- src: docs/writeup.md --> |
| 6. UART timing | `(cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm)` | `not flagged (X = 7): data cannot move a pin write to another tick` <!-- src: docs/writeup.md, docs/verification.md --> |

**If you keep one idea, keep this: if the data picks the path, it can pick the time too.**
