<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a programmable protocol chip that keeps time

A program can send the right bits in the right order and still garble a message. On a serial link called UART, the receiver reads the wire at regular intervals. If the sender takes a longer path through its code for some bits, they can arrive too late.

Chronium is a programmable protocol chip designed for fabrication on Tiny Tapeout. A protocol tells devices how and when to talk to each other. To teach Chronium a new one, you load a program.

In a Chronium program, the instructions set the moments when a pin can change. The data only decides whether it does. Proofs show this for [17 of the 48 programs that drive pins](ni-all2-results.md).

Could a stranger teach it a protocol nobody had planned for? Fresh AI agents tried, with just a manual and programming tools. In simulation, **[65 of 68 transmitters](../stranger/ROUND5-RESULTS.md) passed on the first attempt**.

On a board built around a reprogrammable chip called an FPGA, Chronium ran **three protocols at once**. Swapping one of them 20 times did not shift the others by a clock cycle.

The [submission summary](judges.md) gives the evidence in five minutes, and the [limits](#limits) are below.

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*Each rise or fall of the signal is called an edge. Above, testing each bit before sending it can delay an edge. Below, changing the byte in Chronium’s UART program removes edges without shifting the others.*

<a id="can-it-run-protocols-nobody-wrote-for-it"></a>

## Can it learn a new protocol?

One blind agent was assigned a protocol called Maple Bus. Its [transmitter](../stranger/maple_bus-r5/handin.py) has to combine every byte of a message using an operation called XOR. The result is a checksum, a value the receiver uses to check the message.

Chronium has no XOR instruction. The agent spotted a way around that and programmed Chronium’s checksum unit to do the XOR instead. The decoder, which reads the signal back as data, [accepted the result](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt).

### What the agents could see

Maple Bus was part of a blind test called [Round 5](../stranger/ROUND5-PREREG.md#procedure). Each agent got a manual, programming tools and one assignment, with no memory of the project and no example programs.

The assignments came from sigrok, a toolkit for analysing recorded signals. Each agent wrote a transmitter for one of its 68 raw logic decoders without seeing the decoder’s source code.

To pass, the signal had to meet timing limits and decode in sigrok. The program also had to run unchanged on the Verilog description of the chip’s hardware, or RTL.

I predicted 50 passes and published that prediction before the test. In all, 65 of 68 passed without help from the host computer. Two of the others failed on the RTL. The last one needed the host’s help. The [median programming session](../stranger/ROUND5-EFFORT.md) took `8.3 minutes`.

<a id="not-only-protocols"></a>

Some decoders simply measure signals, so a decoder count isn’t a protocol count. Across the project, [64 real-world protocols run on the RTL](protocol-coverage.md#rules), some with help from the host. [Later tests](verification.md#blind-tests-rounds-and-counts) included receivers and protocols invented for the occasion.

## How it works

Chronium has three small processors called engines, each running a program from its own memory. The host loads the programs over a serial link called SPI, then starts the engines.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

The [instructions](isa.md) follow the RP2040’s programmable input/output system, or PIO. An engine can set a pin high or low, send a bit or jump to another instruction.

Each engine has its own checksum unit, the hardware behind the Maple Bus trick. An engine can therefore check and acknowledge a CAN message, called a frame, on its own. Beyond PIO, Chronium adds the checksum units, a shared packet memory, receive decoders and wait timeouts. The [comparison with PIO](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru) lists the rest.

<a id="two-protocols-at-once"></a>

### Three protocols at once

The engines share packet RAM, a memory where whole messages can wait. Direct memory access, or DMA, moves data between that memory and the engines. An engine can send an entire frame without the host stepping in between bytes.

On the FPGA board, DMA fed one engine sending UART and another sending SPI. The third engine was reloaded 20 times, alternating between the WS2812 protocol for LEDs and I²C.

A separate board timed every UART byte and every SPI period throughout the swaps. Neither stream [shifted by a clock cycle](../test/board/2026-12-14-lab/swap3/verdict.json).

### Counting out a byte

Here’s the [UART transmitter](../sw/programs/uart_tx.pasm) from the lower trace. The wire starts high and the counter `X` starts at seven. Each instruction takes one tick, a unit of time lasting a whole number of chip clock cycles. Square brackets add extra ticks, and an instruction can also wait for data.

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

The instruction that pulls the wire low takes one tick, then waits seven more. That gives the start bit eight ticks. Inside the loop, sending a bit takes one tick and the jump takes seven including its delay. The jump tests only the counter, so every byte follows the same path.

The stop bit lasts eight ticks too, counting the instructions that reset the counter and fetch the next byte. If that byte arrives late, `pull` waits with the line high.

The assembler translates the program into instructions and prints a [timing table](timing-table.md). Try changing the byte in the [UART playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html) to see which edges disappear.

## Does it keep time?

Imagine two copies of Chronium running the same program with different data. At the same tick, one copy might keep a pin high while the other pulls it low. Can changing the data move the write itself to another tick?

The assembler’s [timing tool](timing-soundness.md) looks for programs whose writes stay on schedule. It passed 17 of the 48 programs that drive pins, so they carry the timing guarantee. The tool itself is tested but unproved, so each program it picked was checked separately on the RTL. Each proof covers one configuration, every pair of data streams and runs of any length.

The [first run](ni-all-results.md) proved the claim for nine programs and left eight undecided. The agents tailored a [second attempt](ni-all2-results.md) to those eight, following a [plan](../formal/niall2/PRENOTE.md) published before the run. They supplied extra facts to help the proof software, which had to prove those facts too. This time all eight proofs succeeded.

The proofs cover UART transmit and, on the second attempt, the SPI controller. In the other competition protocols, the data or the host’s command can change the timing. For example, I²C can stretch a clock pulse, and PS/2 follows the device’s clock. Those programs get [timing tests](../sw/tests/TIMING-ALL72-RESULTS.md) and checks against [published specifications](spec-judges.md).

<a id="named-protocols"></a>
<a id="the-nine-protocols-in-the-brief"></a>
<a id="a-scope-and-real-devices-10-december"></a>

## Measured on an FPGA board

Chronium hasn’t been fabricated. A Basys 3 FPGA board ran the same RTL, with the FPGA’s memories standing in for the chip’s. It exchanged data with real devices over all nine competition protocols.

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Chronium [typed this into a Mac](media/board/usb-keyboard-mac.mp4) by acting as a USB keyboard.*

![Nine tiles, one per protocol in the brief, each with its peer device, a one-line result and one square per 14 December run of record. UART, XIAO RP2040 and CP2102: transmit passed at all 3 rates; receive passed at the 2 lower rates and FAILed at 1.56 MBd; runs: harness fault, harness fault, harness fault, pass (two host-link timeouts and one board unplugged from USB). SPI, Pico: controller FAIL, then passed on rerun 2; harness fault, FAIL, pass, pass. I²C, SGTL5000 and RP2040: both devices answered (10 Dec). USB, a Mac: typed into a Mac (10 Dec). Ethernet, XIAO: lwIP answered 10 of 10 pings (10 Dec). JTAG, ESP32: passed once scans were split; pass, FAIL, FAIL, FAIL, pass. SWD, RP2040: port IDs and a boot ROM word, first run; pass. PS/2, PIC24 bridge: FAIL (typo, LED errors), passed on rerun 2; harness fault, FAIL, pass. CAN, Teensy FlexCAN and TI C2000: transmit FAIL, then passed; receive passed from a Teensy and from a C2000; FAIL, FAIL, FAIL, pass, FAIL, FAIL, pass, pass, pass.](figures/wu-nine-real.svg)

SPI, JTAG and CAN failed at first and passed on reruns. **PS/2 remains a FAIL under the project’s rerun rule.** Its first counted run failed, and the passing rerun fixed only one of two faults. I published every failure alongside its rerun in the [lab log](lab-2026-12-14.md).

### When the host fell behind

The board also ran 37 transmitters from earlier blind rounds while a logic analyser recorded the signals on its pins. Unlike Round 5, those rounds let agents read decoder source code.

In simulation, reads from the host link took less time than they did on the board. On the board, some programs ran out of data halfway through a frame. In Round 8, `send()`, the host call that supplies data, switched to packet RAM and DMA. Each row shows a separate result for the same set of transmitters.

| Board replay | How `send()` fed the engines | Decoded |
|---|---|---|
| [Round 6](../stranger/ROUND6-BOARD-RESULTS.md) | Word by word from the host | 19 of 37, by one of the two checks only |
| [Round 7c](lab-2026-12-14.md#round-7c) | Word by word from the host | 21 of 37 |
| [Round 7d](lab-2026-12-14.md#round-7d), a partial rerun | Word by word from the host | 27 of 37 |
| [Round 8](../stranger/ROUND6B-RESULTS.md), recorded as Round 6B | Packet RAM and DMA | 36 of 37 |

I predicted 34 before Round 8 ran. A second check, sigrok’s own command-line tool, agreed on every Round 8 result. The Round 8 count is never added to the earlier counts.

<a id="hardware-and-area"></a>

## From the design to the layout

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

The [layout](v5-layout-notes.md#lock-layout-sign-off) fills a block of eight tiles by four. It passed the Tiny Tapeout precheck and the timing sign-off of the standard design flow at 66 MHz. The project’s own stricter timing checks pass only at the lower clock of [50 MHz](signoff-extra.md).

<a id="what-is-claimed-and-how-it-is-checked"></a>

Simulating the individual logic gates caught a pin falling low as reset ended. With delays through both gates and wires included, [181 of 181 chip tests passed](gl-slow66.md) at that slower clock, under typical operating conditions. The only reported timing violations involved reset or circuits that synchronise incoming signals. With gate delays alone, the tests also passed at 60 MHz and 66 MHz.

A separate proof showed that the layout read back from the final file [matches the RTL](layout-eq.md#evidence).

<a id="what-it-does-not-do"></a>

## Limits

No chip has been made. Every result comes from simulation or from the same RTL on an FPGA. The timing guarantee covers 17 of the 48 programs that drive pins. A tool that is tested but unproved picks them.

The blind rounds tested what a fresh agent could do, but Claude Opus played every role. Agents from the same AI family set the tasks, wrote the transmitters and reviewed the results. GPT joined only in [later rounds](../stranger/XVENDOR-RESULTS.md).

Judging of Round 5 began [three days late](../stranger/ROUND5-DEVIATIONS.md), when the test inputs were already public. Three passes needed a rerun after a fault in the test rig. To see what the checks might miss, the agents altered signals on purpose. [Six wrong signals](../stranger/ROUND5-CONTROLS-RESULTS.md) passed every check in Round 5.

UART receive failed at its fastest tested rate when stray bytes appeared for [reasons still unknown](uart-rx-limits.md). In the [board tests](verification.md#4-known-limits), CAN ran without the transceivers that send and receive signals on the bus. Ethernet used logic wires and USB missed electrical requirements. The layout proof excludes memory contents. The loader for the Tiny Tapeout demo board has not run on that board. The counted engine-swap run followed five trial runs, a fix to the checker and a change to the test plan.

## How I used AI

I edited the title, opening, problem and Key takeaways, and I wrote no code. The agents did everything else.

[`Claude Opus 5.5`](ai-usage.md) built most of the hardware, software, tests and proofs, while `Claude Fable 5.2` reviewed claims and proposed designs. OpenAI’s `gpt-6.3-astra` contributed to the RTL, timing, layout, proofs and much of this write-up.

I paid for flat subscriptions, [about $2,000](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/ai-usage.md#costs) by my estimate.

## Key takeaways

Passing a decoder doesn’t prove the timing is right. One decoder accepted LED pulses that broke the LED maker’s own limits, so the pulses were also measured on the wire. The [replacement program](../test/board/2026-12-14-lab/swap3/README.md) met those limits.

A program can time every bit perfectly and still stall if the host computer sends data too slowly. That’s why Round 8 moved each message into the chip’s packet RAM before sending it.

## Check it yourself

Run these commands from the repository root in the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1), which includes all the tools. Continuous integration fails if the quoted UART timing verdict changes.

| Check | Run | You should see |
| --- | --- | --- |
| 1. UART | `(cd sw && python3 hello_uart.py)` | `Hi` |
| 2. Engine proof | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` |
| 3. Clock comparison | `./reproduce.sh --only cosim -j4` | Pins match, 1,000 runs × 20,000 clocks in [CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) |
| 4. Maple Bus judge, a decoder check on an earlier round’s program | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` |
| 5. Decoders | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` |
| 6. UART timing | `(cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm)` | `not flagged (X = 7): data cannot move a pin write to another tick` |
