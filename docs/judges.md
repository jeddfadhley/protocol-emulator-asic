# Submission summary

Chronium is a programmable protocol chip, designed for fabrication on Tiny Tapeout. It holds three engines, and each engine is a small processor that runs its own program from its own memory. A protocol such as UART, SPI or CAN is a short program, so a new protocol costs a new program and not a new chip. A host computer loads the programs over SPI. The [instruction set](isa.md) follows the RP2040's programmable I/O. Chronium adds a checksum unit in every engine, and a shared packet memory that feeds the engines without the host. The [layout](v5-layout-notes.md#lock-layout-sign-off) fills eight tiles by four and passes the Tiny Tapeout precheck. No chip has been made yet, so every result below comes from simulation or from an FPGA board running the same design.

Reading this page takes about five minutes. Each claim links to the record behind it, and the [write-up](writeup.md) gives the full argument.

**What is new here.** Three methods, each described below. The first is a blind test: fresh AI agents wrote programs for protocols the chip was never designed for, outside decoders judged them, a public random draw fixed the test data, and each program also had to run on the real hardware design. The second is a proof that the chip keeps time: a solver shows that the data being sent cannot move a pin change to another moment, for every program that qualifies. The third is a live swap on real pins: three protocols ran at once, and one was replaced 20 times while the other two held their timing.

## 1. Flexibility: protocols nobody here chose

The competition's first question is whether the chip can be reprogrammed for protocols it was not designed for. A list picked by this project could not answer that. The list used here is every raw logic decoder in sigrok, an open-source logic analyser toolkit, and sigrok's own decoders are the judges.

In [Round 5](../stranger/ROUND5-RESULTS.md), each fresh agent received one protocol, the manual and the programming tools. It saw no example programs and no decoder source code. Its first attempt had to decode in sigrok, meet timing limits and run unchanged on the Verilog design, the RTL. The test messages came from a [public random beacon](../stranger/ROUND5-PREREG.md#seed) that was published only after every attempt had been committed. I published my prediction before the test as well.

| Blind round | What the agents wrote | Passed | Predicted |
|---|---|---|---|
| [Round 5](../stranger/ROUND5-RESULTS.md) | Transmitters for all 68 sigrok decoders, by Claude | 65 of 68 | 50 |
| [Receive round](../stranger/RECEIVE-RESULTS.md) | Receivers for 8 decoders drawn by a public beacon, by Claude | 8 of 8 | 3 |
| [Cross-vendor round](../stranger/XVENDOR-RESULTS.md) | Receivers, by OpenAI's GPT agents, in the larger of two phases | 29 of 30 | 17 |
| [Invented round](../stranger/INVENTED-RESULTS.md) | Protocols invented for the test and drawn after sealing, by Claude | 27 of 30 | 21 |

The Round 5 passes used no help from the host computer, and the [median programming session](../stranger/ROUND5-EFFORT.md) took 8.3 minutes. One example shows the kind of flexibility involved. The [Maple Bus transmitter](../stranger/maple_bus-r5/handin.py) needed a checksum that combines every byte with XOR, and the chip has no XOR instruction. The agent set up the checksum unit to compute that XOR instead, and sigrok accepted the result.

The judges were tested too. Deliberately broken copies of the Round 5 programs were fed to the same checks, and the checks [rejected 514 of 607](../stranger/ROUND5-CONTROLS-RESULTS.md). Six kinds of wrong signal got past every check, and each one is published as a known weakness.

## 2. Which protocols are demonstrated

**In simulation.** Programs for [64 real-world protocols](protocol-coverage.md) passed their judge on the RTL, some with help from the host computer.

**With real devices.** The same design ran on a Basys 3 FPGA board, where Chronium exchanged data with a real device over each of the nine protocols the competition names. Several tests failed first, and the [lab log](lab-2026-12-14.md) keeps each failure beside its rerun.

| Protocol | Real device | Result |
|---|---|---|
| UART | XIAO RP2040 | Sending passed at three rates. Receiving failed at the fastest. |
| SPI | Raspberry Pi Pico | Failed first, then passed on a rerun. |
| I²C | SGTL5000 audio codec | The codec returned its ID and the values written to it. |
| USB | A Mac | Chronium typed text as a low-speed keyboard. |
| Ethernet | XIAO RP2040 running lwIP | The peer answered all ten pings. |
| JTAG | ESP32 | Passed after the host tool split its scans. |
| SWD | RP2040 | Read the port IDs on the first run. |
| PS/2 | The board's keyboard bridge | FAIL by the rule set beforehand. A later rerun passed. |
| CAN | Teensy and TI C2000 | Sending failed first, then passed. Receiving passed. |

**From real pins, in bulk.** Simulation is not hardware, so 37 blind transmitters from earlier rounds were replayed on the board while a logic analyser recorded its pins. In [Round 8](../stranger/ROUND6B-RESULTS.md), the packet memory fed the engines, and 36 of 37 decoded, with a second independent decoder agreeing on every result. I had predicted 34. Earlier replays fed the data word by word from the host, and slow host reads starved some programs in the middle of a frame: Round 6 decoded 19 of 37, Round 7c decoded 21 of 37 and Round 7d, a partial rerun, decoded 27 of 37.

A staged self-test later [passed 11 times in a row](../test/board/2026-12-15-bringup/README.md) on the same board, then 168 more times in a soak. Those runs were not announced beforehand, so they are not counted.

## 3. What the architecture makes possible

**It keeps time.** A protocol is a timing agreement, and a slow branch in a transmitter can corrupt a bit. On Chronium, the program fixes the tick on which each pin can change. A solver [proves this rule](verification.md#2-the-timing-guarantee-step-by-step) on the whole chip. The assembler's timing tool then finds the programs in which the data cannot affect the path taken, and 17 of the 48 programs that drive pins qualify. Each of those 17 is now proved end to end on the RTL. The [first run](ni-all-results.md) proved nine. A [follow-up](ni-all2-results.md) proved the other eight by giving the solver helper facts, each of which is itself proved, and its [plan](../formal/niall2/PRENOTE.md) was published before it ran. Among the nine competition protocols, UART transmit and the SPI controller qualify. The other seven move edges by design: I²C stretches clocks, for example, and CAN arbitrates.

**Three protocols at once, and one swapped live.** On the FPGA board, one engine sent UART and a second sent SPI, both fed from the packet memory. The third engine was reloaded 20 times, switching between WS2812, an LED protocol, and I²C. A separate checker board timed every UART byte and every SPI period, and neither stream [shifted by one clock](../test/board/2026-12-14-lab/swap3/verdict.json). The counted run followed trial runs, a fix to the checker and an [amended plan](../test/board/declarations/2026-12-14-swap3.md).

**Checksums inside the engine.** Because each engine has its own checksum unit, an engine can check a CAN frame and acknowledge it by itself.

## 4. How it was built and verified

The design was built as a ladder, and each rung is checked against the one below. A Python model was written from the manual. The RTL must match that model on every clock. The placed gates were simulated with their real delays, and a separate proof shows that the final layout [equals the RTL](layout-eq.md#evidence), with memory contents left out. The guaranteed clock is 50 MHz, and faster clocks are [not promised](signoff-extra.md).

Two habits run through the main tests. The plan and a prediction were published before the run, and failures stay in the record. Faults were also planted on purpose, to confirm that the checks can fail.

| Claim | Checked by | Record |
|---|---|---|
| Blind programs work | Simulator, timing limits, sigrok, RTL | [Round 5 procedure](../stranger/ROUND5-PREREG.md#procedure) |
| Timing is fixed | Proofs on the hardware and on each program | [First run](ni-all-results.md), [follow-up](ni-all2-results.md) |
| Real devices answered | Raw captures, checked again by a script | `python3 tools/check_witness.py` |
| A reload leaves timing alone | UART and SPI intervals on the wire | [Swap record](../test/board/2026-12-14-lab/swap3/README.md) |
| The layout equals the RTL | Proof on the layout read back from the final file | [Layout proof](layout-eq.md#evidence) |

The [verification page](verification.md#1-verification-matrix) lists every check. To run one yourself, the write-up has a [short list of commands](writeup.md#check-it-yourself) that work in a ready-made Codespace.

<a id="what-is-weak"></a>

## Limits

- No chip has been made. Board results come from an FPGA running the same RTL.
- The timing tool that decides which programs qualify is tested but not proved, and each proof covers one program in one configuration.
- Claude Opus set the blind tasks, wrote the programs and reviewed them, so one AI family checked its own work. GPT joined only in later rounds.
- PS/2 is a FAIL by our own rule. Its first counted run failed, and the passing rerun had fixed only one of two faults.
- Round 8 changed how data reaches the engines, and its 37 transmitters came from rounds whose agents could read decoder source. Its count is never added to an earlier round.

The [full list of limits](verification.md#4-known-limits) is longer.

## 5. How AI was used

I wrote no code. I set the goal, made the decisions, wrote the predictions and ran the hardware on the bench. The agents did everything else.

Claude Opus built most of the hardware, software, tests and proofs. Claude Fable proposed designs and reviewed claims. OpenAI's GPT models contributed RTL fixes, a timing restructure, proof work and much of the write-up's text. The [AI usage page](ai-usage.md) lists who did what, with commits, and names what the AI got wrong and which check caught it.

The rule was to trust nothing without a check, and to prefer checks the AI did not design: sigrok's decoders, the sign-off tools and the board.

<a id="everything-the-competition-asks-for"></a>

## Where to find everything

| Asked for | Where |
|---|---|
| The full story | [Write-up](writeup.md) |
| Every request in the brief, beside its answer | [Asked for, and where](asked-where.md) |
| Instruction set and programming guide | [Instruction set](isa.md), [programming](programming.md) |
| Every check and every limit | [Verification](verification.md) |
| Real-device runs | [Lab log](lab-2026-12-14.md) |
