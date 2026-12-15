# Submission summary

Chronium is a programmable protocol chip, designed for fabrication on Tiny Tapeout. A protocol sets the rules for how devices exchange signals. A fixed circuit cannot learn a new protocol, but Chronium learns one when you load a short program over a connection called SPI. A program can be written so that its instructions set the moments when a pin can change. The data then only decides whether it does. Three small processors called engines each run their own program.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)
*Three engines share the pins, a packet memory and a multiply unit. A host loads programs over SPI.*

Sections 1 to 4 follow the judging criteria in order.

**What is new here.** In a blind test, AI agents new to the project wrote transmitters, programs that send signals, for 68 decoders nobody here chose. On the first attempt, **65 of 68** passed every check in simulation. In those programs, the host computer did none of the protocol work.

A late signal can make a device read the wrong bit. Proofs show that data cannot shift the timing in 17 of the 48 programs that drive pins. On an FPGA, a chip you can reconfigure, Chronium exchanged signals with real devices over all nine competition protocols. Three protocols also ran at once, and swapping one left the others on schedule.

## 1. Flexibility: protocols nobody here chose

To avoid picking easy protocols, the test covered every decoder for raw signals in sigrok, an open-source toolkit. Each decoder reads signals and reports the message it sees.

In the blind test called [Round 5](../stranger/ROUND5-RESULTS.md), each agent received a protocol, the manual and programming tools. The agents saw no example programs or decoder code. A [public random draw](../stranger/ROUND5-PREREG.md#seed) set the test messages after the agents submitted their programs. Each program had to run unchanged on the simulated chip design. It also had to meet the timing limits and send a message the decoder could read.

![One blind test, left to right: a fresh AI agent with the manual and programming tools writes a transmitter program. The program runs on the Python model, 68 of 68 decoded in Round 5, on the RTL, 66 of 68 in Round 5, and on an FPGA board, 36 of 37 in Round 8. sigrok's decoder must recover the message. Notes below: 65 of 68 pass every judge in Round 5. In Round 8 packet RAM and DMA carried send(); over USB the same 37 gave 19 in Round 6, 21 in Round 7c and 27 in Round 7d](figures/wu-blind-flow-r5.svg)
*Round 5’s programs ran on a Python simulation of the chip and on the chip design. Transmitters from earlier rounds also ran on an FPGA board. A sigrok decoder then checked the signal from every run.*

Each result below sits beside the prediction I published before the test.

| Blind test | What the agents wrote | Passed | Predicted |
|---|---|---|---|
| [Round 5](../stranger/ROUND5-RESULTS.md) | Transmitters for all 68 sigrok decoders | 65 of 68 | 50 |
| [Receive test](../stranger/RECEIVE-RESULTS.md) | Receivers for 8 randomly chosen decoders | 8 of 8 | 3 |
| [GPT, a different AI family](../stranger/XVENDOR-RESULTS.md) | Receivers for 30 decoders | 29 of 30 | 17 |
| [Invented protocols](../stranger/INVENTED-RESULTS.md) | Programs for protocols invented for the test | Claude 27 of 30, GPT 23 of 30 | 21 and 19 |

<!-- round5-grid -->

*Round 5, one tile per decoder. Green tiles passed, and pink tiles with a cross failed on the chip design. The orange tile with a plus needed the host's help. The failing spi is a blind agent's program, not the shipped SPI program.*

The [Maple Bus transmitter](../stranger/maple_bus-r5/handin.py) needed a checksum, a value that helps detect errors. Maple Bus calculates it by combining bytes with an operation called XOR. Chronium lacks that instruction, so the agent programmed the engine’s checksum unit to perform it. The decoder accepted the result.

## 2. Which protocols are demonstrated

In simulation, programs for [64 real-world protocols](protocol-coverage.md) passed their tests on the chip design, some with help from the host. The project’s own programs cover 27 of them, and blind agents’ programs added the rest. On a Basys 3 FPGA board, Chronium exchanged signals with real devices over all nine competition protocols. The [lab log](lab-2026-12-14.md) records failures alongside reruns.

![Nine tiles, one per protocol in the brief, each with its peer device, a one-line result and one square per 14 December run of record. UART, XIAO RP2040 and CP2102: transmit passed at all 3 rates; receive passed at the 2 lower rates and FAILed at 1.56 MBd; runs: harness fault, harness fault, harness fault, pass (two host-link timeouts and one board unplugged from USB). SPI, Pico: controller FAIL, then passed on rerun 2; harness fault, FAIL, pass, pass. I²C, SGTL5000 and RP2040: both devices answered (10 Dec). USB, a Mac: typed into a Mac (10 Dec). Ethernet, XIAO: lwIP answered 10 of 10 pings (10 Dec). JTAG, ESP32: passed once scans were split; pass, FAIL, FAIL, FAIL, pass. SWD, RP2040: port IDs and a boot ROM word, first run; pass. PS/2, PIC24 bridge: FAIL (typo, LED errors), passed on rerun 2; harness fault, FAIL, pass. CAN, Teensy FlexCAN and TI C2000: transmit FAIL, then passed; receive passed from a Teensy and from a C2000; FAIL, FAIL, FAIL, pass, FAIL, FAIL, pass, pass, pass.](figures/wu-nine-real.svg)
*The nine competition protocols, each on a real device. Each square is one counted run on 14 December. The I²C audio chip returned its ID and the values written to it.*

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png) ![The bench: the Basys 3 FPGA board on a desk, wired through a breadboard to a USB-C plug with bare wires that goes into the Mac behind it](media/board/usb-keyboard-mac-poster.jpg)
*Chronium [typed this into a Mac](media/board/usb-keyboard-mac.mp4) as a USB keyboard. The bench is on the right. The board drives the USB data wires at low speed, 1.5 Mbit/s.*

The board also replayed transmitters from earlier blind tests. When the host fed them one word at a time, some ran out of data mid-message. In Round 7c, 21 of 37 decoded. In [Round 8](../stranger/ROUND6B-RESULTS.md), recorded as Round 6B, the chip’s own memory fed the data, and 36 of 37 decoded.

## 3. What the architecture makes possible

**It keeps time.** If a program takes a different path for each bit value, one path may take longer. A timing tool looks for programs where data cannot change which instructions run or how long they wait. Of the 48 programs that drive the chip’s pins, the tool found 17 with fixed timing.

In those programs, the instructions set the moments when a pin can change. The data determines whether it does. A mathematical proof [establishes this rule](verification.md#2-the-timing-guarantee-step-by-step) for the chip design. Separate proofs cover **all 17** programs, including the UART transmitter and SPI controller. The [timing table](timing-table.md) shows why the tool flags each of the others.

**Three protocols at once.** On the board, one engine sent UART while another sent SPI. The third switched 20 times between I²C and WS2812, a protocol for LEDs. A separate board measured every UART byte and SPI clock period. Neither stream [shifted by one cycle of the chip’s clock](../test/board/2026-12-14-lab/swap3/verdict.json).

<a id="4-how-it-was-built-and-verified"></a>

## 4. How it was built and checked

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)
*The signed-off layout, drawn from the final file: three engines and four memory blocks.*

The AI agents that built Chronium wrote a Python simulation of the chip and compared it with the chip design on every clock cycle. They simulated signal delays in the [layout](v5-layout-notes.md#lock-layout-sign-off), which passed the Tiny Tapeout precheck. The project’s own timing checks pass at [50 MHz](signoff-extra.md).

| Claim | Check | Record |
|---|---|---|
| Blind programs work | Decode the signals and check timing on the simulated design | [Procedure](../stranger/ROUND5-PREREG.md#procedure), [programming time](../stranger/ROUND5-EFFORT.md) |
| Programs keep time | Prove the timing rule separately for each program | [First run](ni-all-results.md), [follow-up plan](../formal/niall2/PRENOTE.md), [follow-up results](ni-all2-results.md) |
| Swapping programs preserves timing | Time every UART byte and SPI clock period on a separate board | [Amended plan](../test/board/declarations/2026-12-14-swap3.md), [measurements](../test/board/2026-12-14-lab/swap3/README.md) |

<a id="what-is-weak"></a>

## Limits

- **No silicon.** No chip has been made, so results come from simulation or from the design on an FPGA, with FPGA memories in place of the chip’s.
- **AI independence.** One AI family set the blind tasks, wrote the programs and judged its own work. A different family joined only in later rounds.
- **Round 5 checks.** Judging ran three days late, and three passes needed a rerun after a fault in the test rig. The checks [rejected 514 of 607](../stranger/ROUND5-CONTROLS-RESULTS.md) deliberately altered copies. Most accepted copies stayed within the task’s limits or changed nothing that was judged. Six were wrong and still passed.
- **Board tests.** CAN and Ethernet ran over logic wires, and USB missed electrical requirements. The host built CAN checksums, USB descriptors and Ethernet frames. Round 8 counts separately and reused programs whose authors could read the decoder code. The counted engine-swap run followed five trial runs and a fix to the checker.
- **PS/2 remains a FAIL.** The first counted run failed and the passing rerun fixed only one of two faults.
- **Timing proof.** Each proof covers one program in one configuration. The timing tool that selects those programs has been tested but remains unproved.

<a id="5-how-ai-was-used"></a>

## How AI was used

I set the goals, made the design decisions, wrote the predictions and ran the board tests. The agents wrote all the code. The [AI usage page](ai-usage.md) lists their contributions, mistakes and the checks that caught them.

<a id="everything-the-competition-asks-for"></a>

## Where to find everything

Each link below leads to the evidence or to a way to repeat a test.

| To find | Open |
|---|---|
| How Chronium meets the competition requirements | [Write-up](writeup.md), [requirements and answers](asked-where.md) |
| How to write a program | [Instruction set](isa.md), [programming guide](programming.md) |
| Evidence and limits | [Checks](verification.md#1-verification-matrix), [layout proof excluding memory contents](layout-eq.md#evidence), [full limits](verification.md#4-known-limits) |
| How to repeat a test | [Commands](writeup.md#check-it-yourself), [verification](verification.md), [board self-test](../test/board/2026-12-15-bringup/README.md) |
