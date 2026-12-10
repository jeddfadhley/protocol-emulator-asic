<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition.
The first sentence is STORY_SENTENCE in docs/site/sitenums.py, verbatim; the numbers are sitenums values
(tools/selfcheck.py checks both). The site (docs/site/front.py) links these "## " headings: Measured on a
FPGA board, Protocols, Hardware and area, Limits and reproduction, Check it yourself. Keep those names;
tools/readme_literal.py runs the "Check it yourself" table literally.
The first figure becomes the page's opening picture. docs/figures/make_writeup_figures.py draws every wu-*.svg.
-->

# Chronium: a protocol chip whose pin-change instants you can calculate

![Two panels, each sending the bytes 0x55 and 0x0F. Top, a transmitter that tests each bit and branches: its edges land up to 400 ns after the dashed tick lines, depending on the data. Bottom, the shipped Chronium transmitter: with the second byte 6 edges vanish and none moves](figures/wu-claim.svg)

*Top: a transmitter written the usual way, branching on each bit (not a shipped program; the assembler flags it). Bottom: the shipped one. The dashed lines are fixed by the program; the data only chooses which of them carry an edge.*

**Clock-correct.** The data can't move an edge.

**Chronium runs hardware protocols as firmware. The program fixes the instants at which a pin can change; the data only chooses whether it does.**

## The problem

The competition asks for one chip that speaks UART, SPI and I2C, then USB, Ethernet, JTAG, SWD, PS/2 and CAN.

A fixed circuit per protocol cannot learn a new one. A small CPU can, but then an edge lands wherever the code path puts it, and most protocols are defined by timing. Chronium (IHP 130 nm, Tiny Tapeout 8 × 4 tiles) has three programmable engines whose edge times follow from the program by a rule you can apply by hand.

This holds for programs whose branches and waits do not depend on the data. A timing tool flags programs that fail this; it is tested, not proved. Of the 47 shipped pin-writing configurations, the tool qualifies 16 and flags 31; that split comes from the tool, not the proof. Three things back the claim: a proof on the chip's design, the tool, and measurements on an FPGA board. [Check it yourself](#check-it-yourself) · [Manual](isa.md) · [Pins](../info.yaml) · [Chip facts](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html#the-chip)

## The timing guarantee

An engine moves in **ticks**: one tick is `CLKDIV + 1` chip clocks. Every instruction takes exactly `1 + delay` ticks, plus any ticks spent waiting, and can change pins at no extra cost. [Tick rule](isa.md#21-ticks-and-timing)

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*The shipped UART transmitter. Each data bit is 8 ticks whatever its value, so every edge time is a sum.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

### Proved

A solver compares two copies of the whole chip running the same program with different data. The memories, SPI front end and MAC are free inputs. For runs of any length, on all 15 protocol output pins (every driven pad except SPI MISO), the set of instants at which either copy can change a pin is the same, as long as both copies' branches and waits decide the same way. The data can still choose which of those instants carry an edge: a `skip` can cancel one listed write and leave a later one. 48 deliberately weakened versions of the proof must fail (in a reduced harness: one step per clock, engines 1 and 2 off, no host reads), and all 48 do. [Statement and assumptions](verification.md#2-the-timing-guarantee-step-by-step) · [run 48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770)

Two more proofs support it. **Reflex:** a shipped program raises an output exactly 3 clocks after the clock edge that sees its input fall; host traffic and the other engines cannot move it, and each host write into that engine's program memory adds exactly one clock ([theorem](../formal/lat_reflex.v)). **The manual matches the engine:** one engine's RTL matches a spec written from the manual, tick by tick, from any reachable state, for any instruction word, and all 15 planted errors are caught (9 in the spec, 6 in a copy of the RTL); it does not cover clocks where the host or DMA touches that engine, or the shared packet RAM, DMA and multiplier ([formal/isa.sh](../formal/isa.sh) · [run 48385506852](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852)).

### Checked by a tool, for every program

The proof has a condition: branches and waits must decide the same way. The assembler's timing pass flags the data decisions it can see and lists the tick of every pin write. Data routed through a flag or a FIFO level is not tracked: the tool is tested, not proved. If its search stops at its state limit it prints `INCOMPLETE: no guarantee` and exits non-zero; such a program does not qualify.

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
| 16 | write pins on fixed ticks for all data |
| 31 | are flagged: a length, a duration or a received bit can move a write, and the tool names the line |
| 25 | write no output pin |

So of the 47 shipped pin-writing configurations, 16 qualify by this tool, among them UART transmit and the SPI controller, and only `uart_tx` is proved end to end. I²C, USB, Ethernet, CAN, JTAG and SWD are flagged. For I²C, USB, Ethernet and CAN the protocol makes timing depend on the data; for JTAG and SWD it is the firmware's design (the host's command word sets the cycle count), and for WS2812 a firmware choice (a 1 bit is one tick longer than a 0) ([reasons](timing-table.md)).

On the reference model with random data, 210,146 edges all fell on a listed tick, with 0 mismatches. This part is a test, not a proof. [Timing table](timing-table.md)

## Measured on an FPGA board

The same RTL was loaded onto a Basys 3 FPGA board. A XIAO RP2040 microcontroller timed the pins, sampling every 5 ns. [Method and raw data](board-probe.md)

![Three histograms of the reflex delay on the board, with no traffic, with the host hammering the chip, and with the host writing program memory. Each bar is one 5 ns sample. Every bar lies inside the pink predicted band, one clock plus one sample (25 ns) wide, and matches the outlined expected heights; in the last case 8 of 20,000 edges lie in a second, labelled band one clock later, which the proof allows during program-memory writes](figures/wu-board-reflex.svg)

*The reflex band is one clock (20.0 ns) wide and does not move when the host is busy. Through a 5 ns sampler a one-clock spread fills a band one clock plus one sample wide (pink); the outline is the expected bar heights. The band's position is the board's wire delay, fitted. The 8 late edges sit in the band one clock later, the one case the proof allows.*

Also on the board: a DMX-to-LED bridge put 5,000 of 5,000 frames inside a 120 ns window (width as predicted; its position was corrected by one clock after the run); 131 million bits through the on-chip loopback (no wire) had 0 errors; ten one-pin protocol captures decode in `sigrok-cli`; VGA runs on a monitor. [Board results](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html#on-the-board)

### One board result is a FAIL

Each board run is a **witness folder**: raw captures, logs, commands, and every datasheet limit next to the value measured from the raw files. One command re-hashes and re-measures all of it. [test/board](../test/board/README.md)

Writing the limits down found a fault. The WS2812 LED capture decodes correctly, but both low times were outside the datasheet's ±150 ns: 955 to 960 ns and 355 to 360 ns.

![Four rows, one per WS2812 pulse width, each with the datasheet window, the value measured on the board and the value the corrected firmware gives; both measured low times sit just outside their windows](figures/wu-ws2812.svg)

*The firmware was retimed ([d41a6622](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622)); the new widths are calculated from the tick rule. That run's verdict stays FAIL; the board was then recaptured with the fix and the low times measured 835 to 840 ns and 470 to 480 ns, inside the WS2812 and earlier WS2812B windows. The current WS2812B V5 datasheet asks for a 1-bit low time of at least 580 ns, so the [spec audit](spec-audit.md) lengthened it to 600 ns. That program has not been captured on the board yet.* [The run](../test/board/2026-12-09-capture/README.md) · [The recapture](../test/board/2026-12-09-capture-ws2812/README.md)

Of the 10 witness folders, 4 record a FAIL, and all are kept. [The four](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html#on-the-board)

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

Every protocol the brief names has at least one direction as a short program (the table says which), checked mostly by code the project did not write: sigrok's open-source decoders, or a proof against the protocol's rules; two rows use the project's own device models. All of this is simulation. [Catalogue of 27 protocols](new-protocols.md#every-program-with-its-size)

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

## Protocols nobody on the project wrote

**67 of 68**: sigrok logic-level decoders accept a transmitter written blind by a fresh AI agent: 60 of 68 at the first attempt, 67 with retries; the 68th passed in a labelled follow-up (ir_irmp, after a rig fix). Counted under the rules fixed before Round 3: 60 by the end of Round 3 (tests 1 and 2, the sweep and Round 3, each at its first attempt; draw 1's nine were written for the earlier v4 manual and pass unchanged on this chip's model) and 7 in Round 4 (second attempts by fresh agents: five after an access breach, two after a harness fault or a failed first attempt). Two counted passes use host help (morse, usb_power_delivery). Judged by sigrok on the reference model, transmitters only. The tallies as published: 60 strict and 65 raw after Round 3 ([results](../stranger/ROUND3-RESULTS.md)); Round 4, 7 of 8 ([run 48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499)). The sweep's attempts were committed after its seed was published ([sweep results](../stranger/SWEEP-RESULTS.md)). [Every decoder, and the follow-up](https://jeddfadhley.github.io/protocol-emulator-asic/results.html)

The 68 are 61 protocols and 7 measurement decoders. 43 protocols and the 7 measurement decoders were new to the chip; 18 it already ships, rewritten blind. Fresh AI agents had the manual, the example programs, the assembler, the reference model, the judge and the sigrok decoder's source, and no project history; it is not a hidden test. [Rules](../stranger/README.md#the-rules)

Rerun through the real SPI pins on the RTL, 65 of 68 attempts decode, and the RTL equals the model on every clock ([run 48439202059](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059), [pre-registered](../stranger/RTL-SPI-ALL.md)). LFAST and FlexRay fail there: they need a host word every 100 to 160 clocks, and an SPI write takes about 220; dcf77, at its declared 10 kHz clock, misses its first minute marker.

**Maple Bus**, the Dreamcast controller bus, shows an agent using the chip in a way nobody designed. Each frame ends with the XOR of its bytes and the chip has no XOR instruction, so the agent set the CRC polynomial to x⁸ + 1, which computes exactly that. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus)

## Verification

Each layer from model to layout is checked against the layer before it; the board is checked against predictions. The RTL matches the model every clock over 20 million random clocks ([run 48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550)), and a second model written from the manual agrees in 650 of 650 runs ([sw/indep/diff.py](../sw/indep/diff.py), a step of every CI test run). The gates equal the RTL at 2,813 comparison points ([run 48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294)). The layout, read back from the GDS (cells identified by shape, functions from Liberty, SRAMs as black boxes), matches the sign-off netlist and is proved equal to the RTL ([run 48418705299](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299)). Timed gate-level tests at a 20 ns clock (50 MHz), with cell delays only, pass 178 of 178 at three corners ([run 48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514)); at 66 MHz, 181 of 181 ([run 48442610619](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619)).

Tool-chosen mutants: 271 of 300 killed in the pre-declared run, on an earlier commit ([run 47550608043](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043)); 282 of 300 killed on the lock commit, after 5 tests were written against the first survivors ([run 48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)). The 18 surviving mutants were then examined one by one: 15 cannot change any pin or bus read (12 proved by an equivalence check, 3 by argument), and 3 were real test gaps, now covered by new tests, leaving 0 open; the score stays 282. [Every check, what it does not cover, and its run](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html)

Two faults the checks found in the chip's own flow: a pin driven high fell briefly when reset released it (seen only at gate level, fixed in the pad logic), and the first timed gate-level runs failed at every corner (test faults, and one undocumented requirement: the reset strap must be held 2 clocks after reset, now in the pin contract). [All checks, with runs](verification.md)

### How AI was used

AI wrote all of it: AI tools (Claude, and for some RTL and proof work OpenAI's GPT) wrote the RTL, model, assembler, firmware, tests, proofs and documents; the owner directed the work, made the decisions and ran the hardware. No claim counted until a check confirmed it, preferably one the AI did not design: sigrok, the sign-off tools or the board. [How AI was used](ai-usage.md)

## Hardware and area

![Exploded view of the signed-off layout, drawn from the GDS: metal layers lifted apart above the cells and the four SRAM blocks](media/render/pemu-v5-pixel-exploded-hero-1280.png)

*The signed-off layout: three engines, four memories.*

| | |
|---|---|
| Memories | three 512 × 16 SRAM blocks (programs), one 1,024 × 16 (packet RAM) |
| Setup slack at 66 MHz, slow corner, template I/O constraints | +0.617 ns |
| DRC, LVS, antenna | 0, 0, 0; precheck passes; KLayout DRC; LVS on the routed DEF with cells and SRAMs as black boxes (the [GDS read-back](layout-eq.md) checks the GDS wiring and cell shapes; SRAM internals stay unchecked) |

Area of the signed-off layout, from the flow's final cell report ([sign-off run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)). The core is 1,208,173 µm² (8 × 4 tiles); percentages are of the core.

| Kind | Cells | Area (µm²) | Share of core |
|---|---|---|---|
| SRAM macros (three 512 × 16, one 1,024 × 16) | 4 | 215,602 | 17.8% |
| Logic (combinational cells and inverters, tie cells included) | 24,309 | 232,009 | 19.2% |
| Flip-flops and latches | 2,430 | 119,097 | 9.9% |
| Timing-repair buffers (all repair steps) | 13,079 | 159,898 | 13.2% |
| Other buffers and clock tree | 616 | 14,537 | 1.2% |
| Antenna diodes | 111 | 604 | 0.1% |
| **Placed total** | **40,549** | **741,747** | **61.4%** |
| Fill | 54,280 | 422,525 | 35.0% |

Utilisation is 61.4% with the macros and 53.0% of the area the macros leave. The placement density setting is 55% (`PL_TARGET_DENSITY_PCT`; settings of 60% and 65% did not route, `src/config.json`); timing-driven placement then raised its own target to 60.5% (`GPL-0110` in the run log). About 30% of the standard-cell area is repair buffers (3,818 of them hold buffers), driven mainly by hold fixing against 0.5 to 0.7 ns of clock skew. Two trials of a fourth engine did not route.

Built in CI with Tiny Tapeout's flow; firmware assumes 50 MHz, and the layout passes the template STA at 66 MHz (generic I/O constraints, one RC corner). Timed gate-level simulation passes at 66 MHz on all three corners. Our own timing constraints pass at 50 MHz; at 66 MHz they pass with 4 ns pad delays and miss by up to 0.8 ns with 5 ns pads (falling-edge-to-pad paths). At 60 MHz, which Tiny Tapeout confirmed is OK for the demo board, they pass with 5 ns pads at a 50% duty cycle (+0.733 ns) and miss by 0.10 ns only if the clock is high for 55% of the period. Input hold is negative (-1.37 ns slow) if an input may change right at the clock edge; every `ui_in`/`uio_in` pin enters a two-flop synchroniser, so a change moves by at most one clock ([sign-off checks](signoff-extra.md)). The flow's vectorless power estimate at 66 MHz is 17.9 mW typical and 22.3 mW at the fast corner; about 13 mW at 50 MHz from gate-level activity ([power](power.md)). IR drop with 26 voltage sources per net at the strap tops: worst 10.9 mV (1.01%) at 1.08 V with the Ethernet loopback workload, 9.6 mV without it. [Sign-off run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) · [timed gate level at 66 MHz](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619) · [our constraints and IR drop](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657)

## Limits and reproduction

- No silicon. The same RTL runs on a Basys 3 FPGA board. An XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (cause not found) leave that witness a FAIL. No I²C, SPI or USB device has answered yet.
- The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits do not depend on the data. Which shipped programs qualify comes from the tested, unproved timing tool (16 of the 47 pin-writing configurations), and only uart_tx is proved end to end.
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
| 5. Shipped firmware passes sigrok's protocol decoders, run in-process by the project's Python harness; `sigrok-cli` itself runs in CI (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` | [sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |

All checks at once: `./reproduce.sh -j4` (30 to 45 minutes on four cores). Sign-off facts: IHP 130 nm, 8 × 4 tiles, template static timing at 66 MHz (generic I/O constraints, one RC corner; setup slack +0.617 ns at the slow corner), simulated with cell delays at 66 MHz on three corners, our own constraints met at 50 MHz, run at 50 MHz, [gds run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016).
