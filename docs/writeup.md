<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a programmable protocol chip that keeps time

Chronium is a programmable protocol chip designed for fabrication on Tiny Tapeout. To switch protocols, you load a new program. No new chip needed.

A protocol is a timing agreement. A UART receiver samples at fixed intervals, so a slow branch in the transmitter can corrupt a bit.

The main evidence of flexibility is a blind test, in which fresh AI agents wrote transmitters for protocols the chip was never designed for. They saw no example programs and no decoder source code, yet in simulation **[65 of 68](../stranger/ROUND5-RESULTS.md) first attempts passed**.

The chip also keeps time. A tested but unproved tool finds that 17 of 48 pin-driving programs qualify, meaning their data cannot shift when a pin changes. All 17 are now proved.

On an FPGA board, the chip ran three protocols at once, and swapping one of them 20 times never shifted the others.

[Judges, start here](judges.md) for a ten-minute tour of the evidence and its [limits](#limits).

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*Above, branching can delay an edge. Below, changing bytes can remove edges without shifting the others.*

## How it works

Each engine is a small processor that runs its own program from its own memory, and Chronium has three. A host computer loads the programs over SPI, a simple serial link, and then starts the engines.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

A program is a short list of instructions such as “set a pin”, “shift out one bit” or “jump”. The [instruction set](isa.md) follows the RP2040’s programmable I/O, or PIO, a well-known design for this job.

Chronium adds a checksum unit to each engine, so an engine can check a CAN frame and acknowledge it by itself. On PIO, the [can2040](https://github.com/KevinOConnor/can2040) driver needs its processor for that step. That comparison comes from reading source code only.

Frames can wait in packet RAM, a shared memory for messages. Direct memory access, or DMA, moves words between that memory and the engines. An engine can then send a whole frame without the host stepping in between bytes.

### Writing a program

A tick is the engine’s unit of time, and it lasts a whole number of chip clocks. Each instruction takes one tick, plus the delay written in square brackets, plus any time spent waiting.

This is the [UART transmitter](../sw/programs/uart_tx.pasm). It starts with the line high and the counter `X` at seven.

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

Count the ticks and every bit lasts eight of them: the start bit, each data bit and the stop bit. The jump tests only the counter and never the data. Every byte therefore takes the same path, and no edge can arrive late. If the next byte is late, `pull` waits and the line idles for longer.

The assembler prints a [timing table](timing-table.md) for any program, and the [UART playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html) shows which edges a new byte removes.

<a id="can-it-run-protocols-nobody-wrote-for-it"></a>

## Can it learn a new protocol?

Each fresh agent received one protocol, a manual and the programming tools. The targets were all 68 raw logic decoders in sigrok, an open-source logic analyser toolkit.

Blind means that the agents started with no memory of the project, got no examples and could not read the decoder checking their work.

Each first attempt had to decode in sigrok, meet timing limits and run unchanged on the Verilog design, or RTL. In all, 65 of 68 passed without help from the host computer. I predicted 50 and published that number before the test. The [median programming session](../stranger/ROUND5-EFFORT.md) took `8.3 minutes`.

The [Maple Bus transmitter](../stranger/maple_bus-r5/handin.py) needed a checksum that combines every byte with XOR, and the chip has no XOR instruction. The agent set up the checksum unit to compute that XOR instead, and [sigrok accepted the result](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt).

Round 5 is the name this test has in the records. Later blind rounds covered receivers, a second vendor’s AI and protocols invented for the test. Their results are in the [table of rounds](verification.md#blind-tests-rounds-and-counts).

<a id="not-only-protocols"></a>

Some of the 68 decoders measure signals and do not name a protocol. Counting only real-world protocols gives [64 protocols running on RTL](protocol-coverage.md#rules), some with help from the host computer.

### From simulation to real pins

Simulation is not hardware, so 37 transmitters from earlier blind rounds were replayed on an FPGA board, and a logic analyser recorded its real pins.

| Board replay | How data reached the engines | Decoded |
|---|---|---|
| [Round 6](../stranger/ROUND6-BOARD-RESULTS.md) | Word by word from the host | 19 of 37, one decoder only |
| Round 7c | Word by word from the host | 21 of 37 |
| Round 7d, a partial rerun | Word by word from the host | 27 of 37 |
| [Round 8](../stranger/ROUND6B-RESULTS.md) | Packet RAM and DMA | 36 of 37 |

In the earlier replays, slow host reads starved some programs in the middle of a frame. In Round 8, packet RAM and DMA carried the data, and a second, independent decoder agreed on every result. I predicted 31 passes for Round 6 and 34 for Round 8. No count is added to another. The 37 replayed transmitters came from rounds whose agents could read decoder source, unlike Round 5.

<a id="two-protocols-at-once"></a>

### Three protocols at once

On the FPGA, one engine sent UART and a second sent SPI, both fed by DMA. The third engine was reloaded 20 times, switching between WS2812, an LED protocol, and I²C.

Neither of the other two streams [shifted by a clock](../test/board/2026-12-14-lab/swap3/verdict.json) on the wire. A separate checker board timed every UART byte and every SPI period. The counted run followed [five trial runs](../test/board/declarations/2026-12-14-swap3.md), a fix to the checker and an amended plan.

## Does it keep time?

The claim is narrow: in a qualifying program, the data being sent cannot move a pin change to another tick.

**How the check works.** Picture two copies of the chip running one program with different data. If every pin change lands on the same tick in both, data cannot have moved an edge. A proof checks this for every pair of data, for runs of any length.

The assembler’s timing tool decides which programs qualify, and it is [tested but not proved](timing-soundness.md). Each qualifying program was therefore proved separately on the RTL. The [first run](ni-all-results.md) proved nine of them and left eight unproved.

A [follow-up](ni-all2-results.md) then proved those eight by giving the solver extra helper facts, each of which is itself proved. Its [plan](../formal/niall2/PRENOTE.md) was published before the run, and it should be read as a second attempt fitted to those eight programs.

Among the competition’s nine protocols, UART transmit and the SPI controller qualify, and both are now proved, the SPI controller by the follow-up. The other seven move edges by design. I²C stretches clocks, PS/2 follows the device clock, CAN arbitrates and USB inserts bits. Ethernet, JTAG and SWD allow variable lengths.

Programs that do not qualify are checked by [timing tests](../sw/tests/TIMING-ALL72-RESULTS.md) and against [published specifications](spec-judges.md) instead.

<a id="named-protocols"></a>
<a id="the-nine-protocols-in-the-brief"></a>
<a id="a-scope-and-real-devices-10-december"></a>

## Measured on an FPGA board

The same design ran on a Basys 3 FPGA board. There Chronium exchanged data with real devices over all nine competition protocols. PS/2 still counts as a FAIL under the rule set beforehand. Its first counted run failed, and the passing rerun had fixed only one of two faults.

![Nine tiles, one per protocol in the brief, each with its peer device, a one-line result and one square per 14 December run of record. UART, XIAO RP2040 and CP2102: transmit passed at all 3 rates; receive passed at the 2 lower rates and FAILed at 1.56 MBd; runs: harness fault, harness fault, harness fault, pass (two host-link timeouts and one board unplugged from USB). SPI, Pico: controller FAIL, then passed on rerun 2; harness fault, FAIL, pass, pass. I²C, SGTL5000 and RP2040: both devices answered (10 Dec). USB, a Mac: typed into a Mac (10 Dec). Ethernet, XIAO: lwIP answered 10 of 10 pings (10 Dec). JTAG, ESP32: passed once scans were split; pass, FAIL, FAIL, FAIL, pass. SWD, RP2040: port IDs and a boot ROM word, first run; pass. PS/2, PIC24 bridge: FAIL (typo, LED errors), passed on rerun 2; harness fault, FAIL, pass. CAN, Teensy FlexCAN and TI C2000: transmit FAIL, then passed; receive passed from a Teensy and from a C2000; FAIL, FAIL, FAIL, pass, FAIL, FAIL, pass, pass, pass.](figures/wu-nine-real.svg)

SPI, JTAG and CAN also failed first and passed on reruns. I published every failure, and the [lab log](lab-2026-12-14.md) keeps each one beside its rerun.

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Chronium [typed this](media/board/usb-keyboard-mac.mp4) into a Mac over USB.*

A staged self-test called the bring-up ladder later [passed 11 times in a row](../test/board/2026-12-15-bringup/README.md) on the same board. A soak then repeated the ladder 168 times without a failure. These runs were not announced beforehand, so they sit outside the counted runs. The [loader](tt-demoboard.md) for the Tiny Tapeout demo board has not yet run on a real one.

<a id="hardware-and-area"></a>

## The layout

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

The [layout](v5-layout-notes.md#lock-layout-sign-off) passed the Tiny Tapeout precheck and is signed off at 50 MHz. It fills a block of eight tiles by four, and faster clocks are [not guaranteed](signoff-extra.md).

Gate-level simulation runs the placed gates with their real delays, which the earlier simulations ignore. With wire delays included, [181 of 181](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422) chip tests passed at the sign-off clock. The only timing violations reported were on reset or input synchronisers. With cell delays alone, the tests also passed at 60 MHz and 66 MHz.

A separate proof shows that the layout, read back from the final file, [equals the RTL](layout-eq.md#evidence). Memory contents are excluded from that proof.

<a id="what-is-claimed-and-how-it-is-checked"></a>

## What the checks caught

Gate simulation caught a pin dropping as reset released it. Planted faults also exposed [six wrong signals](../stranger/ROUND5-CONTROLS-RESULTS.md), each a weakness that every Round 5 check had accepted.

| Claim | Checked by | Rerun |
|---|---|---|
| Round 5 transmitters | Simulator, limits, sigrok, RTL | [Procedure](../stranger/ROUND5-PREREG.md#procedure), `set=round5` |
| Protocol coverage | RTL verdicts | `python3 tools/protocol_count.py --check` |
| Fixed timing | Hardware and program proofs | [First run](ni-all-results.md), [follow-up](ni-all2-results.md) |
| Devices answered | Captures | `python3 tools/check_witness.py` |
| Reload preserved timing | UART and SPI intervals | [Swap procedure](../test/board/declarations/2026-12-14-swap3.md) |
| Layout equals RTL | Proof on the layout read back | [`layout-eq` workflow](layout-eq.md#evidence) |
| Setup timing | Static analysis | `signoff-extra` workflow |

<a id="what-it-does-not-do"></a>

## Limits

- No chip has been made, so every result here comes from simulation or from an FPGA board.
- The timing tool that decides which programs qualify is tested but unproved, and each proof covers one program in one configuration.
- Claude Opus set the blind tasks, wrote the transmitters and reviewed them, so one AI family checked its own work. GPT joined only in [later rounds](../stranger/XVENDOR-RESULTS.md).
- PS/2 remains a FAIL, for the reason given above.
- Review of Round 5 began [three days late](../stranger/ROUND5-DEVIATIONS.md) with the test inputs already public, and three passes needed a test rig fix.
- UART receive failed at its fastest tested rate, where stray bytes appeared from a [cause not yet confirmed](uart-rx-limits.md).
- On the bench, CAN lacked transceivers, Ethernet used logic wires and USB missed electrical limits.

The [full list of limits](verification.md#4-known-limits) is longer.

## How I used AI

I edited the title, opening, problem and Key takeaways, and I wrote no code. The agents did everything else.

[`Claude Opus 5.5`](ai-usage.md) built most of the hardware, software, tests and proofs, while `Claude Fable 5.2` reviewed claims and proposed designs. OpenAI’s `gpt-6.3-astra` contributed RTL, timing, layout, proofs and much of this write-up.

Two habits kept that work honest. Each test was planned and predicted before it ran, and the blind work went to fresh agents with no memory of the project.

I paid through flat subscriptions, about $2,000 by my estimate, and the [costs](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/ai-usage.md#costs) are itemised.

## Key takeaways

Passing a decoder is not enough, because one decoder accepted WS2812 pulses outside the maker’s limits. Pulse widths were therefore checked against the maker’s specification, and the [replacement program](../test/board/2026-12-14-lab/swap3/README.md) met them on the wire.

I wish I’d tested the host link sooner, because simulation underestimated read times.

## Check it yourself

Run these commands from the repository root in the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1), which includes all the tools. Continuous integration fails if the quoted UART timing verdict changes.

| Check | Run | You should see |
| --- | --- | --- |
| 1. UART | `(cd sw && python3 hello_uart.py)` | `Hi` |
| 2. Engine proof | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17` negative checks refuted |
| 3. Clock comparison (`./reproduce.sh --only cosim -j4`) | [CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) | Pins match, 1,000 runs × 20,000 clocks |
| 4. Earlier Maple Bus judge, a decoder check | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` |
| 5. Decoders | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` |
| 6. UART timing | `(cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm)` | `not flagged (X = 7): data cannot move a pin write to another tick` |
