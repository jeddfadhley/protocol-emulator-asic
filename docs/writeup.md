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

![Angled view of the signed-off layout: power straps glowing pink to amber above cyan, pink and purple signal wiring, with four lavender SRAM blocks over a magenta grid floor](media/render/pemu-v5-hero-1200.jpg)

*Chronium's signed-off layout: three engines, four memories, IHP 130 nm.*

<!-- draw-summary -->

**60 of sigrok's 68 logic-level decoders passed blind on the reference model** (54 protocols and 6 measurement decoders). Fresh AI agents, with no project history, wrote each transmitter from the manual alone, and sigrok's own decoder judged it. 35 protocols and the 6 measurement decoders were new to the chip; 19 are protocols it already ships, rewritten blind. [Results](#protocol-draw-results) · [Round 3 record](https://github.com/jeddfadhley/protocol-emulator-asic/blob/86728abd/stranger/ROUND3-RESULTS.md)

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

Measured widths: 20.0 ± 0.3 ns with no traffic, 19.9 ± 0.3 ns with the host hammering the chip, 20.0 ± 0.1 ns while it writes engine 0's program memory. The band sits 12.4 ns after the chip's own 60-80 ns: the board's pad and wire delay. The 8 late edges are exactly one clock late, the one case the proof allows.

![Histogram of 5,000 bridge latencies on the board: a flat 120 ns window from 39.655 to 39.775 microseconds, inside the predicted window outlined](figures/wu-board-bridge.svg)

*The DMX-to-LED bridge (see Demos): 5,000 of 5,000 frames landed in a flat window 119.7 ± 1.7 ns wide, against 120 ns predicted.*

The window starts 1,982 clocks + 12.3 ns after the DMX edge, as predicted: the same pad delay as the reflex band.

The rest of the board suite, run the same evening:

| Test on the board | Result |
|---|---|
| Bit-error test through the on-chip loopback, PRBS-7 and PRBS-15 at 142 kbit/s | 131 million bits, 0 errors |
| Timing X-ray: the UART receiver hit with glitches, compared with the prediction from its program | 0 of 20,153 cells differ |
| 10 protocols captured on the 5 ns probe and decoded by `sigrok-cli` (UART ×3, WS2812, CAN ×2, DMX and NEC replayed, 1-Wire and DALI push-pull copies) | same decode as the stand-in; 1,615 of 1,616 edges within one sample of the model ([sigrok 48370602267](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48370602267)) |
| Sound-card mode: a full song played from the board and recorded on the probe | 0.98 correlation with the stream sent |
| VGA video on a real monitor | runs on its own after setup |

The board found three bugs, all in the host tool and all fixed, and no chip faults. [Captures](https://github.com/jeddfadhley/protocol-emulator-asic/tree/4777d9f1/docs/board-capture-2026-12-09) · [X-ray fix 3da348f2](https://github.com/jeddfadhley/protocol-emulator-asic/commit/3da348f2) · [Exit fix f9ef1c4b](https://github.com/jeddfadhley/protocol-emulator-asic/commit/f9ef1c4b)

## Architecture

Three identical engines share the pins and two helpers, so three protocols can run at once without sharing a schedule.

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

| Part | What it is | What programs use it for |
|---|---|---|
| Side-set and `late` | pin writes attached to any instruction, optionally half a clock later | clocks, chip selects, Manchester half-bits |
| Waits with timeout | wait for a pin, edge or flag; jump to a handler if it does not come | start bits, clock stretching, end of frame |
| CRC unit (per engine) | any checksum polynomial up to 32 bits | CRC-5 to CRC-32, parity, XOR checksums |
| Line decoder (per engine) | NRZI, bit unstuffing, Manchester, clock recovery | USB, CAN and Ethernet receivers |

The instruction set follows the Raspberry Pi RP2040's PIO blocks. The additions serve robust protocols and checkable timing: timeouts, the CRC unit, the line decoder, half-clock outputs, the packet RAM, and a documented cycle cost for every operation. After the four host pins, 20 pins remain: 8 two-way, 7 output, 5 input. [Overview](isa.md#overview) · [CRC](isa.md#23-crc-unit) · [Line decoder](isa.md#26-receive-line-decoding) · [Packet RAM](isa.md#3a-packet-ram-and-dma) · [MAC](isa.md#8-the-shared-multiply-accumulate-unit) · [SPI timing](isa.md#spi-timing-requirements) · [Pins](isa.md#1-pins)

## Protocols

Every protocol the brief names is a short program, checked by code the project did not write.

The catalogue has 27 protocols in 2 to 64 instructions, plus a USB device, video and audio. "sigrok": the open-source decoder read the trace; "proof": a formal check against the protocol's rules. [Full catalogue](new-protocols.md#every-program-with-its-size) · [sigrok checks](../sw/pemu/independent.py#L752) · [Program proofs](../formal/prog/run.sh)

| Protocol | Program (instructions) | Checked by |
|---|---|---|
| UART | `uart_tx` 6, `uart_rx` 11 | sigrok; proof |
| SPI controller and device | `spi_master` 4, `spi_device` 19 | sigrok; proof (controller) |
| I2C controller | `i2c_master` 27 | sigrok; proof |
| USB low speed | `usb_ls_tx` 8, `usb_ls_rx` 10, device 346 | sigrok |
| USB full speed, receive | `usb_fs_rx` 36 | device model |
| 10BASE-T Ethernet | `eth_tx` 16, `eth_rx` 15 | proof (transmit); device model |
| JTAG, SWD, PS/2 | 7, 13, 29 | sigrok |
| CAN | `can_tx` 21, `can_rx_line` 42 | sigrok |

The USB device replies 117 clocks (3.51 bit times) after the host's packet, inside USB's 2 to 6.5 bit-time window. A simulated Linux-style host enumerates it; it has not met a real PC. [USB device](usb-device.md) · [Ethernet](ethernet.md)

## Protocol draw results

sigrok has 68 decoders that read logic signals directly. For 67 of them a fresh AI agent (Claude), with no project history or human help, wrote a transmitter from the manual (ir_irmp has no attempt yet), and sigrok's decoder judged it on the reference model. 60 passed: 54 protocols and 6 measurement decoders, which the pre-registered rules count apart from protocols. 35 of the protocols and all 6 measurement decoders were new to the chip; 19 are protocols it already ships, rewritten blind in Round 3. A pass counts only if the agent kept to the access rules; five more passed but broke them. [Rules](../stranger/README.md#the-rules) · [The 68](../stranger/SWEEP.md#the-catalogue-and-what-the-sweep-covers)

Every decoder, its round and its outcome: [Protocol results](https://jeddfadhley.github.io/protocol-emulator-asic/results.html) · [Round 3 results](https://github.com/jeddfadhley/protocol-emulator-asic/blob/86728abd/stranger/ROUND3-RESULTS.md) · [The sweep](../stranger/SWEEP.md)

**The agents could read the published decoder and judge source, so this is not a hidden test.** It shows the manual is enough to write a working transmitter; only transmitters were tested. [Round 3 rules](https://github.com/jeddfadhley/protocol-emulator-asic/blob/86728abd/stranger/ROUND3.md)

### Draws 1 and 2 on the chip RTL

Rerun on the RTL before the last pad fix (`65634bd`) through the real SPI pins, the 20 drawn attempts matched the model on every clock (100.6 million) and 18 of 20 decode. [RTL reruns](../stranger/README.md#rule-8-reruns-on-the-rtl) · [stranger-rtl 48221258774](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48221258774) <!-- LOCK: stranger-rtl 48221258774 ran on 65634bd (before the pad fix); rerun on the lock commit. -->

LFAST and FlexRay fail there because they need a host word every 100 to 160 clocks and an SPI write takes about 220; staged in the packet RAM, both pass (not blind, not counted). [Host-rate experiment](../test/stranger_slowhost.py) · [DMA retry](https://github.com/jeddfadhley/protocol-emulator-asic/blob/4201c56/stranger/retries/README.md) <!-- LOCK: the DMA retry (FlexRay 296/296, LFAST 192/192) is on branch gpt-recipes-final 4201c56; repoint once on the lock commit, or delete the last two sentences. -->

**Maple Bus**, the Dreamcast controller bus, shows an agent using the chip in a way nobody designed: each frame ends with the XOR of its bytes, the chip has no XOR instruction, so the agent set the CRC unit's polynomial to x⁸ + 1, which computes exactly that XOR. [Worked example](https://jeddfadhley.github.io/protocol-emulator-asic/results.html#maple-bus) · [Agent's notes](../stranger/maple_bus/NOTES.md)

## Verification

Each layer of the design is checked against the layer before it, and the strongest checks use code the project did not write.

![Six steps left to right: model, RTL, gates, layout, board, and silicon (not made yet), each checked against the one before](figures/wu-ladder.svg)

*From the manual to the board. Silicon is the one step not yet taken.*

Every check, from whole-chip proofs to the board, with its CI run, is on the [Verification page](https://jeddfadhley.github.io/protocol-emulator-asic/verification.html) and in the [verification matrix](verification.md). Rows ran on the shipping RTL, identical to the signed-off layout commit `f997836`, unless they say otherwise.

<!-- LOCK: rerun on the lock commit and replace: formal-pads 48274144931 (269e657b), test 48285307823 (lock-candidate 9fa4a621; its meminit (x) job failed on test_reflex_latency_band, harness fixed in 0e237a5e), gates-eq 48275250401 (rerun against the lock gds), reproduce 48274160339 (269e657b), gl-timed 48276273354 (gltimed-fix a0f520c3). Coverage (test/coverage/README.md) was measured on 65634bd: rerun and drop "measured before the last pad fix". Clean-room 635/635 is a local run on lock-merge 0e237a5e (`python3 sw/indep/diff.py --reading tx_full_at_start --reading div_reset_disabled --reading flush_after_host --reading rx_arm_at_start`); put it in CI or commit its log. sigrok: lock-merge independent.py has 27 checks + 6 real-speed (USB device added); cite the lock run and update "26 checks over 21 protocols" and "28 decoder runs". Board: board-probe ca01aff5 and the host fix f9ef1c4b are on branches board-probe / vga-board-fix; repoint once merged. -->

### The pin-timing proof

A proof can pass for the wrong reason, so 48 deliberately broken versions each drop one assumption and must fail; all 48 do. The two proofs take 28 and 19 minutes in CI. [Step-by-step argument](verification.md#2-the-timing-guarantee-step-by-step) · [Broken versions](../formal/ni_pad_sanity.sh)

### The clean-room model

A second model written from the manual alone agrees with the first on every clock in 635 of 635 runs (a local run, not in CI), after four same-clock cases the manual left open were written down. [Clean-room model](../sw/indep/model2.py)

### AI-assisted

AI tools wrote the RTL, model, assembler, firmware, tests, proofs and documents; the owner directed the work, made the decisions and ran the hardware. No claim counted until a check confirmed it, preferably one the AI did not design, such as sigrok, the sign-off tools or the board. [How AI was used](ai-usage.md) <!-- LOCK: owner decision on how GPT's jobs are credited; keep this paragraph consistent with ai-usage.md. -->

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
| Memories | three 512 × 16 SRAM blocks (programs), one 1,024 × 16 (packet RAM): 0.216 mm², 17.6% of the tile |
| Standard cells | 40,545, including 2,430 flip-flops; utilisation 61.4% with memories, 53.0% standard cells only |
| Setup slack at 66 MHz, slow / typical / fast | +0.617 / +1.796 / +2.269 ns |
| Hold slack, fast / typical / slow | +0.110 / +0.296 / +0.635 ns |
| DRC, LVS, antenna | 0, 0, 0; precheck passes |
| Power estimate, default activity, 66 MHz | 17.9 mW; worst IR drop 0.4 mV |

Source: `stats/metrics.csv` in the `tt_submission` artifact of [run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918); timed gate level [48276273354](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48276273354), which leaves out three long bit-error-rate tests. <!-- LOCK: replace every number in this table from the gds run on the lock commit (lock-candidate gds 48281354655 was still running); the site's area figure (docs/figures/v5-area.json) is from run 47723215536 and must be regenerated from the lock run. -->

Renders of the layout are on the [reference page](https://jeddfadhley.github.io/protocol-emulator-asic/reference.html#layout-renders).

## Demos

The demos use all three engines at once: 640 × 480 VGA video (also on a real monitor from the board), a DMX512-to-WS2812 bridge whose delay is counted in advance, and a three-engine band on ten pins. [Demos](https://jeddfadhley.github.io/protocol-emulator-asic/demos.html) · [bridge.md](bridge.md) · [Playground](playground/index.html)

## Limits and reproduction

What this does not show yet, and how to check everything yourself.

### Limits

- **No silicon.** The board is an FPGA with the same RTL but different gates and pads. Its 5 ns sampler sees logic levels, not voltages.
- **Bridge on the board:** LED bytes not decoded there.
- **The blind rounds tested transmitters in simulation**, and the agents could read the published decoder and judge source. 8 of the 68 have no blind pass that kept the rules yet.
- **Host rate.** Data faster than one word per about 220 clocks must be staged in the packet RAM.
- **Firmware counts clocks.** Programs tuned to a fixed count, such as 10BASE-T at 5 clocks per bit, assume 50 MHz.
- **Proof scope.** Digital edges and data independence only, MISO excluded; the program proofs cover one or two frames.
- **Memories start undefined.** The host writes program memory and packet RAM before use.

### Reproduce

From the repository root, in the dev container or with the tools listed in the README:

```sh
./reproduce.sh -j4             # model, lockstep, chip tests, mutants, sigrok
./reproduce.sh --full -j4      # CI scale, plus the program proofs
formal/ni_pad.sh               # pin-timing proof
formal/ni_pad_sanity.sh        # its 48 broken versions
formal/lat_reflex.sh           # reflex latency theorem (about 3 min)
python3 test/stranger_rtl.py test2   # draw 2 on the RTL
python3 -m pemu.boardprobe all       # board timing (from sw/, branch board-probe)
```

The full reproduction ran in CI in about two hours with no failed stage. [reproduce 48274160339](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274160339) · [Quick start](../README.md#quick-start) <!-- LOCK: tools/reproduce.py still prints stale claim strings ("129 chip tests", "60 of 60"); fix its claim table, rerun on the lock commit and cite that run. -->
