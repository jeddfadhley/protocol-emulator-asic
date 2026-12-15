<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a programmable protocol chip that keeps time

Chronium is a programmable protocol chip designed for fabrication on Tiny Tapeout. Load a new program to change protocols.

A protocol is a timing agreement. A UART receiver samples at fixed intervals, so a slow branch in the transmitter can corrupt a bit.

Round 5 was a blind test using sigrok, an open-source logic analyser toolkit. Fresh AI agents wrote transmitters for all its raw logic decoders without seeing examples or decoder source.

In simulation, **[65 of 68](../stranger/ROUND5-RESULTS.md) first attempts passed** decoding, timing and host traffic checks plus replay on the Verilog design, or RTL. The [median programming session](../stranger/ROUND5-EFFORT.md) took `8.3 minutes`. Each passing program handled the protocol without help from the host computer. Claude Opus set the tasks, wrote the transmitters and reviewed them.

A tested but unproved tool finds 17 of 48 pin-driving programs qualify, meaning data cannot shift when pins may change.

[Judges, start here](judges.md) for a ten-minute tour of the evidence and its [limits](#limits).

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*Above, branching can delay an edge. Below, changing bytes can remove edges without shifting the others.*

## How it works

Each engine is a small processor that runs its own program. The host loads programs over the SPI serial link, then starts the engines.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

The three engines fetch instructions simultaneously, so each needs its own single-port memory. Each memory holds 512 instructions. A fourth engine [failed to route](asked-where.md).

A program counter tracks the next instruction, while registers `X` and `Y` hold values or count loops. Shift registers assemble incoming bits into words and send outgoing words a bit at a time.

To send a frame, the host can preload packet RAM, a shared memory for messages. Direct memory access, or DMA, moves words between that memory and each engine’s queues. The engine can then send the frame without waiting for the host between bytes. The channels share a port, so a busy channel can starve lower-priority ones.

Each engine has a line decoder and a cyclic redundancy check unit, or CRC. The CRC updates a checksum bit by bit, so a CAN receiver can validate and acknowledge frames without waiting for the host.

### Writing a program

The [instruction set](isa.md) follows the RP2040’s programmable I/O, or PIO. An instruction can also change extra pins at no time cost, for example to clock out a bit.

| Instruction | What the engine does |
|---|---|
| `JMP` | Branches, optionally testing a condition |
| `WAIT` | Waits for a level or event |
| `IN`, `OUT` | Shifts bits in or out |
| `PUSH`, `PULL` | Queues input or fetches output |
| `MOV` | Copies or transforms a value |
| `SET` | Writes a constant |
| `MPUT`, `MGET` | Accesses the shared multiply-accumulate unit |

A tick is the engine’s unit of time and lasts `CLKDIV + 1` chip clocks. Instructions take one tick plus the delay in brackets and any time spent waiting.

The [UART transmitter](../sw/programs/uart_tx.pasm) starts with the line high and `X = 7`.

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

The jump tests the counter regardless of the bit value, so every data bit follows the same path.

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

If the next byte is late, `pull` extends the idle time. Otherwise each bit takes the same time.

| Bit | Instructions | Ticks with data ready |
|---|---|---|
| Start | `set pins` | `1 + 7 = 8` |
| Data | `out` and `jmp` | `1 + (1 + 6) = 8` |
| Stop | `set pins`, `set x`, `pull` | `6 + 1 + 1 = 8` |

The assembler lists each possible write from the first `pull` onwards.

```text
; after `pull` (line 8) completes:
;   line    9 set pins, 0      [7]             SET pins (value): tick 1
;   line   11 out pins, 1                      OUT pins (value): tick 9 + 8k (k = 0..7)
;   line   13 set pins, 1      [5]             SET pins (value): tick 73
;   line    8 pull                             waits for TX FIFO word (pull): from tick 80
; not flagged (X = 7): data cannot move a pin write to another tick; it chooses only the values written and, through a `skip`, whether a listed write happens. Tested, not proved: docs/timing-soundness.md
```

### Why use Chronium instead of PIO?

Chronium can answer without waiting for a CPU. The comparison uses source code without side-by-side builds.

| Task | Demo board’s RP2350B PIO | Chronium firmware |
|---|---|---|
| UART, SPI, LEDs | Faster, mature, already fitted | Separate chip |
| CAN acknowledgement | [can2040](https://github.com/KevinOConnor/can2040) needs CPU | Engine checks and answers |
| USB reply | [Pico-PIO-USB](https://github.com/sekigon-gonnoc/Pico-PIO-USB) needs CPU | Engine answers |
| Ethernet checksum | [Pico-10BASE-T](https://github.com/kingyoPiyo/Pico-10BASE-T) prepares it | `eth_tx_fcs` appends it |

On the FPGA bench the host did CAN transmit CRC and bit stuffing, supplied USB descriptors and built Ethernet frames including checksums.

<a id="can-it-run-protocols-nobody-wrote-for-it"></a>

## Can it learn a new protocol?

The [Maple Bus transmitter](../stranger/maple_bus-r5/handin.py) can XOR its bytes without an XOR instruction. Setting the CRC polynomial to x⁸ + 1 makes the checksum unit accumulate that XOR during transmission.

```python
    cfg = EngineConfig(clkdiv=0, set_base=0, set_count=2, out_base=0, out_count=2,
                       in_right=True, crc_out=True, crc_poly=0x0100, crc_init=0)
```

Both the local decoder and [sigrok’s command-line tool](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt) accepted the result.

```text
**maple_bus-r5** (stranger verdict): stand-in PASS, sigrok-cli PASS
```

Agents got a task sheet, manual, assembler, runner and Python model, a chip simulator. Verilator, an RTL simulator, compared the pins with the model on every clock. Hidden tests scored receivers, so sigrok checked only their input signals.

Round 5, Claude receivers and GPT receivers B all exceeded the ranges published beforehand.

| Simulation | Predicted passes and range | Passed unaided |
|---|---|---|
| [Round 5](../stranger/ROUND5-RESULTS.md) | 50, 42 to 58 | 65 of 68 |
| [Claude receivers](../stranger/RECEIVE-RESULTS.md) | 3, 1 to 5 | 8 of 8 |
| [GPT receivers A](../stranger/XVENDOR-RESULTS.md), tests already public | 6, 4 to 8 | 8 of 8 |
| [GPT receivers B](../stranger/XVENDOR-RESULTS.md) | 17, 11 to 23 | 29 of 30 |
| [Invented, Claude](../stranger/INVENTED-RESULTS.md) | 21, 14 to 27 | 27 of 30 |
| [Invented, GPT](../stranger/results-invented/TABLE.md) | 19, 12 to 27 | 23 of 30 |

I published submissions before a public draw chose the Round 5 test inputs. [Review and judging](../stranger/ROUND5-DEVIATIONS.md) started three days late, with inputs already public. Three programs passed only after a test rig fix and RTL rerun.

Only `avr_pdi` required host assistance, and no agent accessed forbidden material. Both `spi` and `wiegand` failed RTL replay because only the model rig applied their reset setting. Despite a “does not fit” prediction, `z80` passed because its [task](../stranger/r5/z80/TASK.md) omitted the `16-bit` address bus.

For randomly drawn protocols invented by Claude, every program matched the model on RTL. All [shared misses](../stranger/INVENTED-RESULTS.md#shared-misses) were receivers using host-built lookup tables.

<a id="not-only-protocols"></a>

### What counts as a protocol?

Several programs can implement the same protocol, and some decoders simply measure signals.

| Count | Scope |
|---|---|
| [68 decoders](../stranger/ROUND5-PREREG.md#scope) | Raw logic at `71f4514`, including measurements |
| [64 real-world protocols on RTL](protocol-coverage.md#rules) | Includes host contributions, excludes measurements, generic formats and inventions |
| [72 shipped programs](new-protocols.md#every-program-with-its-size) | 27 protocols |
| [`73` timing configurations](verification.md#counting-programs) | `pulse_bits` uses two settings |

[Earlier rounds](verification.md#blind-tests-rounds-and-counts) allowed examples, decoder source and retries. The [sweep](../sw/tests/sweep-protocols/record/REPORT.md) varied one transmitter.

<a id="two-protocols-at-once"></a>

### Three protocols at once

On the FPGA, DMA fed UART and SPI while the third engine switched between WS2812 and I²C through 20 reloads. During [five trials](../test/board/declarations/2026-12-14-swap3.md), the agents fixed a checker overrun and amended the plan. Neither stream [shifted a clock](../test/board/2026-12-14-lab/swap3/verdict.json) on the wire. UART start intervals and SPI periods stayed within one `10 ns` checker step of their means.

## Does it keep time?

Among the competition’s nine protocols, only UART transmit has an end-to-end timing proof. The SPI controller qualifies but remains unproved, and seven protocols move edges by design. I²C stretches clocks, PS/2 follows the device clock, CAN arbitrates and USB inserts bits. Ethernet, JTAG and SWD allow variable lengths.

The [solver proved 9 of 17](ni-all-results.md) qualifying configurations end to end.

| Outcome | Count | Programs or reason |
|---|---|---|
| Proved | `7` | `dac`, `dshot`, `i2s`, `irda_tx`, `sd_cmd`, `uart_tx`, `ws2812` |
| Shortened variants proved | `2` | `irda_tx_min`, `uart_tx_min` |
| Inconclusive | `6` | Induction failed at deepest step tried, including `spi_master` and `reflex` |
| Inconclusive | `2` | Induction step timed out |

The [pad proof](verification-details.md#the-property-in-standard-terms-and-why-it-is-not-vacuous) runs identical code on two copies with different data. With identical configuration, host schedule and branch and wait decisions, opportunities to change pins match every half clock indefinitely. The proof leaves memory, SPI slave, line decoder and multiply-accumulate outputs unconstrained. Checks reach each case and reject a deliberately leaky program.

[Bounded proofs](../formal/prog/) cover UART, SPI, I²C with clock stretching and `eth_tx`, excluding the shipped `eth_tx_fcs`.

### What the tests saw

At 50 MHz, [168 of 169 parameters](spec-audit.md) met specification. On ideal pins [34 of 48 programs](spec-judges.md) met every checked limit. Modbus and VGA failed, while the rest lacked verifiable specifications.

A [private runner](../sw/tests/TIMING-ALL72-RESULTS.md) tested the model with finite inputs, including reruns after fixes.

| Timing behaviour | Configurations |
|---|---|
| Fixed | `16` |
| Independent of payload | `9` |
| Follows line (`can_rx` took no transmit words) | `6` |
| Encodes data | `5` |
| Within bounds | `2` |
| `swd` shifted up to `57 ticks` | `1` |
| `dali` shifted up to `8,954 ticks` on open drain only | `1` |
| `ws2812_bridge` exceeded bound in `1 of 7` environments | `1` |
| Checker misaligned `replay` intervals | `1` |
| Incompletely exercised, including `vga_sync` | `6` |
| No pin writes | `25` |
| **Total** | **`73`** |

## Measured on an FPGA board

<a id="named-protocols"></a>
<a id="the-nine-protocols-in-the-brief"></a>

On a Basys 3 FPGA, Chronium exchanged data with real devices over all nine protocols. PS/2 remains a FAIL because the successful rerun met only part of the rerun rule.

![Nine tiles, one per protocol in the brief, each with its peer device, a one-line result and one square per 14 December run of record. UART, XIAO RP2040 and CP2102: transmit passed at all 3 rates; receive passed at the 2 lower rates and FAILed at 1.56 MBd; runs: harness fault, harness fault, harness fault, pass (two host-link timeouts and one board unplugged from USB). SPI, Pico: controller FAIL, then passed on rerun 2; harness fault, FAIL, pass, pass. I²C, SGTL5000 and RP2040: both devices answered (10 Dec). USB, a Mac: typed into a Mac (10 Dec). Ethernet, XIAO: lwIP answered 10 of 10 pings (10 Dec). JTAG, ESP32: passed once scans were split; pass, FAIL, FAIL, FAIL, pass. SWD, RP2040: port IDs and a boot ROM word, first run; pass. PS/2, PIC24 bridge: FAIL (typo, LED errors), passed on rerun 2; harness fault, FAIL, pass. CAN, Teensy FlexCAN and TI C2000: transmit FAIL, then passed; receive passed from a Teensy and from a C2000; FAIL, FAIL, FAIL, pass, FAIL, FAIL, pass, pass, pass.](figures/wu-nine-real.svg)

Our firmware ran on the Ethernet peer and one I²C device. The [lab log](lab-2026-12-14.md) keeps the first complete result alongside each rerun.

| Protocol | Initial failure | Rerun |
|---|---|---|
| SPI | Chronium as controller | Passed after reset |
| JTAG | ESP32 BYPASS | Passed after host split scans |
| PS/2 | PIC24 bridge | Typo fixed, LED errors unexplained |
| CAN | Teensy TX and RX | Both passed, RX sender revised |
| CAN | TI C2000 [missing pull-up](../test/board/2026-12-14-lab/can-chosen-c2000/README.md) | [First rerun with pull-up](../test/board/2026-12-14-lab/can-chosen-c2000-rerun1/README.md) passed 24 of 24 frames, no transmit errors |

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Chronium [typed this](media/board/usb-keyboard-mac.mp4) into a Mac over USB.*

I published every failure and counted [scheduled runs](../test/board/README.md) with saved records, including reruns and rig faults.

| Runs | Total | Passed | Failed |
|---|---|---|---|
| Counted runs, 9–14 December | 34 | 18 | 16 |
| Counted runs on 14 December | 26 | 13 | 13 |
| Separate diagnostics | 41 | 4 | 37 |

<a id="a-scope-and-real-devices-10-december"></a>

![Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between](figures/scope-grid.svg)

*The tone above has irregular edges while the UART edges below stay on their grid.*

![Three histograms of the reflex delay on the board, with no traffic, with the host busy talking to the chip, and with the host rewriting a program. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The [response delay](board-probe.md) varied by one clock, with program writes occasionally adding another.*

## Will it work on the demo board?

The design meets setup timing at its specified 50 MHz, but the demo-board loader has not yet run on a real demo board; it is tested against a stand-in for the board's software. On 15 December the bring-up ladder (`python3 -m pemu.fpga bringup`) ran on the Basys 3 FPGA with the lock RTL, not the real demo board. It passed `11 of 11` times and a ten-minute soak of 168 runs with no failure, all [off-record](../test/board/2026-12-15-bringup/README.md), meaning outside the counted runs.

### Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

The [layout](v5-layout-notes.md#lock-layout-sign-off) passed precheck, and [additional checks](signoff-extra.md) assumed slower pads than the template specifies.

| Sign-off | Result |
|---|---|
| Area | 8 × 4 tiles, 61.4% utilisation |
| [Placed cells](verification.md#records-behind-the-write-up) | 40,549 including memories, excluding fill |
| DRC, LVS, antenna | Clean |
| [Estimated power](power.md), typical 50 MHz | 14.18 mW Ethernet loopback |
| Worst setup, `5 ns` pads, `45–55%` duty | +1.399 ns at 50 MHz |
| Hold | `+0.110 ns` between registers (fast), `−1.372 ns` worst input |
| Slow, `5 ns` pads, 60 MHz | `−0.101 ns` at `55%` duty |
| Slow, `5 ns` pads, 66 MHz | `−0.026 ns` at `50%` and `−0.783 ns` at `55%` |
| Template `4 ns` pads, 66 MHz | Pass at `0.000 ns`, slow corner, `55%` duty, nominal RC |

Falling-edge outputs fail first because only the low phase remains to reach the pads. Input hold is negative at every corner, so change inputs away from rising edges. Reset is unsynchronised, so release it with the clock stopped and chip select high.

### From model to layout

Gate simulations checked functionality with delays, adding three tests in later runs.

| Delays and checks | Clock | Corners | Passed per corner |
|---|---|---|---|
| Cells only | 50 MHz | Slow, typical, fast | 178 of 178 |
| Cells only | 60 MHz and 66 MHz | Slow, typical, fast | 181 of 181 |
| Cells, wires, setup and hold | 50 MHz | Typical | [`181 of 181`](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422) |

The last run reported [507 timing violations](gl-slow66.md), all involving reset or input synchronisers. Memories ran untimed, so only static analysis checked memory speed.

In [Round 6](../stranger/ROUND6-BOARD-RESULTS.md), the local decoder read 19 of 37 earlier blind transmitters on the FPGA. The prediction was 31 and the second required checker never ran. Host reads took 16 ms, starving some programs mid-frame. Preload frames on the demo board so DMA can feed the engines independently.

## What the checks caught

Gate simulation caught a pin dropping as reset released it. By planting faults, the agents found [six incorrect signals](../stranger/ROUND5-CONTROLS-RESULTS.md) that passed every Round 5 check.

<a id="what-is-claimed-and-how-it-is-checked"></a>

These checks used yosys-smtbmc for proofs and cocotb with Icarus for chip tests.

| Claim | Checked by | Rerun |
|---|---|---|
| Round 5 transmitters | Model, limits, sigrok, RTL | [Procedure](../stranger/ROUND5-PREREG.md#procedure), `set=round5` |
| Protocol coverage | RTL verdicts | `python3 tools/protocol_count.py --check` |
| Fixed timing | Pad and program proofs | [Proof commands](ni-all-results.md) |
| Devices answered | Captures | `python3 tools/check_witness.py` |
| Reload preserved timing | UART, SPI intervals | [Swap procedure](../test/board/declarations/2026-12-14-swap3.md) |
| Layout equals RTL | GDS read-back proof excludes SRAM contents, catches planted open and short | [`layout-eq` workflow](layout-eq.md#evidence) |
| Setup timing | Static analysis | `signoff-extra` workflow |
| [RTL faults caught](verification.md#4a-the-tool-chosen-mutants-that-survived) | 271 of 300 blind, 282 of 300 after 5 targeted tests, counting hangs | `mutation` workflow |

## Limits

<a id="what-it-does-not-do"></a>

### Breaks a published spec

- Without parity, Modbus over DMA lacks a second stop bit, and VGA runs below tolerance. At 66 MHz the [CAN receiver](spec-judges.md#clock-ratio-sweep) misses tolerance from `125 kbit/s` upwards.
- CAN lacked transceivers, Ethernet used logic wires and USB missed electrical limits.

### Rests on our own reading

- Before each draw Claude accepted GPT’s host work and found no forbidden access. Counting host lookups literally gives [24 of 30](../stranger/XVENDOR-RESULTS.md) for GPT receivers B. Disallowing `ir_rc6` as well gives 23 of 30.
- After GitHub’s timeout, [split jobs](../stranger/ROUND5-DEVIATIONS.md) recorded all sigrok verdicts including `ir_irmp` before an IRMP library check failed on missing earlier-round traces. The [receiver workflow](../stranger/XVENDOR-RESULTS.md#deviations) failed because a stale test expected no submissions.
- With `aud`’s reference edge unspecified, GPT expected regular rises and missed one when tests spaced falls evenly.

### Never tested

- [Greyhound](https://github.com/mole99/greyhound-ihp-bringup/tree/main/greyhound_v1) ran `1024x16` RAM on SG13G2 without a published memory test. No `512x16` silicon result or measured access time was found.
- UART receive is proved for one frame, but [gapless streams](uart-rx-limits.md) fail above `+1.3%` in simulation. Input glitches reproduce the fast run’s stray bytes and overflow but remain unconfirmed.
- Only simulation checked chip select during reloads, which gate tests excluded.

## How I used AI

I edited the title, opening, problem and Key takeaways and wrote no code.

[`Claude Opus 5.5`](ai-usage.md) built most hardware, software, tests and proofs while `Claude Fable 5.2` reviewed claims and proposed designs. Claude wrote every task sheet, hidden test and ruling. OpenAI’s `gpt-6.3-astra` via Codex contributed RTL, timing, layout, proofs and much of this write-up, plus receivers and invented-protocol programs.

I used flat Claude and ChatGPT subscriptions. The AI cost about $2,000 by my estimate, and the [blind-round sessions](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/ai-usage.md#costs) within that would have been about $300 at list API prices. I paid no API bills. GitHub Actions time worth about $1,800 at list price was free for a public repository. Private runs used my own PCs.

## Key takeaways

A decoder accepted WS2812 pulses outside the manufacturer’s limits, so decoding alone could hide a timing error. The [11-tick replacement](../test/board/2026-12-14-lab/swap3/README.md) met the WS2812B revision V5 pulse limits on the wire. No LEDs were attached and the stream included no reset gap to test.

I wish I’d tested the host link sooner, because simulation underestimated read times.

## Try it

Change the byte in the [UART playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html) and watch which edges disappear. Running `sw/hello_uart.py` prints `Hi`.

For the demo board, [copy the loader files](tt-demoboard.md), turn off the input switches and run `chronium.hello()` in MicroPython after importing `chronium`. The onboard UART should read `Hello from Chronium` without wiring. Add pull-ups, line drivers or transceivers through the Pmod headers for external buses.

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
