# Submission summary

Chronium is a programmable protocol chip, designed for fabrication on Tiny Tapeout. It learns a new protocol when you load a short program. First, here’s the problem it was built for.

<!-- play -->

A short program sends one byte down a wire. It takes one path for a 1 and another for a 0, and the path for a 1 has one extra step. Send an `A` and an `A` arrives. Send a `7` and you get a `w`, with no error. In simulation, 37 of the 256 possible bytes arrive wrong.

**If the data picks the path, the data picks the time.** [Try it on the site](https://jeddfadhley.github.io/protocol-emulator-asic/judges.html).

<!-- /play -->

<a id="3-what-the-architecture-makes-possible"></a>

## A program with only one path

Chronium’s UART program never asks whether a bit is a 1 or a 0. One instruction puts the next bit on the pin, and the same steps run for every byte. The data decides whether the pin changes. The program decides when it can.

A Raspberry Pi Pico can do this too. It also has small programs that drive the pins, and Chronium’s engine [grew out of that design](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru). But when a message needs a checksum, or the other device goes quiet, the Pico’s processor often has to step in. I wanted the pin program to handle that itself. And I wanted to prove the timing.

![Two cards. On a Raspberry Pi Pico the pin program sends the bits, and the processor often handles a checksum or a device that does not reply. On Chronium the pin program can handle all three, and its timing can be proved](figures/wu-pico.svg)
*The same message on both. Each Chronium engine has a checksum unit and waits that can time out, so more of the protocol stays in one place.*

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)
*Three engines share the pins, a packet memory and a multiply unit. A host loads programs over SPI.*

## Can the data ever move an edge?

You could try every byte, but not every program. So a solver, a tool that checks every possible case, compared two runs of the whole chip. Both had the same program, host commands and outside signals. Only the data differed.

[One proof](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) covers every program whose branches and waits ignore the data. In those programs, data cannot move a pin write to another clock tick. Was the proof fooling itself? The agents broke it on purpose, and 53 of 53 broken versions failed.

A timing tool tells you whether your program follows the rule. Of the 48 shipped programs that drive pins, 17 do, and separate proofs cover **all 17**. The others can still work. The [timing table](timing-table.md) shows what can move each one, such as a wait for another device.

[The proof, step by step](verification.md#2-the-timing-guarantee-step-by-step) · [67 of 77 programs proved one by one](certify-results.md)

<a id="1-flexibility-protocols-nobody-here-chose"></a>

## Can it learn a protocol nobody here chose?

Maple Bus links a Sega Dreamcast to its controllers. Each message ends with a checksum made by an operation called XOR, and Chronium has no XOR instruction. What would you do, with only the manual?

An AI agent new to the project [programmed the checksum unit](../stranger/maple_bus-r5/handin.py) to do it instead. An outside decoder accepted the message.

That agent was one of 68, one for each raw-signal decoder in sigrok, an open-source toolkit. Each got a protocol, the manual and programming tools, with no example programs or decoder code. They could test on the Python simulation before handing in. A [public random draw](../stranger/ROUND5-PREREG.md#seed) set the test messages after the programs were handed in.

![One blind test, left to right: a fresh AI agent with the manual and programming tools writes a transmitter program. The program runs on the Python model, 68 of 68 decoded in Round 5, on the RTL, 66 of 68 in Round 5, and on an FPGA board, 36 of 37 in Round 8. sigrok's decoder must recover the message. Notes below: 65 of 68 pass every judge in Round 5. In Round 8 packet RAM and DMA carried send(); over USB the same 37 gave 19 in Round 6, 21 in Round 7c and 27 in Round 7d](figures/wu-blind-flow-r5.svg)
*All 68 programs decoded on the Python simulation and 66 on the chip design. One of those needed the host’s help, so 65 count, and the board’s 36 of 37 replays earlier tests’ transmitters from on-chip memory.*

Each result below sits beside the prediction I published before the test.

| Blind test | What the agents wrote | Passed | Predicted |
|---|---|---|---|
| [Transmitter test](../stranger/ROUND5-RESULTS.md) | Transmitters for all 68 sigrok decoders | 65 of 68 | 50 |
| [Receive test](../stranger/RECEIVE-RESULTS.md) | Receivers for 8 randomly chosen decoders | 8 of 8 | 3 |
| [GPT, a different AI family](../stranger/XVENDOR-RESULTS.md) | Receivers for 30 decoders | 29 of 30 | 17 |
| [Invented protocols](../stranger/INVENTED-RESULTS.md) | Programs for protocols invented for the test | Claude 27 of 30, GPT 23 of 30 | 21 and 19 |

<!-- round5-grid -->

*The transmitter test, one tile per decoder. Green tiles passed, pink tiles with a cross failed on the chip design, and the orange tile with a plus needed the host's help. The failing spi is a blind agent's program, not the shipped SPI program.*

<a id="2-which-protocols-are-demonstrated"></a>

## Does it work with real devices?

A Basys 3 FPGA board, a chip you can reconfigure, ran all nine competition protocols against real devices. The [lab log](lab-2026-12-14.md) records the failures alongside the reruns.

![Nine tiles, one per competition protocol, each with its peer device, a one-line result and one square per start in the 14 December test matrix. UART: transmit passed at all 3 rates; receive passed at the 2 lower rates and FAILed at 1.56 MBd. SPI: controller FAIL, then passed on rerun 2. I²C, USB and Ethernet: the devices answered on 10 Dec. JTAG: passed once scans were split. SWD: passed on the first run. PS/2: FAIL, then passed on rerun 2. CAN: transmit FAIL, then passed; receive passed.](figures/wu-nine-real.svg)
*Each square is one start in the 14 December test matrix. The I²C audio chip returned its ID and the values written to it.*

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png) ![The bench: the Basys 3 FPGA board on a desk, wired through a breadboard to a USB-C plug with bare wires that goes into the Mac behind it](media/board/usb-keyboard-mac-poster.jpg)
*Chronium [typed this into a Mac](media/board/usb-keyboard-mac.mp4) as a USB keyboard.*

In simulation, programs for [64 real-world protocols](protocol-coverage.md) passed their tests on the chip design, some with help from the host. The project’s own programs cover 27 of them, and blind agents’ programs added the rest.

The board also replayed 37 transmitters from earlier blind tests. When the host fed them one word at a time, some ran out of data mid-message, and [21 of 37 decoded](lab-2026-12-14.md#round-7c). In [the run fed from on-chip memory](../stranger/ROUND6B-RESULTS.md), 36 of 37 decoded.

## If you change one program, do the others notice?

On the board, one engine sent UART while another sent SPI. The third switched 20 times between I²C and WS2812, a protocol for LEDs. A separate board timed every UART byte and SPI clock period.

Every interval [stayed within 10 ns of its mean](../test/board/2026-12-14-lab/swap3/verdict.json), one sample of the checker.

<a id="4-how-it-was-built-and-verified"></a>
<a id="4-how-it-was-built-and-checked"></a>

## Will the finished layout do the same?

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)
*The signed-off layout, drawn from the final file: three engines and four memory blocks.*

The proof covers the chip design, but a factory builds from the layout. So the agents simulated signal delays in the [layout](v5-layout-notes.md#lock-layout-sign-off), which passed the Tiny Tapeout precheck. Every setup check passes at [50 MHz](signoff-extra.md) under the project’s own timing constraints. Before that, they compared the chip design with a Python simulation on every clock cycle.

| Claim | Record |
|---|---|
| Blind programs work | [Procedure](../stranger/ROUND5-PREREG.md#procedure), [programming time](../stranger/ROUND5-EFFORT.md) |
| Programs keep time | [First run](ni-all-results.md), [follow-up plan](../formal/niall2/PRENOTE.md), [follow-up results](ni-all2-results.md) |
| Swapping programs preserves timing | [Amended plan](../test/board/declarations/2026-12-14-swap3.md), [measurements](../test/board/2026-12-14-lab/swap3/README.md) |

<a id="what-is-weak"></a>

## Limits

- **No silicon.** Every result comes from simulation, proofs, layout checks or the design on an FPGA, with FPGA memories in place of the chip’s.
- **AI independence.** One AI family set the blind tasks, wrote the programs and judged its own work. A different family joined only in later rounds. GPT’s 29 of 30 follows a ruling made before the test messages were drawn. It lets the host turn a decoded number into a name. A [literal reading](../stranger/XVENDOR-RESULTS.md#the-reviewers-decisions-and-the-literal-reading) of the rule gives 24 of 30.
- **Blind-test checks.** Judging of the transmitter test ran three days late, and three passes needed a rerun after a fault in the test rig. The checks [rejected 514 of 607](../stranger/ROUND5-CONTROLS-RESULTS.md) deliberately altered copies. Of the 93 accepted, most stayed within the task’s limits or changed nothing that was judged. Six were wrong and still passed.
- **Board tests.** CAN and Ethernet ran over logic wires, and USB missed electrical requirements. The host built CAN checksums, USB descriptors and Ethernet frames. The board run fed from on-chip memory counts separately. It reused programs whose authors could read the decoder code. The counted engine-swap run followed five trial runs and a fix to the checker.
- **PS/2 remains a FAIL.** The first counted run failed and the passing rerun fixed only one of two faults.
- **Timing proof.** The proof for every program leaves out the multiply unit, outside circuits that echo an output, the SPI port’s serial timing and the memories. It covers the chip design, not delays in the finished layout. Each per-program proof uses a single pin map and clock divider 0. Ten programs the tool accepts are unresolved, with no proof and no counterexample. For every instruction, the toolchain’s check [matches the proved rule](../formal/rule-binding/RESULTS-2026-12-18.md). The timing tool’s code for whole programs is tested, not proved.
- **Input timing.** The layout [misses the hold check](signoff-extra.md#what-the-negative-input-hold-means) for an input that changes exactly at a clock edge. Each data input passes through a synchroniser, so the change lands at most one clock early.

<a id="5-how-ai-was-used"></a>

## How AI was used

I set the goals, made the design decisions, wrote the predictions and ran the board tests. The agents wrote all the code. The [AI usage page](ai-usage.md) lists their contributions, mistakes and the checks that caught them.

<a id="everything-the-competition-asks-for"></a>

## Where to find everything

Each link leads to evidence or to a test you can repeat.

| To find | Open |
|---|---|
| Competition requirements | [Write-up](writeup.md), [requirements and answers](asked-where.md) |
| Writing a program | [Instruction set](isa.md), [programming guide](programming.md) |
| Evidence and limits | [Checks](verification.md#1-verification-matrix), [layout proof excluding memory contents](layout-eq.md#evidence), [full limits](verification.md#4-known-limits) |
| Repeating a test | [Commands](writeup.md#check-it-yourself), [verification](verification.md), [board self-test](../test/board/2026-12-15-bringup/README.md) |
