<!-- The site promotes the first figure. Keep the reproduction table machine-readable for tools/readme_literal.py and repro-check. -->

# Chronium: a verified protocol emulator that keeps time

In [Round 5](../stranger/ROUND5-RESULTS.md), **65 of 68** transmitters written blind for Chronium, a programmable protocol chip awaiting fabrication, passed every judge.

I wanted to switch protocols by loading a program and still predict pin timing. Chronium has three programmable engines, laid out for IHP 130 nm and tested on an FPGA board.

Fresh AI agents targeted [all 68 decoders in sigrok’s `libsigrokdecode` that read raw logic signals](../stranger/ROUND5-PREREG.md#scope), commit `71f4514`. That’s 61 protocols and 7 measurement decoders. Other decoders build on these. Earlier programmers saw decoder source. Round 5 programmers didn’t. Only first hand-ins counted. I published them before drand supplied the random test seed.

The examiner, programmer and reviewer were all Claude Opus. Judging started three days late, after the seed became public. Three programs needed [a harness fix and rerun](../stranger/ROUND5-DEVIATIONS.md) to pass on the Verilog design, or RTL.

**[Judges, start here](judges.md)** · Ten minutes · [Limits](#limits) · [Check it yourself](#check-it-yourself).

| Test | Predicted beforehand | Result |
|---|---|---|
| [Round 5](../stranger/ROUND5-RESULTS.md) | 50 passes | 65 of 68 without host help or breaches |
| [Flexibility](protocol-coverage.md) | — | **64 real-world protocols demonstrated on the RTL** |
| [Timing](timing-soundness.md#per-program-proofs) | — | 9 of 17 proved end to end, 8 inconclusive |
| [Real devices](lab-2026-12-14.md) | — | 9 of 9 brief protocols exchanged data, PS/2 record FAIL |

Branching on a bit can delay an edge. If branches and waits ignore the data, the program fixes when a pin can change. An unproved tool finds 17 of 48 pin-driving programs qualify.

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves. Both traces come from the chip's Python model, and the top program was written for this comparison, not shipped](figures/wu-claim.svg)

*Chronium’s UART keeps both bytes on the same schedule in simulation.*

## Can it learn a new protocol?

Maple Bus ends a frame with the XOR of its bytes. Chronium has no XOR instruction. The [Round 5 programmer](../stranger/maple_bus-r5/handin.py) set the checksum unit’s polynomial to x⁸ + 1. It then accumulated the XOR as it sent each byte.

```python
    cfg = EngineConfig(clkdiv=0, set_base=0, set_count=2, out_base=0, out_count=2,
                       in_right=True, crc_out=True, crc_poly=0x0100, crc_init=0)
```

[sigrok accepted the result](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt).

```text
**maple_bus-r5** (stranger verdict): stand-in PASS, sigrok-cli PASS
```

### The blind rounds

The kit included a task sheet, manual, assembler, model and runner. Hidden tests judged receivers. Verilator checked RTL against the model every clock. `sigrok-cli` checked receiver inputs.

| Round | Programmer saw | Predicted passes and range | Passed | Simulation |
|---|---|---|---|---|
| [Round 5, Claude](../stranger/ROUND5-RESULTS.md) | Kit, no examples or judge | 50, 42 to 58 | **65 of 68** | Model, sigrok, limits, RTL |
| [Claude receivers](../stranger/RECEIVE-RESULTS.md) | Kit | 3, 1 to 5 | 8 of 8 | Model, RTL |
| [GPT receivers A](../stranger/XVENDOR-RESULTS.md) | Kit, tests already public outside it | 6, 4 to 8 | 8 of 8 | Model, RTL |
| [GPT receivers B](../stranger/XVENDOR-RESULTS.md) | Kit | 17, 11 to 23 | **29 of 30** | Model, RTL |
| [Invented, Claude](../stranger/INVENTED-RESULTS.md) | Kit | 21, 14 to 27 | 27 of 30 | Model, RTL |
| [Invented, GPT](../stranger/results-invented/TABLE.md) | Same tasks | 19, 12 to 27 | 23 of 30 | Model, RTL |
| [Earlier transmitters, five rounds](verification.md#blind-tests-rounds-and-counts) | Shipped examples, judge, decoder source | — | 67 of 68 with retries | Python model |

Round 5, the Claude receivers and phase B beat their ranges. In Round 5 only `avr_pdi` needed host help. `spi` and `wiegand` failed on RTL.

Before each draw, the cross-vendor reviewer [reported no host help or breaches](../stranger/XVENDOR-RESULTS.md). [Literal scoring differs](#rests-on-our-own-reading).

Chronium already had programs for 18 earlier targets. With retries, 49 of 50 new targets passed on the model. [46 of 50 passed both model and RTL](../stranger/RTL-SPI-ALL-RESULTS.md). Two model passes used host help. Ubuntu’s [packaged `0.5.3`](../stranger/SWEEP-RESULTS.md) lists fewer decoders with `sigrok-cli -L`.

Claude invented 36 protocols and published their hashes. A public draw picked thirty. [RTL matched the model every clock for all 60 hand-ins](../stranger/results-invented/rtl-verdicts.txt). None failed outright. Every miss earned “pass with host help”. The host [preloaded packet RAM with a constant lookup table](../stranger/results-invented/review.md). I predicted four shared misses. The three shared misses were receivers, `f03b`, `f05b` and `f18b`. The [manual](programming.md) now explains how firmware fills tables.

[RTL totals](protocol-coverage.md#rules) include host-assisted passes. LIN and MIDI count separately from UART.

- Transmit 58, receive 49, both roles 43.
- Only from blind hand-ins, 37 protocols.
- Invented protocols counted separately, 27 without host help.
- Excluded seven measurement decoders and seven signal formats.
- [Shipped catalogue](new-protocols.md#every-program-with-its-size), 72 programs covering 27 protocols.

I excluded 10,000 randomly drawn variants of one transmitter. The generator couldn’t build 4,767 at the requested rates. That fell within the [predicted range](../sw/tests/SWEEP-PROTOCOLS.md). All [5,233 feasible variants passed](../sw/tests/sweep-protocols/record/REPORT.md) on the model. They covered 96.9% of parameter pairs. The [RTL sample passed 40 of 40](../sw/tests/sweep-protocols/record/RTL-SAMPLE.md) in lockstep.

### Three protocols at once

Direct memory access, or DMA, fed UART and SPI from circular buffers on the FPGA. I [reloaded the third engine](../test/board/declarations/2026-12-14-swap3.md) 20 times between WS2812 and I²C. Neither stream shifted by one clock (20 ns) on the wire. [16 of 16 checks passed](../test/board/2026-12-14-lab/swap3/verdict.json).

- UART at `115,741 Bd` sent 676,558 frames without gaps or framing errors.
- SPI at `961.5 kHz` sent 3,512,898 correct words.
- WS2812 sent 5,223,883 correct bytes. [All `41,791,064` bits met WS2812B V5 timing](verification.md#records-behind-the-write-up) for highs and in-phase lows.
- I²C passed all ten phases at both ends.

UART start intervals and SPI periods stayed within ten nanoseconds of their means. Both off-record [controls failed](../test/board/2026-12-14-lab/README.md). `freeze1` stalled UART one clock per swap. The checker [caught a `25 ns` deviation](../test/board/2026-12-14-lab/diag/swap3-control-freeze1/verdict.json). `imem7` overwrote every program. Across [sixteen RTL swaps](../test/swap3-rtl/README.md) with three seeds, unaffected pins matched an undisturbed run every clock.

## How it works

A protocol is a timing agreement. A UART receiver samples the wire at set times. If a 1 takes longer to send than a 0, the receiver can misread a bit.

Like the RP2040’s [programmable I/O](programming.md#appendix-chronium-compared-with-rp2040-pio-and-ti-pru), or PIO, Chronium gives instructions predictable timing.

| Task | Demo board’s RP2350B PIO | Chronium |
|---|---|---|
| UART, SPI, LEDs | Faster, mature, already fitted | Separate chip |
| CAN acknowledgement | [can2040](https://github.com/KevinOConnor/can2040) needs CPU | Engine checks and answers |
| USB reply | [Pico-PIO-USB](https://github.com/sekigon-gonnoc/Pico-PIO-USB) needs CPU | Engine replies |
| Ethernet checksum | [Pico-10BASE-T](https://github.com/kingyoPiyo/Pico-10BASE-T) prepares it | Engine appends it |

I’d use PIO for simple jobs and Chronium for time-critical replies. I compared source without side-by-side builds.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

*The host loads programs over SPI. Each engine has its own checksum unit and line decoder.*

A fourth engine [failed to route](asked-where.md). Simultaneous fetches need separate single-port memories. Each holds 512 instructions. DMA feeds frames from shared packet RAM. [Four clocks per SPI half-cycle](isa.md) limit program writes to one per `16 × 8 = 128` clocks.

A tick lasts `CLKDIV + 1` clocks. Instructions take `1 + delay` ticks plus waits. The [UART transmitter](../sw/programs/uart_tx.pasm) starts with `X = 7`.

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

The jump tests a counter. Every bit takes eight ticks.

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

The assembler counts from `pull`.

```text
; after `pull` (line 8) completes:
;   line    9 set pins, 0      [7]             SET pins (value): tick 1
;   line   11 out pins, 1                      OUT pins (value): tick 9 + 8k (k = 0..7)
;   line   13 set pins, 1      [5]             SET pins (value): tick 73
;   line    8 pull                             waits for TX FIFO word (pull): from tick 80
; not flagged (X = 7): data cannot move a pin write to another tick; it chooses only the values written and, through a `skip`, whether a listed write happens. Tested, not proved: docs/timing-soundness.md
```

### Three timing checks

**Published limits.** At 50 MHz, [168 of 169 parameters](spec-audit.md) met spec across twenty protocols. Only the Modbus stop bit missed. On ideal model pins, [34 of 48 programs met every checked limit](spec-judges.md). Two violated limits. Twelve had no checkable spec. All 48 of 48 controls failed.

**Timing classes.** I [declared timing classes](../sw/tests/TIMING-ALL72.md) for every shipped program. A [private runner](../sw/tests/TIMING-ALL72-RESULTS.md) tested the model with a bounded set of values. These are tests, not proofs.

| Class | Observed | Exceptions |
|---|---|---|
| Fixed | Sixteen | `vga_sync` not exercised |
| Payload-blind | Nine | `swd` moved up to `57 ticks` |
| Follows line | Six | `dali` moved up to `8,954 ticks`, open drain only |
| Timing is data | Five | Replay alignment missed |
| Bounded | Two | `ws2812_bridge` exceeded its bound in one of seven environments |
| Not exercised | 6 of 73 | Includes `vga_sync` |
| No pins | Twenty-five | — |

I reclassified `swd` and `dali` as bounded.

**Timing guarantee.** The [assembler’s tested but unproved check](timing-table.md) qualifies 17 of 48 pin-driving programs. A solver [proved 9 of 17 end to end](timing-soundness.md#per-program-proofs). Eight hit solver limits.

Only UART transmit and the SPI controller qualify among the brief’s protocols. Seven allow edges to move by design, regardless of solver depth.

- I²C stretches clocks. PS/2 follows the device clock.
- CAN arbitrates. USB inserts bits.
- Ethernet, JTAG and SWD take variable lengths.

[Theorem one](../formal/ni_timing.v) ties timing to program decisions. The [pad proof](verification-details.md#the-property-in-standard-terms-and-why-it-is-not-vacuous) checks a `2-safety` hyperproperty by self-composition. Two chips run identical code with different data. Configuration, host schedule and decision inputs agree. Their opportunities to change pins match every half clock, indefinitely. Cover checks reach every specified case. A deliberately leaky program fails.

[Bounded cycle-exact proofs](../formal/prog/) cover `uart_tx`, `uart_rx`, `spi_master`, `i2c_master` with stretching and `eth_tx`. They exclude the shipped `eth_tx_fcs`.

## Measured on an FPGA board

### A scope and real devices (10 December)

![Two scope traces with infinite persistence. Top, a tone program the timing tool flags: edges at irregular positions. Bottom, the UART transmitter: every edge on a line a whole number of 8.64 microsecond bit times after the trigger, nothing between](figures/scope-grid.svg)

*The [scope](verification.md#lab-session-10-december-every-result) shows irregular tone edges above, UART on its grid below.*

![Three histograms of the reflex delay on the board, with no traffic, with the host busy talking to the chip, and with the host rewriting a program. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*[Input-to-response delay](board-probe.md) varies by one clock. Program writes occasionally add another.*

### The nine protocols in the brief

<a id="named-protocols"></a>

On a Basys 3 FPGA, Chronium exchanged data with real devices over all nine protocols. For PS/2 the result of record is a FAIL, and the pass came on a rerun that met the rerun rule only in part.

![Nine tiles, one per protocol in the brief, each with its peer device, a one-line result and one square per 14 December run of record. UART, XIAO RP2040 and CP2102: transmit passed at all 3 rates; receive passed at the 2 lower rates and FAILed at 1.56 MBd; runs: harness fault, harness fault, harness fault, pass (two host-link timeouts and one board unplugged from USB). SPI, Pico: controller FAIL, then passed on rerun 2; harness fault, FAIL, pass, pass. I²C, SGTL5000 and RP2040: both devices answered (10 Dec). USB, a Mac: typed into a Mac (10 Dec). Ethernet, XIAO: lwIP answered 10 of 10 pings (10 Dec). JTAG, ESP32: passed once scans were split; pass, FAIL, FAIL, FAIL, pass. SWD, RP2040: port IDs and a boot ROM word, first run; pass. PS/2, PIC24 bridge: FAIL (typo, LED errors), passed on rerun 2; harness fault, FAIL, pass. CAN, Teensy FlexCAN and TI C2000: transmit FAIL, then passed; receive passed from a Teensy and from a C2000; FAIL, FAIL, FAIL, pass, FAIL, FAIL, pass, pass, pass.](figures/wu-nine-real.svg)

| Protocol | Peer | Result | Rerun |
|---|---|---|---|
| [UART](lab-2026-12-14.md#uart) | XIAO, CP2102 | Fast receive FAIL | Lower rates passed with retries |
| [SPI](lab-2026-12-14.md#spi) | Pico | Device GO, controller FAIL | GO after reset |
| [I²C](../test/board/2026-12-10-lab/README.md) | SGTL5000, RP2040 | Codec and our script answered | — |
| [USB](lab-2026-12-14.md#usb) | Mac | Mac accepted keystrokes | — |
| [Ethernet](lab-2026-12-14.md#ethernet) | XIAO | Our firmware’s lwIP answered 10 of 10 pings | — |
| [JTAG](lab-2026-12-14.md#jtag) | ESP32 | BYPASS failed | Passed after host tool split scans |
| [SWD](lab-2026-12-14.md#swd) | RP2040 | IDs and ROM word | — |
| [PS/2](lab-2026-12-14.md#ps2) | PIC24 bridge | First rerun FAIL | Second passed after typo fix. LED errors unexplained |
| [CAN](lab-2026-12-14.md#can) | Teensy, TI C2000 | Teensy TX FAIL, RX FAIL. C2000 [FAIL](../test/board/2026-12-14-lab/can-chosen-c2000/README.md) | Teensy TX GO, RX GO with a revised sender. [C2000 GO](../test/board/2026-12-14-lab/can-chosen-c2000-rerun1/README.md), 24 of 24 frames |

The [C2000 host test](../test/board/declarations/2026-12-14-can-chosen-c2000.md) recorded FAIL, then GO on rerun 1 after the bus pull-up was connected. Chronium decoded and acknowledged every frame. The transmit error counter stayed at zero.

![A dark text-editor window holding the word Chronium in ASCII art, a drawing of a chip labelled CHRONIUM v5, IHP 130 nm, 0x5045, and two lines: Typed by Chronium, acting as a USB keyboard. Low speed USB, bit by bit, at 50 MHz. Hello, Mac!](media/board/usb-keyboard-mac-textedit.png)

*Typed by Chronium. [Clip](media/board/usb-keyboard-mac.mp4)*

| [Runs of record](../test/board/2026-12-14-lab/README.md) | Total | PASS | FAIL |
|---|---|---|---|
| 9–14 December | 34 | 18 | 16 |
| Of those, 14 December | 26 | 13 | 13 |

I published every FAIL, including two harness faults, and 41 off-record diagnostics. All [83 witness folders](../test/board/README.md) verified. Six declared rows never ran.

## From model to layout

I used yosys-smtbmc for proofs, cocotb with Icarus for chip tests, Verilator for replay and sigrok for decoding.

| [Gate tests passed](../README.md#claims-evidence-rerun) | Cell delays only, three corners | [With wire delays and setup/hold](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422) |
|---|---|---|
| 178 of 178 | 50 MHz | — |
| 181 of 181 | 60 MHz and 66 MHz | 50 MHz typical only |

Memories are untimed throughout. All [507 violations](gl-slow66.md) involved reset or synchronisers.

### Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The [layout](v5-layout-notes.md#lock-layout-sign-off) fills 8 × 4 tiles. Cells and memories occupy 61.4% of the core.*

The layout passes at 66 MHz under the template’s four-nanosecond I/O constraints. Only 50 MHz [passed every setup case](signoff-extra.md) under my constraints. Worst slack was +1.399 ns. Input hold can be negative. Reset is unsynchronised.

**[External hardware / Pmods](tt-demoboard.md#pins-and-pmods)**

Loopback needs none. Transceivers connect through Pmods.

## What the checks caught

I wish I’d timed the [host link](../stranger/ROUND6-BOARD-RESULTS.md) sooner. Reads took 16 ms.

- [Gate simulation](verification.md#3-two-bugs-found-by-verification) caught a pin dropping as reset released it.
- WS2812 decoded but [failed V5](verification.md#records-behind-the-write-up). The [11-tick replacement passed](../test/board/2026-12-14-lab/swap3/README.md).
- Tests caught [271 of 300 mutations](../README.md#claims-evidence-rerun) as declared and [282 of 300](verification.md#4a-the-tool-chosen-mutants-that-survived) on final RTL. Of the 18 left, 15 cannot change the chip's behaviour (12 proved by an equivalence check, 3 argued) and 3 were test gaps, now closed.

I corrupted signals, messages and programs.

| Controls | Predicted beforehand | Rejected | What got through |
|---|---|---|---|
| [Round 5](../stranger/ROUND5-CONTROLS-RESULTS.md) | [434, 390 to 480](../stranger/ROUND5-CONTROLS.md) | 514 of 607 | Both judges agreed. Seventy-nine within tolerance, eight ignored, six real weaknesses |
| [Invented](../stranger/INVENTED-RESULTS.md#controls) | All or all but one | 531 of 533 | Prediction missed. Damage hit an idle gap and unsampled data |
| [Variant sweep](../sw/tests/sweep-protocols/record/ACCEPTED-CONTROL.md) | — | 179 of 180 | The net rate error stayed within tolerance on a short frame |

## How I used AI

I wrote no code. I made decisions, ran the 14 December bench and board reruns, and wrote the title, opening, problem and Key takeaways.

[`Claude Opus 5.5`](ai-usage.md) built most hardware, software, tests and proofs. `Claude Fable 5.2` proposed designs and reviewed claims. OpenAI’s GPT `gpt-6.3-astra` via Codex wrote much of this write-up, all thirty-eight cross-vendor hand-ins and thirty invented-round hand-ins. GPT contributed RTL, timing, layout and proofs.

I used flat Claude and ChatGPT subscriptions. The AI cost about $2,000 by my estimate, and the [blind-round sessions](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/ai-usage.md#costs) within that would have been about $300 at list API prices. I paid no API bills. GitHub Actions time worth about $1,800 at list price was free for a public repository. Private runs used my own PCs.

## Limits

<a id="what-it-does-not-do"></a>

### Breaks a published spec

- **Modbus and VGA.** Without parity, DMA-fed `uart_tx` sends one stop bit where Modbus requires two. [`vga_sync`](spec-judges.md#violations) produces `25.000 MHz`, below VESA’s `25.175 MHz ±0.5%`.
- **CAN.** At 66 MHz, [`can_rx` misses tolerance](spec-judges.md#clock-ratio-sweep) from `125 kbit/s` up. The wired-AND bench bus lacked transceivers, outside `ISO 11898-2`. The C2000 sent standard IDs at `500 kbit/s`.
- **Wiring.** Ethernet used two logic wires. USB missed electrical limits.

### Rests on our own reading

- **Judging.** Claude wrote every task sheet, hidden test and ruling. Counting host lookups literally gives [24 of 30](../stranger/XVENDOR-RESULTS.md) in phase B. Counting `ir_rc6` as a breach gives 23 of 30. A kit test wrongly expected no hand-ins.
- **Weak judges.** Six wrong traces passed. The judges missed two each for `ieee488` and `sle44xx`, plus `lpc` and `signature`.
- **Harness.** [Round 5](../stranger/ROUND5-DEVIATIONS.md) split sigrok jobs after GitHub’s six-hour cap. Only the model bench honoured reset requests for `spi` and `wiegand`. RTL pins matched their lockstep model throughout.
- **Ambiguous clock.** Our [`aud` sheet](../stranger/XVENDOR-RESULTS.md#analysis-of-the-aud-failure) left the reference edge open. Tests spaced falls evenly. GPT assumed regular rises with one clock spare. On model and RTL, `wait` began high and missed a rise. It needed low first.
- **UART glitches.** At 1,562,500 Bd the payload matched despite 4 stray bytes and 1 overflow. [Simulated glitches](uart-rx-limits.md) on the unpulled input reproduce both. Setup glitches are likely but unproven.

### Never tested

- **Silicon.** The [demo-board loader](tt-demoboard.md) ran only in simulation. Static timing uses IHP’s Liberty files. [Greyhound](https://github.com/mole99/greyhound-ihp-bringup/tree/main/greyhound_v1) ran its CPU with `1024x16` RAM on SG13G2 without a published memory test. A [smaller SRAM](https://tinytapeout.com/chips/ttihp0p2/039) passed a read/write test. I found no `512x16` result, no SG13CMOS5L result and no access-time measurements.
- **UART streams.** The proof covers one frame. [Gapless streams fail](uart-rx-limits.md) above `+1.3%` in simulation. A `0.4`-bit gap restores the single-frame range.
- **Reload.** Only engine two, never at gate level. During five off-record trials I fixed checker overrun and [amended the declaration](../test/board/declarations/2026-12-14-swap3.md) before recording. Resolution was ten nanoseconds, five for UART. No LEDs. Reset gap untested. Only simulation checked chip select.
- **Host help.** The host did CAN transmit CRC and stuffing, USB descriptors and Ethernet framing.

[Full limits and proof assumptions](verification.md#4-known-limits)

## Key takeaways

I set out to make pin timing predictable. The WS2812 test taught me why predictability alone is insufficient. A decoder read the message even though the pulses fell outside the specified limits. Checking the schedule against the datasheet mattered just as much as proving it stayed fixed.

Some transmitters that passed in RTL ran out of data mid-frame because the board’s host link was too slow.

Independent checks gave me confidence in the AI-built hardware. Other people built sigrok’s decoders, the sign-off tools and the devices on my bench.

## Check it yourself

The [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1) has everything installed.

- macOS: `brew install python@3.12 yosys yices2`
- Ubuntu 24.04: `sudo apt install python3-venv python3-dev iverilog make`, plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH`

Once, from the repository root: `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see |
| --- | --- | --- |
| 1. UART | `(cd sw && python3 hello_uart.py)` | `Hi` |
| 2. Engine proof | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` |
| 3. Lockstep (`./reproduce.sh --only cosim -j4`) | [CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) | lockstep, 1,000 runs × 20,000 clocks (20 million) |
| 4. Earlier Maple Bus | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` |
| 5. Decoders | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` |
| 6. UART timing | `(cd sw && python3 -m pemu.asm --timing programs/uart_tx.pasm)` | `not flagged (X = 7): data cannot move a pin write to another tick` |

[CI](../tools/readme_literal.py) fails if the quoted timing verdict changes. On macOS, run check 3 in the Codespace.
