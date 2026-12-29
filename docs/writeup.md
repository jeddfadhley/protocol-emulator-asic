<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a programmable protocol chip that keeps time


*I set the goals, made the design decisions, ran the board tests and edited this write-up. AI agents wrote all the code.*

Could Chronium speak a protocol I hadn’t thought of yet? I froze the design, then invented [SQUISH](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html#play-0) on 20 December.

Tap out four ones [here](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.html#wu-squish). Each one adds 100 ns to the next gap between flips. Each zero takes 100 ns off. <!-- src: stranger/inv-squish/SPEC.md, Signalling and Example; stranger/SQUISH-RESULTS.md -->

Chronium has three **engines**, small processors that run pin programs. Four AI agents had my manual and tools. None had a SQUISH program to copy. [Both senders and both receivers passed](../stranger/SQUISH-RESULTS.md) without the host computer doing protocol work. <!-- src: docs/isa.md, Overview; stranger/inv-squish/tasks/squish-tx/TASK.md; stranger/inv-squish/tasks/squish-rx/TASK.md; stranger/SQUISH-RESULTS.md, Grades -->

Claude passed 27 of 30 tasks on [other invented protocols](#protocols-nobody-had-published) without [host help](#the-chips-job). GPT passed 23. With host help, both got the three Claude missed working, so all 30 had working programs. The same tests rejected 531 of 533 control signals that were broken, damaged or carried the wrong message. <!-- src: stranger/INVENTED-RESULTS.md, Shared misses, RTL in lockstep, Controls and Predictions (531 of 533) -->

Transmitters for **65 of 68** sigrok decoders passed a blind test. <!-- src: stranger/ROUND5-RESULTS.md -->

All three tests were simulations. No chip has been made yet, so I tested real devices on an FPGA, a reprogrammable chip.

Chronium also keeps time. [A maths tool called a solver proved](verification.md#pin-timing-is-fixed-by-the-program) each completed instruction takes exactly its written time, plus any waiting. Of my 48 pin programs, 17 never branch or wait on message data, so that data cannot move a pin write to another clock tick. Solvers proved each, including UART transmit and SPI controller. The other seven competition protocols let the bus, a length or the data set their timing, and the tool shows where. Proofs cover the chip's hardware description up to its pad signals, within stated limits. SQUISH falls outside this proof because its data sets its timing. [Limits](#limits) <!-- src: docs/timing-table.md; docs/verification.md, "Pin timing is fixed by the program" (one engine: ISA conformance; whole chip: the rule proof; UART transmit and the SPI controller qualify) -->

## What’s the chip’s job?

<a id="the-chips-job"></a>

Each result above turns on who did the work. The host loads programs and messages. I counted extra protocol work, like calculating a message’s check value, its checksum, as **host help**. <!-- src: stranger/ROUND5-PREREG.md, stranger/INVENTED-PREREG.md -->

<!-- split -->

On an FPGA, a Mac took Chronium for a USB keyboard and accepted all 1,060 key reports. <!-- src: test/board/2026-12-10-usb-keyboard-mac-session/README.md, run 212332 and Who did what; test/board/2026-12-10-usb-keyboard-mac-212332/README.md -->

![A Mac displays a drawing and greeting.](media/board/usb-keyboard-mac-textedit.png)

*Chronium [typed this into a Mac](media/board/usb-keyboard-mac.mp4), timing each USB reply.*

The chip’s other job is timing. Below, one transmitter lets the data move its edges.

## What do people use today?

Most chips use fixed circuits that keep time but can’t learn new protocols. An on-chip FPGA fabric can become any circuit, but each protocol needs its own hardware build and timing check. A processor can learn them through firmware. But if data picks a longer path, a UART bit can arrive late.

![UART signals in the Python model. Above, some edges miss the dashed lines. Below, every edge falls on a line.](figures/wu-claim.svg)

*An edge is a rise or fall on the wire.*

The Raspberry Pi Pico’s programmable I/O (PIO) drives pins in a known number of clocks per step. It can send UART along one path too. Chronium’s engine [grew out of PIO](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) and keeps its instruction format. <!-- src: docs/isa.md Overview, docs/programming.md appendix -->

A PIO program can calculate checksums and handle missing replies. I chose hardware for both to save program space. <!-- src: docs/programming.md appendix; stranger/ABLATION-PIO-RESULTS.md, Checks without add or exclusive-or and Timing without TIME -->

![On both chips the pin program sends the bits. Here the Pico’s processor handles checksums and missing replies. Chronium’s pin program uses hardware for both.](figures/wu-pico.svg)

*One way to divide the work.*

<a id="how-it-works"></a>

## What’s inside an engine?

The host loads programs over a serial link called SPI and starts the engines. An engine counts time in **ticks**, and the host picks how many chip clocks make one. Every **instruction** takes a tick, plus any delay in square brackets and any waiting. <!-- src: docs/programming.md, The model in one paragraph; docs/isa.md 2.1 -->

**X** and **Y** are small stores called registers, and I’ll count bits with **X**. The output **shift register** sends a **word** to a pin one bit at a time. Incoming bits collect in the input shift register, `isr`. Up to four words wait in a queue, the **FIFO** (“first in, first out”). <!-- src: docs/isa.md Overview; docs/programming.md, The model in one paragraph; "The TX FIFO holds 4 words" -->

I’ll use four [instructions borrowed from PIO](isa.md#overview).

| Instruction | What it does | Ticks |
|---|---|---|
| `pull` | Moves the next word from the FIFO into the shift register | 1, plus any wait for a word |
| `out pins, 1` | Puts the shift register’s next bit on a pin | 1 |
| `set pins, 0` | Drives the pin low. `set x, 7` loads the counter instead. | 1 |
| `jmp x--, label` | Jumps to `label` if X isn’t zero, then counts X down | 1 |
<!-- src: docs/programming.md Instructions, docs/isa.md 2.1 -->

<!-- engine-model -->

![Engines have their own checksum units and line decoders. They share pins, packet memory and a multiply unit.](figures/v5-block-diagram.svg)

*Direct memory access (DMA) feeds messages from packet memory so the engine needn’t wait for the host between bytes.*

<a id="counting-out-a-byte"></a>

## Write your first program, tick by tick

In the shipped [UART transmitter](../sw/programs/uart_tx.pasm), every data bit follows the same path.

At `bitloop`, writing a bit takes one tick. Counting and waiting take seven more. <!-- src: sw/programs/uart_tx.pasm -->

The wire starts high. The host initialises `X` to seven. The program resets it after each byte.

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

At tick 0, `pull` fetches the byte if ready. Then `set` holds the wire low for eight ticks. <!-- src: docs/programming.md -->

The loop sends before testing `X`, so seven jumps back send eight bits.

The stop bit looks two ticks short. Driving high takes six ticks and resetting `X` takes one. Then `.wrap` returns to `pull` for the eighth.

<!-- tick-stepper -->


### Debugging, and signals you don’t know

For unknown protocols, [one program records edge times](new-protocols.md#record-and-replay-protocols-nobody-wrote) and another replays the signal. <!-- src: docs/new-protocols.md, Record and replay -->

The [X-ray explorer](https://jeddfadhley.github.io/protocol-emulator-asic/xray-explorer/index.html) shows when a receiver reads each bit. <!-- src: docs/xray-explorer/index.html -->

### When nothing answers

A DHT22 temperature sensor should pull the wire low to answer. In case it’s unplugged, [Chronium’s program](../sw/programs/dht22.pasm) limits the wait. <!-- src: sw/programs/dht22.pasm -->

```
.trap start             ; on a timeout
wait 0 pin 0 timeout    ; wait for low
```

If time runs out, the [engine jumps back to `start`](isa.md#22-wait-timeouts-trap) by itself, skipping the wait’s delay. PIO’s `wait` has no time limit, though a program can count instead. <!-- src: docs/isa.md 2.2, docs/programming.md appendix; stranger/ABLATION-PIO-RESULTS.md, Timing without TIME -->

<a id="can-it-run-protocols-nobody-wrote-for-it"></a>

## Can it learn a new protocol?

### Protocols nobody had published

Claude sessions that had never seen Chronium [invented protocols](../stranger/INVENTED-PREREG.md) after I froze the design. A public draw picked 30. <!-- src: stranger/INVENTED-PREREG.md, stranger/INVENTED-RESULTS.md -->

[TURNSTILE](../stranger/inv/f04b/SPEC.md) has two wires. Picture a dial with four positions. A one turns it forward, and a zero turns it back.

[Claude’s program](../stranger/f04b-inv-claude/turnstile_tx.pasm) keeps the pattern `0011` in `isr`, and its last two bits set the wires.

`in isr, 1` turns the pattern one place, a step back. Three steps back equal one forward. <!-- src: stranger/f04b-inv-claude/turnstile_tx.pasm header and NOTES.md, "How the wire state is held" (IN_RIGHT, rotate 1 = back, 3 = forward, 4 = no change); docs/isa.md 2.4 and Sources (IN takes the low n bits of ISR); docs/isa.md 2.5 -->

<!-- dial -->

```
out x, 1       ; next bit
in isr, 1      ; turn one place: back
skip !xodd     ; if it’s a 0, skip
in isr, 2      ; a 1: two more, so forward
mov pins, isr  ; write both wires
```

For zero, `!xodd` is true and `skip` cancels the next instruction. It [still takes its tick](isa.md#25-conditions-skip-wake-and-add), so either path takes five ticks. <!-- src: docs/isa.md 2.5; docs/site/how/make_dial.py -->

### A checksum it has no instruction for

One agent got Maple Bus, the link between a Sega Dreamcast and its controllers. Each message ends with a checksum made by combining bytes with XOR, which sets a bit wherever two bytes differ.

Chronium has no XOR instruction, so the agent [used the chip’s CRC checksum unit](../stranger/maple_bus-r5/handin.py). <!-- src: stranger/maple_bus-r5/handin.py, stranger/maple_bus-r5/NOTES.md -->
The manual gave no setting for combining whole bytes with XOR, so the agent [worked one out](../stranger/maple_bus-r5/NOTES.md). <!-- src: stranger/maple_bus-r5/NOTES.md, "isa.md §2.3 ... I worked it out" -->

Each left shift XORs the outgoing top bit with the incoming bit. <!-- src: docs/isa.md 2.3 -->

The figure follows a message from an [earlier agent](../stranger/maple_bus/maple_tx.pasm) that used the same trick. <!-- src: docs/site/maple-frame.json -->

<!-- maple-sum -->

sigrok [read back the Round 5 agent’s messages with the correct checksums](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt).
Try that earlier program in the [playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple). <!-- src: docs/playground/presets.js, stranger/maple_bus/maple_tx.pasm -->

### What the agents could see

In Round 5, each programmer got the manual and a [one-page task sheet](../stranger/ROUND5-PREREG.md#procedure) describing its signal. Agents could test on the Python model. I withheld my program files, decoder source and hidden tests, but the manual has a worked UART transmitter. <!-- src: stranger/ROUND5-PREREG.md, stranger/ROUND5-EFFORT.md -->

After the last submission, a public draw [set the messages](../stranger/ROUND5-PREREG.md#seed). Transmitters had to run unchanged on the simulated hardware design (RTL) and meet timing limits the decoders don’t check. <!-- src: stranger/ROUND5-RESULTS.md -->
I counted each agent’s [original submission](../stranger/ROUND5-RESULTS.md), with no revisions. <!-- src: stranger/ROUND5-RESULTS.md, docs/judges.md -->

| Blind test | What the agents wrote | Passed | Predicted |
|---|---|---|---|
| [Transmitter test](../stranger/ROUND5-RESULTS.md) | Transmitters for all 68 sigrok logic decoders | 65 of 68 | 50 |
| [Receive test](../stranger/RECEIVE-RESULTS.md) | Receivers for 8 randomly chosen decoders | 8 of 8 | 3 |
| [GPT, a different AI family](../stranger/XVENDOR-RESULTS.md) | Receivers for 30 sigrok decoders | 29 of 30 | 17 |
| [Invented protocols](../stranger/INVENTED-RESULTS.md) | Programs for new protocols | Claude 27 of 30, GPT 23 of 30 | Claude 21, GPT 19 |

On the [final layout’s simulated gates](../stranger/INVENTED-GATELEVEL-RESULTS.md), all 60 invented-protocol submissions produced correct messages, ten with host help. I modelled cell delays but omitted wire delays. <!-- src: stranger/INVENTED-GATELEVEL-RESULTS.md -->

### Which number is which

<a id="not-only-protocols"></a>

<ul class="rounds nine" role="table" aria-label="Which number is which">
<li role="row"><span class="lab" role="rowheader">Real-world protocols</span> <b class="big" role="cell">64</b> <p role="cell">At least one program for each, mine or an agent’s, <a href="protocol-coverage.md#rules">passed on the simulated hardware</a>.</p><!-- src: docs/protocol-coverage.md, Totals and Rules --></li>
<li role="row"><span class="lab" role="rowheader">My programs that drive pins</span> <b class="big" role="cell">48</b> <p role="cell">Of 72 programs covering 27 protocols, 17 have <a href="ni-all2-results.md">proved timing</a>.</p><!-- src: docs/timing-table.md --></li>
</ul>

### What it couldn’t do

My Python and RTL test benches started the pins at different levels. That’s why **the SPI and Wiegand programs failed** in Round 5. [Both passed](../stranger/ROUND5-STRAP-FOLLOWUP-RESULTS.md) with matching reset settings. The original grades stand. <!-- src: stranger/ROUND5-DEVIATIONS.md, 8; stranger/ROUND5-STRAP-FOLLOWUP-RESULTS.md -->
**AVR PDI needed host help** to turn command names into codes. <!-- src: stranger/results-round5/review.md, avr_pdi -->

For the invented protocols, **ten receivers needed host help** to build lookup tables. <!-- src: stranger/INVENTED-RESULTS.md, Shared misses -->

### Protocols written after the hardware froze

A fresh Claude agent invented two-way [TALLYHOP](../stranger/inv-duplex/SPEC.md). Replies must start 20 to 100 µs after the request’s last rising edge. <!-- src: stranger/DUPLEX-PREREG.md, stranger/inv-duplex/SPEC.md -->
Each team programmed both ends, and every simulated reply began mid-window. Against reference devices, [4 of 4 passed](../stranger/DUPLEX-RESULTS.md) on the model and RTL. <!-- src: stranger/DUPLEX-RESULTS.md, The deadline and Grades -->


<a id="does-it-keep-time"></a>

<a id="the-rule-and-the-tool-that-checks-it"></a>

## The rule and the timing tool


In my UART transmitter, `out pins, 1` lets the bit choose the pin’s level, not the path. The jump tests `X` and `pull` waits for any byte. <!-- src: sw/programs/uart_tx.pasm -->

In cryptography, people [verifying constant-time code](https://www.usenix.org/conference/usenixsecurity16/technical-sessions/presentation/almeida) compare two runs with different secret keys, proving nothing an attacker could time depends on the key. I applied that idea to protocol pins, down to the tick. <!-- src: Almeida et al., USENIX Security 2016; formal/oblivious-chip-loop/PRENOTE-2026-12-18.md, The property -->

**No branch or wait may depend on data.** Here even `skip` counts as a branch. <!-- src: sw/pemu/oblivious.py; formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
**Data** means the message, input pins, timer and anything calculated from them. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

A solver checked the chip’s whole hardware description, the RTL, up to its pad signals, within [these limits](#what-it-leaves-out). Programs following the rule write their pins on the same ticks whatever the message. **One proof covers them all**. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->

Before sending, I run the assembler’s timing tool. It lists the tick of every pin write and flags any the data could move. It’s looser than the rule, so it can pass a `skip`, or a branch whose two paths take equal time. <!-- src: sw/pemu/oblivious.py; docs/programming.md, Assembler; docs/timing-table.md -->


<!-- tool-hunt -->

The tool passes “Your fix” from the [Why page](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html#play-3), as both paths take equal time, but the proof doesn’t cover it. <!-- src: docs/timing-soundness.md, The tool and Theorem P -->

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


## How the proof works

Give two copies of the chip different messages but the same program, host commands and signals on the pins they wait for. <!-- src: formal/oblivious-chip-loop/PRENOTE-2026-12-18.md, The property -->


<!-- proof-break -->

The solver checked [four clocks from reset](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md). It proved that after any four matching clocks, the fifth must match. Repeating that step covers every clock. Since pins can change on either edge, I checked every half clock too. I ran this k-induction with Yosys and Yices. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md, criteria 2 and 3 (k = 4 clocks, 8 half clocks) -->

<a id="would-it-notice-a-fault"></a>

### Is every assumption needed?

Agents weakened the proof’s assumptions and rules, leaving the chip unchanged. The solver caught **53 of 53** changes. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md; controls.json and ctl/rule_off.diff, control rule_off -->

The rule checker and the proof [agreed](../formal/rule-binding/RESULTS-2026-12-18.md) on **all 65,536 instruction words**. <!-- src: formal/rule-binding/RESULTS-2026-12-18.md -->

<ul class="rounds nine" role="table" aria-label="What is proved, and what is tested">
<li role="row"><span class="lab" role="rowheader">Every instruction</span> <b class="big" role="cell">Proved</b> <p role="cell">Each takes its written time, plus any waiting. <a href="verification.md#pin-timing-is-fixed-by-the-program">Evidence</a></p><!-- src: docs/verification.md, Pin timing is fixed by the program --></li>
<li role="row"><span class="lab" role="rowheader">Any program that follows the rule</span> <b class="big" role="cell">Proved</b> <p role="cell">Data can’t move its pin writes, anywhere in the chip’s hardware description. My 17 were also <a href="ni-all2-results.md">proved one by one</a>. <a href="../formal/oblivious-chip-loop/RESULTS-2026-12-18.md">Evidence</a></p><!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md --></li>
<li role="row"><span class="lab" role="rowheader">The timing tool</span> <b class="big" role="cell">Tested</b> <p role="cell">It flags pin writes data could move, but is looser than the rule. <a href="timing-soundness.md#the-tool-and-theorem-p">Evidence</a></p><!-- src: docs/timing-soundness.md, The tool and Theorem P --></li>
</ul>

### What it leaves out

- Host commands must also ignore the data.
- It excludes layout delays, the memories, the multiply unit and the host’s SPI timing. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->
- Feedback requires a direct wire from output to matching input. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md -->


<a id="named-protocols"></a>
<a id="the-nine-protocols-in-the-brief"></a>
<a id="a-scope-and-real-devices-10-december"></a>

## Measured on an FPGA board

On an FPGA, Chronium exchanged data with real devices over all nine competition protocols. That isn’t nine passes. <!-- src: docs/lab-2026-12-14.md; docs/figures/data/nine-protocols.md -->

SPI, JTAG and CAN [failed before passing](lab-2026-12-14.md). PS/2 carried data both ways but [remains a **FAIL**](lab-2026-12-14.md#ps2). <!-- src: docs/judges.md, docs/lab-2026-12-14.md -->

![UART transmit passed but receive failed at top speed. SPI, JTAG and CAN passed after failures. I²C, USB, Ethernet and SWD got replies. PS/2 failed, then passed on a rerun.](figures/wu-nine-real.svg)
<!-- src: docs/figures/data/nine-protocols.md, docs/judges.md -->

*Each square marks a test start, failures included.*

[247 of 247 test runs](../test/board/2026-12-15-board-all/README.md) matched the Python model on every FPGA clock. <!-- src: test/board/2026-12-15-board-all/README.md; test/board/declarations/2026-12-15-board-all.md -->

<a id="two-protocols-at-once"></a>

### Three protocols at once
<!-- src: docs/judges.md, test/board/2026-12-14-lab/swap3/README.md -->

I [reloaded the third engine 20 times](../test/board/2026-12-14-lab/swap3/README.md), switching between I²C and WS2812 LEDs, while UART and SPI kept time. DMA fed both from packet memory. <!-- src: test/board/2026-12-14-lab/swap3/README.md, docs/judges.md -->
Another board timed every UART byte and SPI clock cycle. Each [stayed within 10 ns of its average](../test/board/2026-12-14-lab/swap3/verdict.json), the checker’s time step. <!-- src: test/board/2026-12-14-lab/swap3/verdict.json, docs/judges.md -->

### When the host fell behind

Of 68 earlier AI-written transmitters, a four-channel analyser could capture 37. I replayed those on the board for sigrok’s decoders. <!-- src: stranger/ROUND6-BOARD-RESULTS.md -->

In [Round 7c](lab-2026-12-14.md#round-7c), the host computer read faster but still fed them word by word. That gave 21 of 37, my counted result. [Round 7d, a partial rerun after a wiring fix](lab-2026-12-14.md#round-7d), raised it to 27. <!-- src: docs/lab-2026-12-14.md, stranger/ROUND6B-RESULTS.md -->

In Round 8, whole messages waited on the chip. sigrok [decoded **36 of 37**](../stranger/ROUND6B-RESULTS.md). Two passes used a rescaled clock. <!-- src: stranger/ROUND6B-RESULTS.md, docs/verification.md -->

<a id="key-takeaways"></a>
<a id="what-the-checks-caught"></a>

## What broke, and how it was found

### The pin that dipped

I reset the chip while it held a pin high. As reset let go, a pull-up resistor should keep it high.

It stayed high in the design but [dipped low](verification.md#3-two-bugs-found-by-verification) when I simulated the layout’s gates. <!-- src: docs/verification.md, section 3 -->

What if reset clears the data before the chip lets go?

<!-- pin-dip -->

The fixed layout passed. Simulation can’t say how long a real dip lasts. <!-- src: docs/verification.md, section 3 -->

### Two more

**The timing tool wrongly passed a program.** A review caught the rule checker [misreading where `in` gets its bits](timing-soundness-2026-12-16-oblivious-fix.md). [Tests now reject that program](timing-soundness-2026-12-16-oblivious-fix.md#the-fix). No shipped program’s verdict changed. <!-- src: docs/timing-soundness-2026-12-16-oblivious-fix.md, sw/tests/test_timing_sound.py -->

**An LED pulse was too short.** sigrok [decoded the LED signal](../test/board/2026-12-09-capture-ws2812/README.md), but the low pulse [fell short of the maker’s newer minimum](spec-audit.md#ws2812b-led-data). Another board [confirmed the corrected timings met those limits](../test/board/2026-12-14-lab/swap3/README.md), without an LED attached. <!-- src: docs/verification.md, docs/spec-audit.md, test/board/2026-12-14-lab/swap3/README.md -->

## At a glance


<ul class="rounds nine" role="table" aria-label="Chronium at a glance">
<li role="row"><span class="lab" role="rowheader">Engines</span> <b class="big" role="cell">Three</b><!-- src: docs/isa.md, docs/site/sitenums.py --> <p role="cell">Each engine <a href="isa.md#overview">runs its own program</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Protocol pins</span> <b class="big" role="cell">20 pins</b><!-- src: docs/fpga.md, info.yaml --> <p role="cell"><a href="info.md#pins">Eight work both ways · seven outputs · five inputs</a></p><!-- src: docs/fpga.md, info.yaml --></li>
<li role="row"><span class="lab" role="rowheader">Program memory per engine</span> <b class="big" role="cell">512 words</b><!-- src: docs/isa.md, docs/new-protocols.md --> <p role="cell">Each engine <a href="isa.md#overview">fetches its own instructions</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Fastest SPI write · simulation</span> <b class="big" role="cell">25 MHz</b><!-- src: docs/new-protocols.md, sw/programs/spi_fast.pasm --> <p role="cell">A <a href="../sw/programs/spi_fast.pasm">fast transmitter</a> fed from packet memory. The FPGA controller <a href="lab-2026-12-14.md#spi">passed at a 3.125 MHz setting</a>.</p><!-- src: docs/lab-2026-12-14.md --></li>
<li role="row"><span class="lab" role="rowheader">Ethernet · FPGA</span> <b class="big" role="cell">10 Mbit/s</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">A network stack <a href="../test/board/2026-12-10-lab/README.md">answered pings</a> from the board.</p></li>
<li role="row"><span class="lab" role="rowheader">UART transmit · FPGA</span> <b class="big" role="cell">1,562,500 Bd</b><!-- src: docs/figures/data/nine-protocols.md --> <p role="cell">An external receiver <a href="../test/board/2026-12-09-xiao-uart-hw-forward/README.md">got every byte intact</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Wait timeouts</b> <p role="cell">An engine can <a href="isa.md#22-wait-timeouts-trap">handle a missing reply</a> itself.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">CRC + decoder</b> <p role="cell">Each engine has a <a href="isa.md#23-crc-unit">CRC checksum unit</a> and a <a href="isa.md#26-receive-line-decoding">line decoder</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Half clocks</b><!-- src: docs/programming.md --> <p role="cell">A program can <a href="programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru">change a pin on the falling clock edge</a>.</p></li>
<li role="row"><span class="lab" role="rowheader">Beyond PIO</span> <b class="big" role="cell">Packet DMA</b> <p role="cell">DMA <a href="isa.md#3a-packet-ram-and-dma">moves messages</a> between packet memory and the engines.</p></li>
<li role="row"><span class="lab" role="rowheader">PIO has more</span> <b class="big" role="cell">32 bits</b> <p role="cell">A PIO block has four state machines with 32-bit registers. Chronium has three 16-bit engines.</p><!-- src: RP2040 datasheet, PIO chapter; docs/isa.md, Overview and registers table --></li>
<li role="row"><span class="lab" role="rowheader">PIO has more</span> <b class="big" role="cell">Speed and exec</b> <p role="cell">PIO runs at the RP2040’s clock, rated at 133 MHz, and can run data as an instruction.</p><!-- src: RP2040 datasheet, OUT EXEC and MOV EXEC; sw/pemu/model.py has no exec --></li>
<li role="row"><span class="lab" role="rowheader">Tiny Tapeout</span> <b class="big" role="cell">8 × 4 tiles</b><!-- src: info.yaml, docs/site/sitenums.py --> <p role="cell">Placed cells, timing repairs included, <a href="v5-layout-notes.md#lock-layout-sign-off">fill 61.4% of the core</a>.</p><!-- src: docs/v5-layout-notes.md --></li>
</ul>

<a id="extras"></a>

The “Beyond PIO” extras buy room and a host that can be late. On the board, at most 27 of 37 transmitters decoded when fed word by word (Round 7d), and 36 of 37 with [whole messages waiting on the chip](#when-the-host-fell-behind) (Round 8). In [an exploratory test with a slowed host](../stranger/ABLATION-RESULTS.md#exploratory-a-slower-host), 7 of 20 programs passed without the extras and 20 of 20 with.

Small, slow protocols don’t need them. With wait timeouts, the CRC unit, the line decoder, half clocks and DMA switched off, agents wrote 20 programs for 8 small invented protocols and SQUISH. [All 20 programs passed the tests](../stranger/ABLATION-RESULTS.md) unaided, in nearly twice the code, and one was voided for breaking a file-access rule.

With [PIO-like instructions](../stranger/ABLATION-PIO-RESULTS.md) and 32 words per engine, 18 of 20 passed unaided and the other two worked with host help. A PIO block shares its 32 words among four machines, so only the two SQUISH senders would fit. I didn’t test fast protocols here. <!-- src: stranger/ROUND6B-RESULTS.md (36 of 37 from packet RAM and DMA; 19, 21 and 27 of 37 word by word); stranger/ABLATION-RESULTS.md, opening, The void, the size table, Exploratory: a slower host (1,000 clocks: 20 of 20 and 7 of 20); stranger/ABLATION-PIO-RESULTS.md, the arms table and One shared PIO block -->

<a id="hardware-and-area"></a>

## From the design to the layout

At **50 MHz**, every path met its setup time under my stricter checks.

![Metal layers above logic and memories.](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*Lifting the metal reveals the memories.*

<!-- src: info.yaml, docs/isa.md -->

<a id="what-is-claimed-and-how-it-is-checked"></a>

The layout [passed precheck](verification.md#records-behind-the-write-up) for Tiny Tapeout’s shuttle, a shared production run. With Tiny Tapeout’s template pad delays, [timing passed at 66 MHz](signoff-extra.md#clock). With its longer estimate, about 10 ns round trip, some cases miss. <!-- src: docs/v5-layout-notes.md, docs/signoff-extra.md sections Clock and 2 -->

A corner combines manufacturing conditions, voltage and temperature. With slow, typical and fast gate and wire delays, [data never shifted a pin edge](gl-claim.md) in the 17 qualifying programs. <!-- src: docs/v5-layout-notes.md, Corners; docs/gl-claim.md, Result (51 of 51; typical, slow and fast) -->

The wider chip tests [passed with gate delays](verification.md#claims-evidence-rerun) at each corner. I added wire delays at the typical corner alone. I skipped three long error-rate tests. With the memories timed, [one test failed](../test/silicon-checks/README.md) at slow and fast, as a synchroniser flip-flop went unknown in simulation. <!-- src: docs/verification.md, Claims, "The routed netlist runs the chip tests with cell delays"; docs/signoff-extra.md section 1 -->

A separate check [proved the final layout file matches the RTL](layout-eq.md#evidence), excluding memory contents.

### Will it work on the shuttle?

At higher speeds, longer pad delays and uneven clocks made some signals late. Data must stay steady before a clock edge for setup and afterwards for hold.

| Check | Result | Detail |
|---|---|---|
| Setup at 50 MHz | +1.399 ns | [Worst case](signoff-extra.md) over corners, pads and clock duty. <!-- src: docs/signoff-extra.md, Clock --> |
| Hold | +0.110 ns | [Fast corner](v5-layout-notes.md#lock-layout-sign-off), between registers. [A later sweep](../test/silicon-checks/README.md) passed. <!-- src: docs/v5-layout-notes.md, Lock layout sign-off --> |
| 60 MHz and 66 MHz | Misses | With Tiny Tapeout’s longer pad estimate, falling-edge paths [miss by 0.101 ns, then up to 0.8 ns](signoff-extra.md#2-static-timing-under-our-own-constraints). The board’s clock stops near 66 MHz. <!-- src: docs/signoff-extra.md section 2 and "60 MHz (local run)" --> |
| Memories | Mostly untimed | [Untimed](v5-layout-notes.md#lock-layout-sign-off) in most gate-level runs. [One later check](../test/silicon-checks/README.md) used my own timing model. Black boxes in the wiring check. <!-- src: docs/v5-layout-notes.md, Lock layout sign-off (Corners; DRC, LVS, antenna; Simulation) --> |
| Reset | No synchroniser | Synchronous inside. [200 of 200](signoff-extra.md#what-the-negative-input-hold-means) simulated releases worked, though simulation can’t show metastability. <!-- src: docs/signoff-extra.md; src/pe_core.v (rst_n used directly, no synchroniser) --> |
| Tiny Tapeout demo board | Not yet run | Its [loader](tt-demoboard.md) passed against a software stand-in. <!-- src: docs/tt-demoboard.md, Status --> |

<a id="what-it-does-not-do"></a>

## Limits

**No chip has been made.** I used simulation and an FPGA with its own memories.

**Timing proof**

The proof requires [these conditions](#what-it-leaves-out) and no branches or waits on data.
Each program’s own proof fixes its pins and clock divider. <!-- src: docs/certify-results.md, docs/judges.md -->
I [compared the original and rewritten half-clock models](verification.md#1-verification-matrix) for just a few clocks after reset.

A solver [certified 67 of 77 program configurations](certify-results.md) the [unproved timing tool](../formal/rule-binding/RESULTS-2026-12-18.md) accepted, with no counterexample in the rest. <!-- src: docs/certify-results.md -->

**Blind tests**

**One AI family, Claude,** wrote Round 5’s task sheets, hidden tests, transmitters and review. sigrok decoded the signals. In [a later round](../stranger/INDEP-RESULTS.md), GPT wrote ten protocols, their tests and the judge. GPT programs passed all ten, with GPT on both sides and slow, plain signalling. <!-- src: stranger/ROUND5-PREREG.md, Roles; stranger/ROUND5-RESULTS.md; stranger/INDEP-RESULTS.md, result and limits -->
Task writers could read decoder code and chose what to cover. The Z80 task had no address bus. DCF77 and Morse ran at 1 kHz and 10 kHz chip clocks. <!-- src: stranger/ROUND5-PREREG.md, Clock and lines 30-32; stranger/r5/z80/TASK.md; stranger/r5/dcf77/TASK.md; stranger/r5/morse/TASK.md -->
Earlier open-book rounds used the same 68 decoders, but the manual changed before Round 5. <!-- src: git diff 0b01aeb dfb53c22 -- docs/isa.md docs/programming.md (776 insertions, 511 deletions); stranger/ROUND3.md and stranger/ROUND4.md "Chip and manual" (pinned at 0b01aeb); stranger/ROUND5-DEVIATIONS.md (seal commit dfb53c22) -->

Judging [started late](../stranger/ROUND5-DEVIATIONS.md), after the random seed for the messages became public. I’d already frozen submissions. Test rig failures forced **reruns for three passes**. <!-- src: stranger/ROUND5-RESULTS.md -->

The checks [rejected 514 of 607 deliberately altered copies](../stranger/ROUND5-CONTROLS-RESULTS.md). Most others stayed within limits or preserved tested behaviour. **Six were wrong and still passed.** <!-- src: stranger/ROUND5-CONTROLS-RESULTS.md -->

Before the messages were known, a ruling let the host turn decoded numbers into names. GPT’s receivers for sigrok decoders scored **29 of 30**. [Literal readings](../stranger/XVENDOR-RESULTS.md#the-reviewers-decisions-and-the-literal-reading) give 24 of 30 or 23 of 30. <!-- src: stranger/XVENDOR-RESULTS.md, docs/judges.md -->

The 30 invented protocols each ran one way, half sent and half received, over up to four wires. Messages carried up to 128 data bits. Each wire needed at least 500 ns between changes. Receivers were told the message count and met no bad signal. <!-- src: stranger/INVENTED-PREREG.md, The envelope; stranger/INVENTED-RESULTS.md; stranger/invented/task_template_rx.md; stranger/results-invented/controls.txt -->

**TALLYHOP is one case**, with a reply window thousands of clocks wide. My agents wrote the test devices. I didn’t simulate gates or test malformed requests or early, late or invalid replies. <!-- src: stranger/DUPLEX-RESULTS.md, "What this does and does not show"; stranger/DUPLEX-DEVIATIONS.md -->

Some of the [64 real-world protocols](protocol-coverage.md#rules) needed **host help**.

**Board tests**

The agents who wrote the 37 transmitters could read sigrok’s code.

I ran CAN without transceivers and Ethernet over logic wires. USB missed electrical requirements.
The host [calculated some checksums and parity bits](#the-chips-job). <!-- src: docs/judges.md -->

**UART receive failed** at the highest tested rate. Four stray bytes arrived and the buffer overflowed once. I suspect [brief unwanted pin changes](uart-rx-limits.md) but can’t prove it.

**PS/2 remains a FAIL.** I hadn’t explained a lost keyboard command before the rerun. <!-- src: docs/lab-2026-12-14.md, docs/judges.md -->

Reloading the third engine took [five practice runs](../test/board/declarations/2026-12-14-swap3.md) and fixes to the checker and plan. <!-- src: docs/writeup.md, test/board/declarations/2026-12-14-swap3.md -->

**Layout checks**

Inputs changing near clock edges [could register one clock early](signoff-extra.md#what-the-negative-input-hold-means).
All [simulated timing violations](gl-slow66.md) occurred during reset or where external inputs enter clocked logic.

[PetriChip](https://github.com/jeddfadhley/petrichip) is my second entry, a separate design.

[Full limits and rerun rules](verification.md#4-known-limits) · [Blind tests and judging records](verification.md#blind-tests-rounds-and-counts)

<a id="records"></a>
<a id="everything-the-competition-asks-for"></a>
<a id="where-to-find-everything"></a>

[Competition requirements](asked-where.md) · [Instruction set](isa.md) · [Programming guide](programming.md) · [Board self-test](../test/board/2026-12-15-bringup/README.md)

## How I used AI

Claude Opus did most of the hardware, software, tests and proofs.

Claude Fable reviewed claims and proposed designs, while OpenAI’s GPT contributed to the RTL, timing, layout, proofs and much of this text. I’ve [listed their mistakes and the checks that caught them](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it).

## Check it yourself

Run these checks from the repository root in the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1).

| Check | Run | You should see |
| --- | --- | --- |
| 1. UART | `(cd sw && python3 hello_uart.py)` | `Hi` <!-- src: docs/writeup.md --> |
| 2. One-engine proof, with its own 17 controls | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` <!-- src: docs/writeup.md, docs/verification.md --> |
| 3. Clock comparison | `./reproduce.sh --only cosim -j4` | Pins match on 40 programs × 3,000 clocks. [CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) ran 1,000 × 20,000 <!-- src: docs/writeup.md, docs/site/sitenums.py --> |
| 4. Maple Bus decoder, earlier program | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` <!-- src: docs/writeup.md --> |
| 5. Decoders | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` <!-- src: docs/writeup.md --> |
| 6. UART timing | `(cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm)` | `not flagged (X = 7): data cannot move a pin write to another tick` <!-- src: docs/writeup.md, docs/verification.md --> |

The whole-chip proof, `formal/oblivious-chip-loop/run.sh`, printed `Theorem T (chip level, pad loop): PASS` after four and a half hours. <!-- src: formal/oblivious-chip-loop/RESULTS-2026-12-18.md, Times and verdict -->

## What I took away

The right bits aren’t enough. When each leaves matters just as much. A UART transmitter that branches on each bit turns a `7` into a `w`, yet a test message can arrive perfect. Checking was always the hardest part, because **if the data picks the path, it can pick the time too.** <!-- src: docs/judges.md, the branching UART transmitter (7 arrives as w); docs/site/play.js data -->
