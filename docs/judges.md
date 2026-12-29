# Why Chronium?

Chronium is my chip for the Jane Street × Tiny Tapeout competition. A protocol is the set of rules two devices use to talk, and Chronium learns a new one when you load a short program.

<!-- video -->

Could a chip run a protocol invented after its design was frozen? Try one below, then see how transmitters for 68 published signal decoders did. After that, watch a timing fault turn a `7` into a `w`, and see how Chronium checks for it.

<!-- play -->

Flexibility is the competition’s main question, so I invented [SQUISH](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/inv-squish/SPEC.md) on the 20th of December, 11 days after I froze the design.

SQUISH sends data down one wire as the gaps between flips. The first gap lasts 12 units of 100 ns. Each 1 makes the next gap one unit longer, and each 0 one unit shorter, so the wire’s rhythm follows the data. When a gap reaches 8 or 16 units, the next one snaps back to 12, and that snap carries no data.

The toy shows the rules in your browser. I tested the agents’ programs separately in simulation. [Try SQUISH on the site](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html#play-0).

SQUISH isn’t meant to be practical. In fact, it’s pretty terrible: it has no checksum, and its speed changes with every bit. It’s a good test because it was new, so the agents had no existing program to copy. They had to keep a running count, check its limits and let the data set the timing.

Fresh Claude and GPT agents that had never seen Chronium each got the manual and the tools. Each wrote a transmitter or a receiver, and handed in once. [All four passed](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/SQUISH-RESULTS.md) in simulation, on the chip model and on its hardware design. I had predicted both transmitters and one receiver would pass.

The judge allowed each symbol 20 ns either way, one cycle of the chip’s 50 MHz clock. It rejected every deliberately broken or damaged signal. An AI reviewer found no host help, meaning the computer that loads the programs did none of the protocol’s work.

Four programs for one protocol make a case, not a rate. My text left 11 cases open, and Claude agents [settled them](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/SQUISH-DEVIATIONS.md) in the full rules. I know the chip, so SQUISH could suit it without my meaning it to.

<!-- /play -->

<a id="3-what-the-architecture-makes-possible"></a>
<a id="1-flexibility-protocols-nobody-here-chose"></a>
<a id="2-which-protocols-are-demonstrated"></a>
<a id="4-how-it-was-built-and-verified"></a>
<a id="4-how-it-was-built-and-checked"></a>
<a id="what-is-weak"></a>
<a id="limits"></a>
<a id="5-how-ai-was-used"></a>
<a id="how-ai-was-used"></a>
<a id="everything-the-competition-asks-for"></a>
<a id="where-to-find-everything"></a>
<a id="that-was-one-program-here-are-68-more"></a>
<a id="that-was-one-protocol-here-are-68-more"></a>

## I tested transmitters against 68 signal decoders

A decoder turns a recorded signal into messages or measurements. I used sigrok, an open-source toolkit. AI agents wrote transmitters for all 68 raw signal decoders in the version I used. Each agent got the manual, the tools and a task sheet for one decoder.

The host could pass on each message’s fields, but do no protocol work. To pass, each transmitter’s messages had to reach sigrok within timing limits, in simulation.

<!-- round5-grid -->
*Of the 68 transmitters, 65 passed (green). Two failed in hardware simulation (pink crosses) and one needed host help (orange plus).*

My two test benches started the pins at different levels. When I [matched the reset settings](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/ROUND5-STRAP-FOLLOWUP-RESULTS.md), both SPI and Wiegand, the grid’s door reader, passed. I kept the original grades.

The `spi` program that failed was a blind submission, separate from the SPI program that ships with the project.

### 30 protocols invented after the freeze

The agents might have remembered published protocols. After I froze the design, Claude sessions unfamiliar with Chronium [invented new ones](writeup.md#protocols-nobody-had-published).

A public draw picked 30 one-way protocols, 15 to send and 15 to receive. In simulation and without host help, Claude agents passed 27 of the 30 tasks and GPT agents passed 23. Both passed all 15 sending tasks. The same tests rejected 531 of 533 control signals that were broken, damaged or carried the wrong message.

On the three protocols Claude couldn’t solve unaided, both teams’ receivers worked with host help. So [all 30 protocols had a working program](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/stranger/INVENTED-RESULTS.md#shared-misses) in simulation.

Send [a CAN frame](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=can) or [LED colours](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=ws2812), then load the Sega Dreamcast’s [Maple Bus](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html?preset=maple) program into the same simulated chip.

<!-- play2 -->

### A timing fault, and the check for it

Those tests ask whether the right bits arrive. Most protocols also need each bit on time. Here’s how a delay can change the character you receive.

UART sends a character down one wire. The transmitter pulls the wire low for a start bit. Then come eight data bits, lowest first, and a high stop bit. The receiver uses its own clock to read the wire at set times after the start bit, once per bit.

Here’s a UART transmitter that branches on each bit. Send an `A` and you get an `A`. Send a `7` and you get a `w`, with no warning. In simulation, the receiver misreads 37 of the 256 possible bytes.

The transmitter takes one path for a 1 and another for a 0. Each 1 takes an extra tick of the clock to jump over the code for a 0. The delays add up until the receiver sees the previous bit again. **If the data picks the path, it can pick the time too.**

The instruction that drives the wire high takes one tick, plus the delay in brackets beside it, `[4]`. Change that to `[3]`, and the hold drops from five ticks to four, making up for the jump. Now every byte arrives intact. But each new protocol needs a new program with its own paths to count.

Chronium’s UART program takes the same path for a 1 and a 0. It copies the bit straight to the pin where the wire connects. The bit decides whether the pin changes, and the program decides when it can.

One path isn’t my idea. PIO, the pin engine in the Raspberry Pi Pico, can send UART this way, and [Chronium’s engine grew out of it](writeup.md#what-do-people-use-today). Chronium adds a timing check on top.

It also adds room. Each engine holds 512 instructions and has its own CRC unit, line decoder and wait timeouts. A PIO program can do those jobs itself, and [small, slow protocols didn’t need the extras](writeup.md#extras). <!-- src: docs/isa.md, Overview; stranger/ABLATION-RESULTS.md; stranger/ABLATION-PIO-RESULTS.md -->

Chronium’s timing tool points to the line at fault in the original transmitter and passes your fix. Your fix still branches on the bit, so the timing proof doesn’t cover it. **That’s timing you can check before you send.** I compared runs with the same host commands and the same signals on pins the program waits for. For the 17 shipped programs the tool passes, a maths tool called a solver [proved data can’t move a pin write](ni-all2-results.md).

The fault can also hide. I slowed the original transmitter from 8 ticks per bit to 14, and all 256 bytes arrived intact. A receiver whose clock runs 2% fast looks a little earlier and misreads 36.

<!-- /play2 -->

## How do I know it keeps time?

Each instruction that completes takes exactly the time written beside it, plus any waiting. That’s [proved for one engine](verification.md#pin-timing-is-fixed-by-the-program), a small processor that runs a pin program. A second proof covers the whole chip, for any program that never branches or waits on data. Of my 48 pin programs, 17 never branch or wait on message data, so that data cannot move a pin write to another clock tick. Solvers proved each, including UART transmit and SPI controller. The other seven competition protocols let the bus, a length or the data set their timing, and the tool shows where. Proofs cover the chip's hardware description up to its pad signals, within stated limits. [How the proof works](writeup.md#how-the-proof-works) · [What it leaves out](writeup.md#limits). SQUISH’s data sets its timing by design, so these proofs don’t cover it.

<!-- proof-break -->

Agents deliberately weakened the proof’s rules and assumptions. The solver [caught **53 of 53** such changes](writeup.md#would-it-notice-a-fault).

I ran Chronium on an FPGA, a reprogrammable chip. It [exchanged data with real devices](writeup.md#measured-on-an-fpga-board) over all nine competition protocols. PS/2’s counted run failed, so that isn’t nine passes.

## What isn’t shown yet

- No chip has been made yet.
- [UART receive failed](uart-rx-limits.md) at the highest rate I tested.
- [PS/2 still counts as a failure](writeup.md#measured-on-an-fpga-board) because I hadn’t explained a lost keyboard command before the rerun.
- The timing tool has been tested, but there’s no proof it always works.
- Ten receivers for invented protocols needed their host computers to build lookup tables.

[Read the full limits](writeup.md#limits).

## Where next?

| To find | Open |
|---|---|
| How it works | [The write-up](writeup.md) builds that UART program one tick at a time, then explains the proof. |
| Where it stops | [Every limit](writeup.md#limits), including the failures |
| The competition entry | [Requirements and answers](asked-where.md), [how AI was used](ai-usage.md) |
| Your own program | [Playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html), [instruction set](isa.md), [programming guide](programming.md) |
