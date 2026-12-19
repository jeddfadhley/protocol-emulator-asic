# Submission summary

Chronium is a programmable protocol chip, designed for fabrication on Tiny Tapeout. A protocol sets the rules for how devices exchange signals. A fixed circuit cannot learn a new protocol, but Chronium learns one when you load a short program. A late signal can make a device read the wrong bit. In Chronium, a program can be written so that its instructions set the moments when a pin can change. The data then only decides whether it does. Three small processors called engines each run their own program.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)
*Three engines share the pins, a packet memory and a multiply unit. A host loads programs over SPI.*

Sections 1 to 4 follow the judging criteria in order.

**What is new here.** In a blind test, AI agents new to the project wrote transmitters, programs that send signals, for 68 decoders nobody here chose. The agents could test on the Python simulation before submitting. Of the first submissions, **65 of 68** passed every check in simulation. In those programs, the host computer did none of the protocol work.

Proofs show that data cannot shift the timing in 17 of the 48 programs that drive pins. On an FPGA, a chip you can reconfigure, Chronium exchanged signals with real devices over all nine competition protocols. Three protocols also ran at once, and swapping one left the others on schedule. No chip has been made, and the [limits](#what-is-weak) are below.

## 1. Flexibility: protocols nobody here chose

To avoid picking easy protocols, the test covered every decoder for raw signals in sigrok, an open-source toolkit. Each decoder reads signals and reports the message it sees.

In the main blind test, called [Round 5](../stranger/ROUND5-RESULTS.md), each agent received a protocol, the manual and programming tools, with no example programs or decoder code. A [public random draw](../stranger/ROUND5-PREREG.md#seed) set the test messages after the agents submitted their programs. Each program had to run unchanged on the simulated chip design, meet the timing limits and send a message the decoder could read.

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

The [transmitter](../stranger/maple_bus-r5/handin.py) for Maple Bus, the Sega Dreamcast’s controller link, needed a checksum built with an operation called XOR. Chronium lacks that instruction, so the agent programmed the engine’s checksum unit to perform it. The decoder accepted the result.

## 2. Which protocols are demonstrated

In simulation, programs for [64 real-world protocols](protocol-coverage.md) passed their tests on the chip design, some with help from the host. The project’s own programs cover 27 of them, and blind agents’ programs added the rest. A Basys 3 FPGA board ran all nine competition protocols against real devices, and the [lab log](lab-2026-12-14.md) records failures alongside reruns.

![Nine tiles, one per competition protocol, each with its peer device, a one-line result and one square per start in the 14 December test matrix. UART: transmit passed at all 3 rates; receive passed at the 2 lower rates and FAILed at 1.56 MBd. SPI: controller FAIL, then passed on rerun 2. I²C, USB and Ethernet: the devices answered on 10 Dec. JTAG: passed once scans were split. SWD: passed on the first run. PS/2: FAIL, then passed on rerun 2. CAN: transmit FAIL, then passed; receive passed.](figures/wu-nine-real.svg)
*Each square is one start in the 14 December test matrix. The I²C audio chip returned its ID and the values written to it.*

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png) ![The bench: the Basys 3 FPGA board on a desk, wired through a breadboard to a USB-C plug with bare wires that goes into the Mac behind it](media/board/usb-keyboard-mac-poster.jpg)
*Chronium [typed this into a Mac](media/board/usb-keyboard-mac.mp4) as a USB keyboard.*

The board also replayed transmitters from earlier blind tests. When the host fed them one word at a time, some ran out of data mid-message, and [21 of 37 decoded](lab-2026-12-14.md#round-7c). In [the board run fed from on-chip memory](../stranger/ROUND6B-RESULTS.md), 36 of 37 decoded.

## 3. What the architecture makes possible

**It keeps time.** If a program takes a different path for each bit value, one path may take longer. A timing tool looks for programs where data cannot change which instructions run or how long they wait. Of the 48 programs that drive the chip’s pins, the tool found 17 with fixed timing.

A mathematical proof [shows for the chip design](verification.md#2-the-timing-guarantee-step-by-step) that data cannot move a pin change in such programs. It compares two runs with the same host commands and outside signals. Separate proofs cover **all 17** programs, including the UART transmitter and SPI controller. The [timing table](timing-table.md) shows why the tool flags each of the others.

[One more proof](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md) covers every program at once, on the whole chip. If a program follows the rule behind the toolchain’s check, data cannot move its pin writes, even when the chip reads back its own outputs. To test that proof, the agents broke it on purpose, and 53 of 53 broken versions failed.

The tools also build a proof for each program the timing tool accepts, anywhere in the repository. Of those, [67 of 77](certify-results.md) are proved, each on one engine. The rest are unresolved, and none is refuted. The proved ones include all 23 in the project’s own software folder. Those are the 17 above and six test or proposed programs.

**Three protocols at once.** On the board, one engine sent UART while another sent SPI. The third switched 20 times between I²C and WS2812, a protocol for LEDs. A separate board measured every UART byte and SPI clock period. Every interval [stayed within 10 ns of its mean](../test/board/2026-12-14-lab/swap3/verdict.json), one sample of the checker.

<a id="4-how-it-was-built-and-verified"></a>

## 4. How it was built and checked

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)
*The signed-off layout, drawn from the final file: three engines and four memory blocks.*

The AI agents that built Chronium wrote a Python simulation of the chip and compared it with the chip design on every clock cycle. They simulated signal delays in the [layout](v5-layout-notes.md#lock-layout-sign-off), which passed the Tiny Tapeout precheck. Every setup check passes at [50 MHz](signoff-extra.md) under the project’s own timing constraints.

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
