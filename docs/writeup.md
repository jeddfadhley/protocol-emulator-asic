<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition.
The site builder (docs/site/front.py, build_site.py, manuals.py) reads these exact "## " headings:
The timing guarantee, Protocol draw results (with the draws marker), Maple Bus (with the maple marker),
Verification (with "### AI-assisted"), Hardware and area (with the area marker), Limits and reproduction.
Keep those names. Relative links assume the lock commit's tree (checked against lock-merge 0e237a5e).
Figures: docs/figures/make_writeup_figures.py draws every wu-*.svg (board charts from docs/figures/data/).
LOCK: every "LOCK:" comment below names a number or link to update in one pass at the lock.
LOCK: `build_site.py --update-summary` rewrites the draw-summary block below with older wording
      ("outside AI programmers ... after the hardware froze"); update components.draw_summary or do not run it.
-->

# Chronium: a protocol chip whose pin timing you can calculate

Chronium is a small chip that can speak almost any wire protocol, because every protocol is a program. You load the program, and you can work out from it, by hand, exactly when each pin will change. [Manual](isa.md) · [Pins](../info.yaml)

![A host loads programs over four SPI pins; three engines inside Chronium each run their own program and drive 20 protocol pins to the device](figures/wu-how-it-runs.svg)

*A host loads the programs once; after that the three engines keep time on their own.*

<!-- draw-summary -->

**60 of sigrok's 68 logic-level decoders passed blind** (strict; 65 raw). Fresh AI agents, with no project history, wrote each transmitter from the manual alone, and sigrok's own decoder judged the result. The latest round passed 19 of 19 with no rule breaches. [Results](#protocol-draw-results) · [Round 3 record](https://github.com/jeddfadhley/protocol-emulator-asic/blob/86728abd/stranger/ROUND3-RESULTS.md)

<!-- /draw-summary -->

| | |
|---|---|
| Process and size | IHP 130 nm (SG13CMOS5L), Tiny Tapeout 8 × 4 tiles, 1.23 mm² |
| Inside | 3 programmable engines, 16-bit instructions, 512 words of program memory each |
| Clock | 50 MHz for firmware; layout signed off at 66 MHz for margin |
| Status | no silicon yet; runs on a Basys 3 FPGA board, timing measured there |

## The problem

One chip has to speak many wire formats, including ones it was not designed for. The competition asks for UART, SPI and I2C, then USB, Ethernet, JTAG, SWD, PS/2 and CAN.

A fixed circuit per protocol cannot learn new ones. A small CPU can, but then an edge lands wherever the code path puts it, and most protocols are defined by timing. So the goal was a programmable engine whose timing follows from the program by a rule you can apply by hand, proved on the whole chip.

## The timing guarantee

This is the core idea: you can read an edge's time off the program before the chip runs.

An engine moves in **ticks** (a tick is one step of an engine's clock: every `CLKDIV + 1` chip clocks, with `CLKDIV` set by the host). Every instruction takes exactly `1 + delay` ticks, plus any ticks spent waiting, and can change pins at no extra cost. [Tick rule in the manual](isa.md#21-ticks-and-timing) · [Instruction length in the RTL](../src/pe_engine.v#L992-L1008) · [Divider](../src/pe_engine.v#L1101-L1112)

![The UART transmitter's instructions laid on a tick ruler: each data bit is 8 ticks, so bit 3 starts at tick 33, which is 165 clocks or 3.30 microseconds at 50 MHz](figures/wu-tick-ruler.svg)

*The shipped UART transmitter. Each data bit is 8 ticks whatever its value, so every edge time is a sum you can do by hand.* [uart_tx.pasm](../sw/programs/uart_tx.pasm)

### Data cannot move an edge

A solver runs two copies of the whole chip with the same program and different data. It proves, for runs of any length, that on every protocol output pin both copies can change only at the same instants.

![Two waveforms from two copies of the chip, data 0x55 and 0x0F: every edge of both falls on the same dashed lines; copy B simply skips some](figures/wu-proof.svg)

*What the proof says, drawn. The dashed lines are fixed by the program; data only decides which ones get used.*

It holds for any program whose branches and waits decide the same way in both copies. Host pin writes, reset and half-clock outputs are included; the SPI data-out pin (MISO) is not. [Statement and assumptions](verification.md#2-the-timing-guarantee-step-by-step) · [Pad assertions](../formal/ni_pad_chip.vh) · [Harness](../formal/ni_pad.v)

### A delay you can calculate

A second proof bounds what the host and the other engines can do to an edge's time. The shipped "reflex" program waits for an input to go low, then sets an output high: the output rises exactly 3 clocks after the clock edge that first sees the input low. For an input that can change at any moment, at 50 MHz, that is a band from 60 to 80 ns plus pad delays.

Host traffic and the other two engines cannot move it. The one exception: each host write into engine 0's own program memory adds exactly one clock. [Reflex theorem](../formal/lat_reflex.v) · [What can move an edge](isa.md#21-ticks-and-timing) · [CI run 48280309590](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48280309590) <!-- LOCK: reflex run is on branch reflex-proof 3ead5c97; cite the formal-pads/test run on the lock commit. -->

**Where it stops.** The proofs cover the digital logic; clock-to-pad delay is left to timing sign-off and timed gate-level simulation. Contention for the shared packet RAM can delay DMA and the multiplier.

## Measured on a real board

Proofs are about a model of the chip, so the same chip RTL was loaded onto a Basys 3 FPGA board and timed with real wires.

On 9 December the board came up and passed every on-chip self-test. A XIAO RP2040 microcontroller timed the pins, sampling every 5 ns (a cheap stand-in for a logic analyser). [Method and raw data](https://github.com/jeddfadhley/protocol-emulator-asic/blob/ca01aff5/docs/board-probe.md) · [Bitstream: basys3 48274166148](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274166148)

![Three histograms of the reflex delay on the board, with no traffic, with the host hammering the chip, and with the host writing program memory; all fill the same 20 ns band, and 8 of 20,000 edges in the last case land one clock later](figures/wu-board-reflex.svg)

*The reflex band on the board is one clock wide and does not move when the host is busy, as the proof predicts.*

| Host activity | Edges | Band width | Outside the band |
|---|---|---|---|
| none | 5,000 | 20.0 ± 0.3 ns | 0 |
| hammering the chip | 5,000 | 19.9 ± 0.3 ns | 0 |
| writing engine 0's program memory | 20,000 | 20.0 ± 0.1 ns | 8, each exactly one clock later |

The band sits 12.4 ns after the chip's own 60-80 ns: the board's pad and wire delay. The 8 late edges are exactly one clock late, the one case the proof allows.

![Histogram of 5,000 bridge latencies on the board: a flat 120 ns window from 39.655 to 39.775 microseconds, inside the predicted window outlined](figures/wu-board-bridge.svg)

*The DMX-to-LED bridge (see Demos): 5,000 of 5,000 frames landed in a flat window 119.7 ± 1.7 ns wide, against 120 ns predicted.*

The window starts 1,982 clocks + 12.3 ns after the DMX edge, as predicted: the same pad delay as the reflex band.

The VGA demo also runs on a real monitor from the board. The board found one bug, in the host tool, not the chip: it dropped its last writes on exit, so the engines never started. It now waits for every reply first. [Fix f9ef1c4b](https://github.com/jeddfadhley/protocol-emulator-asic/commit/f9ef1c4b)

## Architecture

Three identical engines share the pins and two helpers, so three protocols can run at once without sharing a schedule.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

| Part | What it is | What programs use it for |
|---|---|---|
| Engine (× 3) | 8 instruction types, 16-bit instructions, two scratch registers, shift registers, clock divider, 512-word program memory | one protocol or one direction |
| Side-set and `late` | pin writes attached to any instruction, optionally half a clock later | clocks, chip selects, Manchester half-bits |
| Waits with timeout | wait for a pin, edge or flag; jump to a handler if it does not come | start bits, clock stretching, end of frame |
| CRC unit (per engine) | any checksum polynomial up to 32 bits | CRC-5 to CRC-32, parity, XOR checksums |
| Line decoder (per engine) | NRZI, bit unstuffing, Manchester, clock recovery | USB, CAN and Ethernet receivers |
| Packet RAM and DMA | 1,024 × 16 shared memory, one DMA channel per engine | bursts faster than the host, engine-to-engine data |
| Multiply-accumulate | one shared 16 × 16 unit | arithmetic; packet-RAM reads from a program |
| Host port | SPI, clock up to 1/8 of the chip clock | loading programs, feeding data, reading results |

The instruction set follows the Raspberry Pi RP2040's PIO blocks. The additions serve robust protocols and checkable timing: timeouts, the CRC unit, the line decoder, half-clock outputs, the packet RAM, and a documented cycle cost for every operation. After the four host pins, 20 pins remain: 8 two-way, 7 output, 5 input. [Overview](isa.md#overview) · [CRC](isa.md#23-crc-unit) · [Line decoder](isa.md#26-receive-line-decoding) · [Packet RAM](isa.md#3a-packet-ram-and-dma) · [MAC](isa.md#8-the-shared-multiply-accumulate-unit) · [SPI timing](isa.md#spi-timing-requirements) · [Pins](isa.md#1-pins)

## Protocols

Every protocol the brief names is a short program, checked by code the project did not write.

The catalogue has 27 protocols in 2 to 64 instructions, plus a USB device, video and audio. Below, "sigrok" means the open-source sigrok decoder, written by other people, reads the trace; "proof" means a formal check of the program against the protocol's rules. [Full catalogue](new-protocols.md#every-program-with-its-size) · [sigrok checks](../sw/pemu/independent.py#L752) · [Program proofs](../formal/prog/run.sh)

| Protocol | Program (instructions) | Roles | Checked by |
|---|---|---|---|
| UART | `uart_tx` 6, `uart_rx` 11 | transmit, receive | sigrok; proof (both) |
| SPI | `spi_master` 4, `spi_device` 19, `spi_fast` 2 | controller, device; 25 MHz clock from RAM | sigrok (both roles); proof (`spi_master`) |
| I2C | `i2c_master` 27 | controller with clock stretching and timeout | sigrok; proof |
| USB low speed | `usb_ls_tx` 8, `usb_ls_rx` 10, `usb_ls_dev` 346 | transmit, sniff, device with enumeration | sigrok (signalling, packet and request decoders) |
| USB full speed | `usb_fs_rx` 36 | receive, with the line decoder | device model |
| 10BASE-T Ethernet | `eth_tx` 16, `eth_rx` 15, checksum variants 31 and 28 | transmit, receive, CRC-32 on chip | proof (`eth_tx`); device model with clock drift and jitter |
| JTAG | `jtag` 7 | probe | sigrok |
| SWD | `swd` 13 | host | sigrok |
| PS/2 | `ps2_host` 29 | host, both directions | sigrok |
| CAN | `can_tx` 21, `can_rx` 64, `can_rx_line` 42 | transmit with arbitration, receive with ACK | sigrok |

The USB device replies 117 clocks (3.51 bit times) after the host's packet, inside USB's 2 to 6.5 bit-time window. A simulated Linux-style host enumerates it; it has not met a real PC. [USB device](usb-device.md) · [Ethernet](ethernet.md)

## Protocol draw results

The competition judges mainly on protocols the chip was not designed for, so this is the main evidence.

sigrok has 68 decoders that read logic signals directly. For each, a fresh AI agent (Claude), with no project history or human help, wrote a transmitter from the manual, and sigrok's decoder judged it. "Strict" counts only agents that kept to the access rules; "raw" adds five that passed but broke them. [Rules](../stranger/README.md#the-rules) · [The 68](../stranger/SWEEP.md#the-catalogue-and-what-the-sweep-covers)

![A grid of 68 squares, one per sigrok logic decoder: 60 filled (strict passes), 5 outlined (passed with a rule breach), 3 grey (no blind pass yet)](figures/wu-coverage-68.svg)

*Every logic-level decoder in sigrok, and how far each got.*

| Round | How chosen | Decoders | Passed (strict) | Record |
|---|---|---|---|---|
| Draw 1 | public randomness (drand), 7 Dec | 10 | 9 | [grades](../stranger/README.md#grades), [sigrok 47821435900](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47821435900) |
| Draw 2 | public randomness (drand), 7 Dec | 10 | 10 | [grades](../stranger/README.md#grades-1), [sigrok 47897966685](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47897966685) |
| Catalogue sweep | all remaining, pre-registered | 28 | 22 (27 raw) | [SWEEP.md](../stranger/SWEEP.md), [counts](https://github.com/jeddfadhley/protocol-emulator-asic/blob/86728abd/stranger/ROUND3-RESULTS.md#counts) |
| Round 3 | the 18 the designers had written, plus z80; pre-registered | 19 | 19, 0 breaches | [results](https://github.com/jeddfadhley/protocol-emulator-asic/blob/86728abd/stranger/ROUND3-RESULTS.md), [sigrok 48287347261](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48287347261) |
| Round 4 | the last 8, pre-registered | 8 | next | |
| **Total** | | **68** | **60 (65 raw)** | |

Round 3 gave each agent its own locked-down sandbox and withheld the project's own code for that protocol. Its judging seed was drand round 34676212, published after the agents finished. [Round 3 rules](https://github.com/jeddfadhley/protocol-emulator-asic/blob/86728abd/stranger/ROUND3.md)

**The agents could read the published decoder source and the judge, so this is not a hidden test.** It shows the manual is enough to write a working transmitter. Only transmitters were tested.

### Draws 1 and 2 on the chip RTL

Every draw-1 and draw-2 attempt was rerun on the final RTL through the real SPI pins. The RTL matched the model on every clock (100.6 million), and 18 of 20 decode. Two draw-1 passes used host help (a CRC-32, a Morse table). [RTL reruns](../stranger/README.md#rule-8-reruns-on-the-rtl) · [stranger-rtl 48221258774](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48221258774) <!-- LOCK: stranger-rtl 48221258774 ran on 65634bd (before the pad fix); rerun on the lock commit. -->

<!-- draws -->

**Why LFAST and FlexRay fail over SPI.** Both need a new word from the host every 100 to 160 clocks, but an SPI write takes about 220. Staging the frame in the packet RAM makes both pass; that follow-up is not blind and does not change the counts. [Host-rate experiment](../test/stranger_slowhost.py) · [DMA retry](https://github.com/jeddfadhley/protocol-emulator-asic/blob/4201c56/stranger/retries/README.md) <!-- LOCK: the DMA retry (FlexRay 296/296, LFAST 192/192) is on branch gpt-recipes-final 4201c56; repoint once on the lock commit, or delete the last two sentences. -->

## Maple Bus

Maple Bus, the Dreamcast controller bus, shows an agent using the chip in a way nobody designed.

Each frame ends with the XOR of its bytes, and the chip has no XOR instruction. The agent set the CRC unit's polynomial to x⁸ + 1, which computes exactly that XOR, in a 42-instruction transmitter. [Agent's notes](../stranger/maple_bus/NOTES.md)

<!-- maple -->

On the RTL, sigrok recovered 24 of 24 payload bytes with no warnings, matching the model for all 41,221 clocks. A real Dreamcast would need its own test. [RTL result](../stranger/results-rule8/test2/maple_bus.rtl.json)

## Verification

Each layer of the design is checked against the layer before it, and the strongest checks use code the project did not write.

![Six steps left to right: model, RTL, gates, layout, board, and silicon (not made yet), each checked against the one before](figures/wu-ladder.svg)

*From the manual to the board. Silicon is the one step not yet taken.*

Rows ran on the shipping RTL, identical to the signed-off layout commit `f997836`, unless they say otherwise. [Verification matrix](verification.md) · [Details](verification-details.md)

| Check | Result | Record |
|---|---|---|
| Pin-timing proof, whole chip, any run length | proved; 48 of 48 deliberately broken versions are caught | [formal-pads 48274144931](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274144931) |
| Block proofs: tick rule, buffers, DMA, multiplier, line decoder | proved | [test 48285307823](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48285307823), `formal` job |
| Eight shipped programs against their protocol rules | 8 of 8 hold (1-2 frames); planted program bugs caught | same run, `formal-programs` jobs |
| Gates equal RTL (signed-off netlist, equivalence check) | 2,813 of 2,813 comparison points equal; a planted fault is caught | [gates-eq 48275250401](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48275250401) |
| RTL against the model, random programs, every clock | 150 seeds × 3,000 clocks; 34 named coverage items must be hit | [test.yaml](../.github/workflows/test.yaml#L28-L33), [checker](../test/test_cosim.py) |
| Chip tests through the real SPI and GPIO pins | 180 tests: 179 pass, 1 optional skipped | [test 48285307823](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48285307823) |
| 81 hand-written RTL bugs, planted one at a time | 81 of 81 caught | same run, `mutation` jobs |
| Second model written from the manual only | 635 of 635 runs agree on every clock (local run) | [sw/indep/diff.py](../sw/indep/diff.py) |
| Code coverage, measured before the last pad fix | lines 986/990, branches 397/398, toggles 97.35%; every hole explained | [coverage](../test/coverage/README.md) |
| sigrok decoders on model traces | 26 checks over 21 protocols pass; the real `sigrok-cli` agrees on all 28 decoder runs | [reproduce 48274160339](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274160339) |
| Real recordings from other people's logic analysers, fed to the receivers | 100 of 142 match sigrok at the stated baud, 124 of 140 at the measured baud | [realrx.md](realrx.md), [sigrok 48286645773](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48286645773) |
| Tests written by another vendor's AI from the public spec only | 164 of 180 pass; the 16 others test behaviour changed on purpose | [sealed results](verification-details.md#5-outside-tests-written-from-the-spec-alone-sealed) |
| Gate level, routed netlist | zero delay: 172 pass, 3 skipped, 0 fail; with real delays at 66 MHz: 169 of 169 at slow, typical and fast | [gds 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918), [gl-timed 48276273354](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48276273354) |
| Basys 3 FPGA board | self-tests pass; reflex band and bridge window measured (above) | [board-probe.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/ca01aff5/docs/board-probe.md) |

<!-- LOCK: rerun on the lock commit and replace: formal-pads 48274144931 (269e657b), test 48285307823 (lock-candidate 9fa4a621; its meminit (x) job failed on test_reflex_latency_band, harness fixed in 0e237a5e), gates-eq 48275250401 (rerun against the lock gds), reproduce 48274160339 (269e657b), gl-timed 48276273354 (gltimed-fix a0f520c3). Coverage (test/coverage/README.md) was measured on 65634bd: rerun and drop "measured before the last pad fix". Clean-room 635/635 is a local run on lock-merge 0e237a5e (`python3 sw/indep/diff.py --reading tx_full_at_start --reading div_reset_disabled --reading flush_after_host --reading rx_arm_at_start`); put it in CI or commit its log. sigrok: lock-merge independent.py has 27 checks + 6 real-speed (USB device added); cite the lock run and update "26 checks over 21 protocols" and "28 decoder runs". Board: board-probe ca01aff5 and the host fix f9ef1c4b are on branches board-probe / vga-board-fix; repoint once merged. -->

### The pin-timing proof

A proof can pass for the wrong reason, so 48 deliberately broken versions each drop one assumption and must fail; all 48 do. The two proofs take 23 and 33 minutes in CI. [Step-by-step argument](verification.md#2-the-timing-guarantee-step-by-step) · [Broken versions](../formal/ni_pad_sanity.sh)

### The clean-room model

The model and RTL came from the same AI and manual, so they could share a misreading. A second model was written from the manual alone. At first 69 of 635 runs differed, all in four same-clock cases the manual left open; the manual now states them, and the models agree in 635 of 635. [Clean-room model](../sw/indep/model2.py) · [The four cases](../sw/indep/repro.py)

### AI-assisted

AI tools (Anthropic's Claude and OpenAI's models) wrote the RTL, model, assembler, firmware, tests, proofs and documents. The owner directed the work, made the decisions and ran the hardware, and did not write code.

The rule was that no claim counts until a check confirms it, preferably one the AI did not design: sigrok, another vendor's tests, the sign-off tools, the clean-room model and the board. [How AI was used](ai-usage.md) <!-- LOCK: owner decision on how GPT's jobs are credited; keep this paragraph consistent with ai-usage.md. -->

### What the checks found

| Found | Seen by | Fix |
|---|---|---|
| A pin driven high briefly fell when reset released it | gate-level simulation only | pad data now held whenever its enable falls. [Account](verification.md#reset-could-pull-a-driven-high-gpio-low-gate-level) |
| A test bench stamped every event one clock early | a tightened Ethernet latency check | the chip was right; the test now asserts exactly 485 clocks. [Account](verification.md#the-ethernet-test-monitor-stamped-every-event-one-clock-early) |
| The draw judge drove the host about 200 times faster than real SPI | RTL reruns over SPI | explained above (LFAST, FlexRay) |
| Timed gate-level runs failed at every corner | first run with real delays | test-timer rounding and an RTL-only signal in two tests. [Fix](https://github.com/jeddfadhley/protocol-emulator-asic/commit/a0f520c3) |
| Host tool dropped its last writes on exit | the Basys 3 board | drain replies before closing. [Fix](https://github.com/jeddfadhley/protocol-emulator-asic/commit/f9ef1c4b) |

## Hardware and area

The layout is finished and passes every check Tiny Tapeout requires.

It was built in CI with Tiny Tapeout's flow (LibreLane 3.1.0rc1) from commit `f997836` at 66 MHz; firmware assumes 50 MHz, so the difference is margin. [Constraint](../src/config.json) · [gds run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918)

<!-- area -->

| | Value |
|---|---|
| Slot and process | 8 × 4 tiles (1.23 mm²), IHP SG13CMOS5L |
| Memories | three 512 × 16 SRAM blocks (programs), one 1,024 × 16 (packet RAM): 0.216 mm², 17.6% of the tile |
| Standard cells | 40,545, including 2,430 flip-flops; utilisation 61.4% with memories, 53.0% standard cells only |
| Setup slack at 66 MHz, slow / typical / fast | +0.617 / +1.796 / +2.269 ns |
| Hold slack, fast / typical / slow | +0.110 / +0.296 / +0.635 ns |
| DRC, LVS, antenna | 0, 0, 0; precheck passes |
| Power estimate, default activity, 66 MHz | 17.9 mW; worst IR drop 0.4 mV |
| Gate-level tests | zero delay: 172 pass, 3 skipped; with real delays (66 MHz): 169 of 169 at each corner |

Source: `stats/metrics.csv` in the `tt_submission` artifact of [run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918); timed gate level [48276273354](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48276273354), which leaves out three long bit-error-rate tests. <!-- LOCK: replace every number in this table from the gds run on the lock commit (lock-candidate gds 48281354655 was still running); the site's area figure (docs/figures/v5-area.json) is from run 47723215536 and must be regenerated from the lock run. -->

![Top view of the routed layout: three equal program memories and the larger packet RAM sit along the bottom edge, under the logic](media/render/pemu-v5-layout-top-1200.jpg)

*The signed-off layout from the top. The four large blocks along the bottom are the three program memories and the packet RAM.* Rendered from the GDS of [run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918).

## Demos

The demos use all three engines at once and show timing you can see or hear.

![The DMX512 to WS2812 bridge: engine 0 receives DMX into the packet RAM, engine 1 reads it back and drives an LED strip, with no host after setup](figures/v5-bridge.svg)

**DMX512 to WS2812 bridge.** Engine 0 receives DMX stage-lighting data and engine 1 drives an LED strip, with no host after setup. The delay is counted from the programs in advance: 1,984 to 1,989 clocks (39.68 to 39.78 µs), counted by the test bench, which adds two clocks of its own; on the board the window is 1,982 to 1,988 clocks plus pad delay. All 1,160 random frames on the model fell in the bench window. [bridge.md](bridge.md) · [gl-timed 48279906796](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48279906796)

![A 640 by 480 frame: a striped sun over a road with palms and a car, with the word CHRONIUM at the top](figures/vga-title.png)

*VGA video, 640 × 480 in 64 colours, rendered here by the chip model. The same demo drives a real monitor from the Basys 3 board.*

**VGA video.** Engine 0 makes the sync signals, engine 1 draws the sky, sun and moving road from packet RAM, and engine 2 draws the car, palms and title. <!-- LOCK: the scene programs (vga_scene, vga_car, sw/designs/synthwave.json, title.json) are on branch video2, not yet on the lock; link them and the RTL frame test once merged. figures/vga-title.png is the title scene rendered by the model. -->

**Audio.** The three engines play eight bars of *Smooth Grooves* on ten pins; engine 2's CRC unit makes the drum noise. [Arrangement](band.md) · [Listen](listen.md)

**Playground.** The model and assembler run in the browser, showing every register and pin per clock. [Playground](playground/index.html)

## Limits and reproduction

What this does not show yet, and how to check everything yourself.

### Limits

- **No silicon.** The board is an FPGA with the same RTL but different gates and pads. Its 5 ns sampler sees logic levels, not voltages.
- **Bridge on the board:** LED bytes not decoded there.
- **The blind rounds tested transmitters in simulation**, and the agents could read the decoder and the judge. 8 of the 68 have no strict blind pass yet.
- **Host rate.** Data faster than one word per about 220 clocks must be staged in the packet RAM.
- **Firmware counts clocks.** Programs tuned to a fixed count, such as 10BASE-T at 5 clocks per bit, assume 50 MHz.
- **Proof scope.** Digital edges and data independence only, MISO excluded; the program proofs cover one or two frames.
- **Memories start undefined.** The host writes program memory and packet RAM before use.

### Reproduce

From the repository root, in the dev container or with the tools listed in the README:

```sh
./reproduce.sh -j4                            # model, lockstep, chip tests, mutants, sigrok (quick: 40 seeds)
./reproduce.sh --full -j4                     # CI scale, plus the program proofs
formal/ni_pad.sh && formal/ni_pad_sanity.sh   # pin-timing proof and its 48 broken versions
formal/lat_reflex.sh                          # reflex latency theorem (about 3 minutes)
python3 test/stranger_rtl.py test2            # draw 2 on the RTL: 9 pass, FlexRay fails (exit status 1)
python3 -m pemu.boardprobe all                # board timing, from sw/, with a Basys 3 and a XIAO RP2040 (branch board-probe)
```

The full reproduction ran in CI in about two hours with no failed stage. [reproduce 48274160339](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274160339) · [Quick start](../README.md#quick-start) <!-- LOCK: tools/reproduce.py still prints stale claim strings ("129 chip tests", "60 of 60"); fix its claim table, rerun on the lock commit and cite that run. -->
