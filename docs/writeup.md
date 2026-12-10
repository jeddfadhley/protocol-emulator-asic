<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition.
The first sentence is STORY_SENTENCE in docs/site/sitenums.py, verbatim; the numbers are sitenums values
(tools/selfcheck.py checks both). The site (docs/site/front.py) links these "## " headings: Measured on a
real board, Protocols, Hardware and area, Limits and reproduction, Check it yourself. Keep those names;
tools/readme_literal.py runs the "Check it yourself" table literally.
The first figure becomes the page's opening picture. docs/figures/make_writeup_figures.py draws every wu-*.svg.
-->

# Chronium: a protocol chip whose pin-change instants you can calculate

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves](figures/wu-claim.svg)

*Top: a transmitter written the usual way, branching on each bit (not a shipped program; the assembler flags it). Bottom: the shipped one. The dashed lines are fixed by the program; the data only chooses which of them carry an edge.*

**Chronium runs hardware protocols as firmware. The program fixes the instants at which a pin can change; the data only chooses whether it does.**

This holds for programs whose branches and waits do not depend on the data; the timing tool says which programs qualify. Of the 47 shipped pin-writing configurations, 18 qualify for the all-data guarantee and 29 are flagged by the tool; UART transmit and the SPI controller qualify, and the flagged required protocols are listed [below](#checked-by-a-tool-for-every-program).

This is proved on the chip's RTL (with the memories, SPI front end and MAC as free inputs), checked by a tool for every shipped program, and measured on an FPGA board. [Check it yourself](#check-it-yourself) · [Manual](isa.md) · [Pins](../info.yaml)

| | |
|---|---|
| Process and size | IHP 130 nm (SG13CMOS5L), Tiny Tapeout 8 × 4 tiles |
| Inside | 3 programmable engines, 16-bit instructions, 512 words of program memory each |
| Clock | firmware assumes 50 MHz (Tiny Tapeout has confirmed 60 MHz is fine); the layout is signed off at 66 MHz under the Tiny Tapeout template's I/O constraints (4 ns I/O delay, 6 fF load; no project SDC) |
| Status | layout passes Tiny Tapeout's flow checks; the same RTL runs on a Basys 3 FPGA board |

## The problem

The competition asks for one chip that speaks UART, SPI and I2C, then USB, Ethernet, JTAG, SWD, PS/2 and CAN.

A fixed circuit per protocol cannot learn a new one. A small CPU can, but then an edge lands wherever the code path puts it, and most protocols are defined by timing. Chronium is a programmable engine whose edge times follow from the program by a rule you can apply by hand.

## The timing guarantee

An engine moves in **ticks**: one tick is `CLKDIV + 1` chip clocks. Every instruction takes exactly `1 + delay` ticks, plus any ticks spent waiting, and can change pins at no extra cost. [Tick rule](isa.md#21-ticks-and-timing)

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*The shipped UART transmitter. Each data bit is 8 ticks whatever its value, so every edge time is a sum.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

### Proved

A solver compares two copies of the whole chip running the same program with different data. For runs of any length, on all 15 protocol output pins (every driven pad except SPI MISO), the set of instants at which either copy can change a pin is the same, as long as both copies' branches and waits decide the same way. The data can still choose which of those instants carry an edge: a `skip` can cancel one listed write and leave a later one. 48 deliberately weakened versions of the proof must fail, and all 48 do. [Statement and assumptions](verification.md#2-the-timing-guarantee-step-by-step) · [run 48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770)

Two more proofs support it:

- **Reflex.** A shipped program waits for an input to fall, then raises an output. The output rises exactly 3 clocks after the clock edge that sees the input. Host traffic and the other engines cannot move it; each host write into that engine's own program memory adds exactly one clock. [Theorem](../formal/lat_reflex.v)
- **The manual matches the engine.** One engine's RTL matches a spec written from the manual, tick by tick, from any reachable state, for any instruction word; 15 of 15 planted errors are caught. It does not cover clocks where the host or DMA touches that engine, or the shared packet RAM, DMA and multiplier. [formal/isa.sh](../formal/isa.sh) · [run 48385506852](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852)

### Checked by a tool, for every program

The proof has a condition: branches and waits must decide the same way. The assembler's timing pass tells you whether your program meets it, and lists the tick of every pin write. If its search stops at its state limit it prints `INCOMPLETE: no guarantee` and exits non-zero; such a program does not qualify.

```
$ python3 -m pemu.asm --timing programs/uart_tx.pasm
; after `pull` (line 8) completes:
;   line  9 set pins, 0   [7]    SET pins (value): tick 1
;   line 11 out pins, 1          OUT pins (value): tick 9 + 8k (k = 0..7)
;   line 13 set pins, 1   [5]    SET pins (value): tick 73
; no decision on data changes when a pin is written
```

| Of the 72 shipped program configurations | |
|---|---|
| 18 | write pins on fixed ticks for all data |
| 29 | are flagged: a length, a duration or a received bit can move a write, and the tool names the line |
| 25 | write no output pin |

So of the 47 shipped pin-writing configurations, 18 qualify. Among the required protocols, UART transmit and the SPI controller qualify; these are flagged, each because the protocol makes timing depend on the data:

| Protocol | Why the tool flags it |
|---|---|
| I²C (`i2c_master`) | START and STOP flags in each host word decide which bus condition is written next |
| USB (`usb_ls_tx`) | packet length is data: bit stuffing makes it depend on the bytes, and the end-of-packet marker ends the loop |
| Ethernet (`eth_tx_fcs`) | the frame length comes in the host's word, so where the frame ends is data |
| CAN (`can_tx`) | the transmitter reads the bus back for arbitration and ACK and stops driving when it loses, as CAN requires |
| JTAG (`jtag`) | the cycle count (1 to 64) is in the command word, so where a scan ends is data |
| SWD (`swd`) | the command word sets each phase's bit count and direction (read or write) |

On the reference model with random data, 210,234 edges all fell on a listed tick, with 0 mismatches. This part is a test, not a proof. [Timing table](timing-table.md)

## Measured on a real board

The same RTL was loaded onto a Basys 3 FPGA board. A XIAO RP2040 microcontroller timed the pins, sampling every 5 ns. [Method and raw data](board-probe.md)

![Three histograms of the reflex delay on the board, with no traffic, with the host hammering the chip, and with the host writing program memory. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The reflex band is one clock (20.0 ns) wide and does not move when the host is busy. Through a 5 ns sampler a one-clock spread fills a band one clock plus one sample wide (pink); the outline is the expected bar heights. The band's position is the board's wire delay, fitted. The 8 late edges sit in the band one clock later, the one case the proof allows.*

Also on the board: a DMX-to-LED bridge put 5,000 of 5,000 frames inside a 120 ns window (width as predicted; its position was corrected by one clock after the run); 131 million bits through the on-chip loopback (no wire) had 0 errors; ten one-pin protocol captures decode in `sigrok-cli`; VGA runs on a monitor. [Board results](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html#on-the-board)

### One board result is a FAIL

Each board run is a **witness folder**: raw captures, logs, commands, and every datasheet limit next to the value measured from the raw files. One command re-hashes and re-measures all of it. [test/board](../test/board/README.md)

Writing the limits down found a fault. The WS2812 LED capture decodes correctly, but both low times were outside the datasheet's ±150 ns: 955 to 960 ns and 355 to 360 ns.

![Four rows, one per WS2812 pulse width, each with the datasheet window, the value measured on the board and the value the corrected firmware gives; both measured low times sit just outside their windows](figures/wu-ws2812.svg)

*The firmware was retimed ([d41a6622](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622)); the new widths are calculated from the tick rule. That run's verdict stays FAIL; the board was then recaptured with the fix and the low times measured 835 to 840 ns and 470 to 480 ns, inside the windows.* [The run](../test/board/2026-12-09-capture/README.md) · [The recapture](../test/board/2026-12-09-capture-ws2812/README.md)

Of the 10 witness folders, 4 record a FAIL: this one; an earlier run that failed on a host-tool bug since fixed; a set of controls broken on purpose, which showed that the edge-against-model check misses a clock-divider error that the datasheet windows catch ([controls](../test/board/2026-12-09-controls-broken/README.md)); and the XIAO-to-Chronium UART run with stray bytes at 1,562,500 Bd ([reverse](../test/board/2026-12-09-xiao-uart-hw-reverse/README.md)). All are kept.

## Architecture

Three identical engines share the pins and two helpers, so three protocols can run at once without sharing a schedule.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

| Part | What programs use it for |
|---|---|
| Side-set and `late`: pin writes attached to any instruction, optionally half a clock later | clocks, chip selects, Manchester half-bits |
| Waits with timeout | start bits, clock stretching, end of frame |
| CRC unit, any polynomial up to 32 bits | CRC-5 to CRC-32, parity, XOR checksums |
| Line decoder: NRZI, bit unstuffing, Manchester, clock recovery | USB, CAN and Ethernet receivers |

The instruction set follows the RP2040's PIO; the additions are timeouts, the CRC unit, the line decoder and half-clock outputs. [Overview](isa.md#overview)

## Protocols

Every protocol the brief names is a short program, checked mostly by code the project did not write: sigrok's open-source decoders, or a proof against the protocol's rules; two rows use the project's own device models. All of this is simulation. [Catalogue of 27 protocols](new-protocols.md#every-program-with-its-size)

| Protocol | Program (instructions) | Checked by |
|---|---|---|
| UART | `uart_tx` 6, `uart_rx` 11 | sigrok; proof |
| SPI controller and device | `spi_master` 4, `spi_device` 19 | sigrok; proof (controller) |
| I2C controller | `i2c_master` 27 | sigrok; proof |
| USB low speed | `usb_ls_tx` 8, `usb_ls_rx` 10; device 346; keyboard 363 | sigrok |
| USB full speed, receive | `usb_fs_rx` 36 | device model |
| 10BASE-T Ethernet | `eth_tx_fcs` 31, `eth_rx_line` 31 | proof (`eth_tx`); device model |
| JTAG, SWD, PS/2 | 7, 13, 29 | sigrok |
| CAN | `can_tx` 21, `can_rx_line` 42 | sigrok |

The USB device is also a boot keyboard: a simulated host enumerates it, polls it and reads the key reports for "Chronium", and every reply starts 117 clocks after the host's packet. It has not been plugged into a real computer. [USB device](usb-device.md#hid-keyboard)

## Protocol draw results

**68 of 68**: every sigrok logic-level decoder has a transmitter written blind by a fresh AI agent that sigrok accepts. 60 at the first attempt (Round 3, strict rules); 8 in Round 4 (seven retakes and ir_irmp's first attempt); one of those, ir_irmp, passed with host help in a follow-up judged after a harness fix, not counted in Round 4. Under the pre-registered counting rules the tallies stay as published: 60 strict and 65 raw after Round 3 ([results](../stranger/ROUND3-RESULTS.md)); Round 4, 7 of 8 ([run 48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499)), with ir_irmp not judged there and its follow-up reported separately ([run 48418378555](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418378555), [results](../stranger/ROUND4-RESULTS.md)). The 68 are 61 protocols and 7 measurement decoders. 43 protocols and the 7 measurement decoders were new to the chip; 18 it already ships, rewritten blind. Fresh AI agents had the manual, the example programs, the assembler, the reference model, the judge and the sigrok decoder's source, and no project history; it is not a hidden test. [Every decoder and its outcome](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Rules](../stranger/README.md#the-rules)

Rerun through the real SPI pins on the RTL, 18 of 20 drawn attempts decode. LFAST and FlexRay fail there: they need a host word every 100 to 160 clocks, and an SPI write takes about 220. [run 48377566561](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377566561)

**Maple Bus**, the Dreamcast controller bus, shows an agent using the chip in a way nobody designed. Each frame ends with the XOR of its bytes and the chip has no XOR instruction, so the agent set the CRC polynomial to x⁸ + 1, which computes exactly that. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus)

## Verification

Each layer from model to layout is checked against the layer before it; the board is checked against predictions.

![Five steps left to right: model, RTL, gates, layout and board, each checked against the one before](figures/wu-ladder.svg)

*From the manual to the board.*

| Check | Result |
|---|---|
| RTL against the model, every clock | 20 million random clocks ([run 48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550)) |
| A second model written from the manual alone | agrees in 650 of 650 runs |
| Gates equal RTL | 2,813 comparison points, all equal ([run 48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294)) |
| Layout read back from the GDS | 40,492 nets and 94,829 instances match the sign-off netlist; proved equal to the RTL ([run 48418705299](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299)) |
| Timed gate-level tests (cell delays from the sign-off SDF; wire delays, setup/hold checks and SRAM timing not included) | 178 of 178 at three corners ([run 48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514)) |
| Tool-chosen mutants | 282 of 300 killed ([run 48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)) |

The 18 surviving mutants were then examined one by one: 15 cannot change any pin or bus read, and 3 were real test gaps, now covered by new tests, leaving 0 open. The score stays 282, because those tests were written after seeing the survivors. [Triage table](verification.md#4a-the-tool-chosen-mutants-that-survived)

Two faults the checks found in the chip's own flow: a pin driven high fell briefly when reset released it (seen only at gate level, fixed in the pad logic), and the first timed gate-level runs failed at every corner (faults in the tests, not the chip). [All checks, with runs](verification.md)

### How AI was used

AI wrote all of it: AI tools (Claude, and for some RTL and proof work OpenAI's GPT) wrote the RTL, model, assembler, firmware, tests, proofs and documents; the owner directed the work, made the decisions and ran the hardware. No claim counted until a check confirmed it, preferably one the AI did not design: sigrok, the sign-off tools or the board. [How AI was used](ai-usage.md)

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout: three engines, four memories.*

| | |
|---|---|
| Memories | three 512 × 16 SRAM blocks (programs), one 1,024 × 16 (packet RAM) |
| Setup slack at 66 MHz, slow corner | +0.617 ns |
| DRC, LVS, antenna | 0, 0, 0; precheck passes; KLayout DRC, and LVS with the SRAMs as abstracts (the [GDS read-back](layout-eq.md) covers that gap) |

Area of the signed-off layout, from the flow's final cell report ([sign-off run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)). The core is 1,208,173 µm² (8 × 4 tiles); percentages are of the core.

| Kind | Cells | Area (µm²) | Share of core |
|---|---|---|---|
| SRAM macros (three 512 × 16, one 1,024 × 16) | 4 | 215,602 | 17.8% |
| Logic (combinational cells and inverters, tie cells included) | 24,309 | 232,009 | 19.2% |
| Flip-flops and latches | 2,430 | 119,097 | 9.9% |
| Timing-repair buffers (hold, slew, capacitance) | 13,079 | 159,898 | 13.2% |
| Other buffers and clock tree | 616 | 14,537 | 1.2% |
| Antenna diodes | 111 | 604 | 0.1% |
| **Placed total** | **40,549** | **741,747** | **61.4%** |
| Fill | 54,280 | 422,525 | 35.0% |

Utilisation is 61.4% with the macros and 53.0% of the area the macros leave. The design is limited by routing, not by area: placement density is capped at 55% because 60% and 65% do not route (`src/config.json`), and about a third of the placed standard cells are repair buffers. Two trials of a fourth engine did not route.

Built in CI with Tiny Tapeout's flow. [Sign-off run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)

## Limits and reproduction

- No silicon. The same RTL runs on a Basys 3 FPGA board. An XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (cause not found) leave that witness a FAIL. No I²C, SPI or USB device has answered yet.
- The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits do not depend on the data (18 of the 47 shipped pin-writing configurations).
- The blind tests were transmitters judged in simulation; the agents could read the decoder source.
- Through SPI a register write takes about 220 clocks, so FlexRay and LFAST cannot be fed fast enough.

The USB keyboard and three real-device tests have run in simulation only. [Bench plan](real-devices.md) · [All limits](verification.md#4-known-limits)

## Check it yourself

Once, from the repository root (Python 3.12; check 2 also needs yosys and yices, and check 3 run locally needs Icarus Verilog; all are in the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1), or install them: macOS `brew install python@3.12 yosys yices2` plus Icarus Verilog 12 built as in [test/README.md](../test/README.md#icarus-verilog-12-on-macos) (Homebrew's Icarus 13 rejects the RTL); Ubuntu 24.04 `sudo apt install python3-venv iverilog make` plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH`, so that its newer Icarus does not replace Ubuntu's Icarus 12): `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see | Record |
|---|---|---|---|
| 1. A 6-instruction program sends text on a pin (1 s) | `(cd sw && python3 hello_uart.py)` | `Hi` | [Program](../sw/hello_uart.py) |
| 2. Data cannot add a pin-change instant in one engine, for runs of any length; 17 weakened versions must fail (1 min) | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` | The whole-chip version (all 15 outputs at the pads, 48 broken versions, 47 min): [CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) |
| 3. The RTL equals the Python model on every clock (in CI; 15 min locally with `./reproduce.sh --only cosim -j4`) | open the run | lockstep, 150 random programs x 3,000 clocks per CI run; 20 million random clocks in the long run | [Long run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) |
| 4. A protocol drawn by a public beacon and written by a fresh AI agent passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | [sigrok-cli replay](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |
| 5. Shipped firmware passes sigrok's protocol decoders (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` | [sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |

All checks at once: `./reproduce.sh -j4` (30 to 45 minutes on four cores). Sign-off facts: IHP 130 nm, 8 × 4 tiles, signed off at 66 MHz (setup slack +0.617 ns at the slow corner), firmware at 50 MHz, [gds run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016).
