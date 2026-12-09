<!--
Write-up for the Jane Street x Tiny Tapeout protocol emulator competition.
The site builder (docs/site/front.py, build_site.py, manuals.py) reads these exact "## " headings:
The timing guarantee, Protocol draw results (with the draws marker), Maple Bus (with the maple marker),
Verification (with "### AI-assisted"), Hardware and area (with the area marker), Limits and reproduction.
Keep those names. Relative links assume the lock commit's tree (checked against lock-merge 0e237a5e).
LOCK: every "LOCK:" comment below names a number or link to update in one pass at the lock.
LOCK: `build_site.py --update-summary` rewrites the draw-summary block below with older wording
      ("outside AI programmers ... after the hardware froze"); update components.draw_summary or do not run it.
-->

# Chronium: a protocol chip whose pin timing you can calculate

Chronium is a Tiny Tapeout design on IHP's 130 nm SG13CMOS5L process, in an 8 × 4 tile slot. It has no UART, SPI or Ethernet block. Three small engines run 16-bit instructions that set and sample pins on counted clock ticks, and a host loads their programs over SPI. Every protocol is a program, from a 4-instruction SPI controller to a 346-word USB device. No silicon exists: every result here comes from simulation, formal proof or layout analysis. [Manual](isa.md) · [Pins](../info.yaml)

<!-- draw-summary -->

Two public random draws chose twenty sigrok decoders the chip was not designed for, and fresh AI agents wrote each transmitter from the manual. sigrok-cli accepted **19 of 20 on the reference model** (two with host help, one not judged); on the chip's RTL through its SPI pins, **18 of 20 decode**. [Results](#protocol-draw-results) · [Rules and transcripts](../stranger/README.md)

<!-- /draw-summary -->

## The problem

A protocol emulator has to produce and read many different wire formats with one piece of silicon. The competition asks for UART, SPI and I2C first, then low-speed USB, 10 Mbit/s Ethernet, JTAG, SWD, PS/2 and CAN, and judges mainly on whether the chip can be reprogrammed for protocols it was not designed for. A fixed block per protocol fails that test. A small CPU passes it, but a bit edge then lands wherever the code path puts it.

Most protocols are defined by timing: bit periods, setup and hold windows, reply deadlines. So the design goal was a programmable engine whose timing follows from the program by a rule simple enough to apply by hand, with that rule proved on the whole chip.

## The timing guarantee

An engine advances on a **tick**, which comes every `CLKDIV + 1` clocks. Each instruction takes exactly `1 + delay` ticks, plus any ticks it spends stalled on a wait or a FIFO. Any instruction can also set pins through side-set at no extra time, and a write marked `late` reaches the pad half a clock later, on the falling edge. Both halves are RTL assertions proved by k-induction. [Tick rule in the manual](isa.md#21-ticks-and-timing) · [Instruction length](../src/pe_engine.v#L992-L1008) · [Divider](../src/pe_engine.v#L1101-L1112)

In the shipped UART transmitter every data bit is 8 ticks whatever its value, so two equal bits produce no edge and the next boundary still falls on time. [uart_tx.pasm](../sw/programs/uart_tx.pasm)

**Data cannot move an edge.** A solver takes two copies of the whole chip with the same program, settings and host access times, and different data. For each of the 15 protocol output pins it proves by induction, so for runs of any length, that both copies can change the pin only on the same half clocks: data can suppress an edge, never move one. Theorem P covers any program whose branches and waits decide the same way in both runs; Theorem C covers programs with no data-dependent decisions. Side-set, differential pairs, host pin writes, reset and `late` writes are included; SPI MISO is not. [Statement and assumptions](verification.md#2-the-timing-guarantee-step-by-step) · [Pad assertions](../formal/ni_pad_chip.vh) · [Harness](../formal/ni_pad.v)

**A latency you can calculate.** A second whole-chip theorem bounds what the host and the other engines can do to an edge's time. With the shipped reflex program (`wait 0 pin 0`, then `set pins, 1`) on engine 0 at CLKDIV 0, the output rises exactly at clock edge k + 3, where k is the edge that samples the input low: 60 to 80 ns at 50 MHz for an asynchronous input, plus pad delays. At CLKDIV d it rises within [k + 3 + d, k + 3 + 2d]. This holds, unbounded, under any host traffic except engine 0's configuration and its output pin, and any program on engines 1 and 2 that leaves that pin alone; each host write to engine 0's program memory adds exactly one clock. [Reflex theorem](../formal/lat_reflex.v) · [What can move an edge](isa.md#21-ticks-and-timing) · [CI run 48280309590](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48280309590) <!-- LOCK: reflex run is on branch reflex-proof 3ead5c97; cite the formal-pads/test run on the lock commit. -->

**Where it stops.** The proofs cover digital RTL edges; clock-to-pad delay is left to static timing and timed gate-level simulation. An input that changes near a clock edge is seen one clock early or late. Packet-RAM contention can delay DMA and the multiplier.

## Architecture

![Block diagram: a host talks SPI to the chip; three engine slices, each with a program SRAM, an engine, a CRC unit and a line decoder, share the pins, a packet RAM with DMA and a multiply-accumulate unit](figures/v5-block-diagram.svg)

| Part | What it is | What programs use it for |
|---|---|---|
| Engine (× 3) | 8 opcodes, 16-bit instructions, X and Y, shift registers, clock divider, 512-word program SRAM | one protocol or one direction |
| Side-set and `late` | pin writes attached to any instruction, optionally on the falling edge | clocks, chip selects, Manchester half-bits |
| Waits with timeout | wait for a pin, edge or flag; jump to a trap vector if it does not come | start bits, clock stretching, end of frame |
| CRC unit (per engine) | any polynomial up to 32 bits | CRC-5 to CRC-32, parity, XOR checksums |
| Line decoder (per engine) | NRZI, bit unstuffing, Manchester, clock recovery | USB, CAN and Ethernet receivers |
| Packet RAM and DMA | 1,024 × 16, one DMA channel per engine | bursts faster than the host, engine-to-engine data |
| Multiply-accumulate | one shared 16 × 16 unit, one owner at a time | arithmetic; packet-RAM reads from a program |
| Host port | SPI device, SCK up to clk/8 | loading programs, feeding FIFOs, reading results |

The instruction set follows the RP2040 PIO (delay and side-set field, autopush, wrap). The additions serve robust protocols and verifiability: trap timeouts, the CRC unit, the line decoder, half-clock outputs, the packet RAM, and a documented cycle cost for every operation. The engines share no run-time arbiter. After the four host pins, 20 pins remain: 8 bidirectional, 7 output, 5 input. [Overview](isa.md#overview) · [CRC](isa.md#23-crc-unit) · [Line decoder](isa.md#26-receive-line-decoding) · [Packet RAM](isa.md#3a-packet-ram-and-dma) · [MAC](isa.md#8-the-shared-multiply-accumulate-unit) · [SPI timing](isa.md#spi-timing-requirements) · [Pins](isa.md#1-pins)

## Protocols

The catalogue has 27 protocols as programs of 2 to 64 instructions, plus a USB device, video, audio and instruments. Below are the protocols the brief names. "sigrok": sigrok's decoder, written by other people, reads the trace. "Proof": a bounded formal check of the shipped program against the protocol's rules. Every scenario also runs on the chip RTL through the SPI pins against a device model. [Full catalogue](new-protocols.md#every-program-with-its-size) · [sigrok checks](../sw/pemu/independent.py#L752) · [Program proofs](../formal/prog/run.sh)

| Protocol | Program (instructions) | Roles | Checked by |
|---|---|---|---|
| UART | `uart_tx` 6, `uart_rx` 11 | transmit, receive | sigrok; proof (both) |
| SPI | `spi_master` 4, `spi_device` 19, `spi_fast` 2 | controller, device; 25 MHz SCK from RAM | sigrok (both roles); proof (`spi_master`) |
| I2C | `i2c_master` 27 | controller with clock stretching and timeout | sigrok; proof |
| USB low speed | `usb_ls_tx` 8, `usb_ls_rx` 10, `usb_ls_dev` 346 | transmit, sniff, device with enumeration | sigrok (signalling, packet and request decoders) |
| USB full speed | `usb_fs_rx` 36 | receive, with the line decoder | device model |
| 10BASE-T Ethernet | `eth_tx` 16, `eth_rx` 15, FCS variants 31 and 28 | transmit, receive, CRC-32 on chip | proof (`eth_tx`); device model with clock drift and jitter |
| JTAG | `jtag` 7 | probe | sigrok |
| SWD | `swd` 13 | host | sigrok |
| PS/2 | `ps2_host` 29 | host, both directions | sigrok |
| CAN | `can_tx` 21, `can_rx` 64, `can_rx_line` 42 | transmit with arbitration, receive with ACK | sigrok |

The USB device makes every real-time decision on the chip and starts each reply 117 clocks (3.51 bit times) after the host's end of packet, inside USB's 2 to 6.5 bit-time window. A simulated host following Linux's enumeration order enumerates it; it has not met a real PC. [USB device](usb-device.md) · [Ethernet](ethernet.md)

## Verification

The manual is the specification; a Python model is its executable form; the RTL is checked against the model on every clock; the strongest checks use code the project did not write. Rows ran on the shipping RTL, whose Verilog is identical to the signed-off layout commit `f997836`, unless they say otherwise. [Verification matrix](verification.md) · [Details](verification-details.md)

| Check | Result | Record |
|---|---|---|
| Pad-timing proof (Theorems P and C, UART, footprint and pin lemmas), whole chip, unbounded | proved; 48 of 48 negative checks produce a counterexample | [formal-pads 48274144931](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274144931) |
| Block properties: tick rule, FIFOs, DMA, multiplier, line decoder | proved by BMC and k-induction | [test 48285307823](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48285307823), `formal` job |
| Eight shipped programs against their protocol specs | 8 of 8 hold (bounded, 1-2 frames); planted program bugs caught | same run, `formal-programs` jobs |
| Gates equal RTL: the signed-off netlist against the RTL, sequential equivalence | all 2,813 comparison points equal; a planted netlist fault is caught | [gates-eq 48275250401](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48275250401) |
| RTL against the model, random programs, every clock | 150 seeds × 3,000 clocks; 34 named coverage items must be hit | [test.yaml](../.github/workflows/test.yaml#L28-L33), [checker](../test/test_cosim.py) |
| Chip tests through the SPI and GPIO pins | 180 tests: 179 pass, 1 optional skipped | [test 48285307823](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48285307823) |
| 81 hand-written RTL bugs, planted one at a time | 81 of 81 caught | same run, `mutation` jobs |
| Clean-room model written from the manual only, against the official model | 635 of 635 runs agree on every clock (local run) | [sw/indep/diff.py](../sw/indep/diff.py) |
| Code coverage (Verilator), measured before the last pad fix | lines 986/990, branches 397/398, toggles 97.35%; every hole classified | [coverage](../test/coverage/README.md) |
| sigrok decoders on model traces | 26 checks over 21 protocols pass; the real `sigrok-cli` gives identical annotations on all 28 decoder runs | [reproduce 48274160339](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274160339) |
| Real captures from other people's logic analysers, replayed into the receivers | 100 of 142 wires match sigrok at the stated baud, 124 of 140 with the measured baud | [realrx.md](realrx.md), [sigrok 48286645773](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48286645773) |
| Tests written by another vendor's model from the public spec, with no access to our code | 164 of 180 pass; the 16 others test register behaviour changed on purpose | [sealed results](verification-details.md#5-outside-tests-written-from-the-spec-alone-sealed) |
| Gate level, routed netlist | zero delay: 172 pass, 3 skipped, 0 fail; with SDF delays at 66 MHz: 169 of 169 at slow, typical and fast | [gds 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918), [gl-timed 48276273354](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48276273354) |

<!-- LOCK: rerun on the lock commit and replace: formal-pads 48274144931 (269e657b), test 48285307823 (lock-candidate 9fa4a621; its meminit (x) job failed on test_reflex_latency_band, harness fixed in 0e237a5e), gates-eq 48275250401 (rerun against the lock gds), reproduce 48274160339 (269e657b), gl-timed 48276273354 (gltimed-fix a0f520c3). Coverage (test/coverage/README.md) was measured on 65634bd: rerun and drop "measured before the last pad fix". Clean-room 635/635 is a local run on lock-merge 0e237a5e (`python3 sw/indep/diff.py --reading tx_full_at_start --reading div_reset_disabled --reading flush_after_host --reading rx_arm_at_start`); put it in CI or commit its log. sigrok: lock-merge independent.py has 27 checks + 6 real-speed (USB device added); cite the lock run and update "26 checks over 21 protocols" and "28 decoder runs". -->

### The pad-timing proof

No rival entry we have read proves this. The harness builds two whole chips and compares their real output ports with both clock edges modelled; the RTL's decision signals are asserted equal, never assumed. Each of the 48 negative checks drops one assumption or breaks the harness and must yield a counterexample, so the proof is not vacuous. The two inductions take 23 and 33 minutes in CI. [Step-by-step argument](verification.md#2-the-timing-guarantee-step-by-step) · [Negative checks](../formal/ni_pad_sanity.sh)

### The clean-room model

The model and the RTL came from the same AI and the same manual, so they could share a misreading. A second engine model was written from the manual alone, without opening the model, RTL or tests. With its first readings, 69 of 635 runs differed, all at four same-clock host cases the manual then left open (such as a host FIFO push in the clock the engine pulls). The manual now states them; with those readings the two models agree on every clock in 635 of 635 runs (every shipped program, five setups each, plus 300 random programs). [Clean-room model](../sw/indep/model2.py) · [The four cases](../sw/indep/repro.py)

### AI-assisted

AI tools (Anthropic's Claude and OpenAI's models) wrote the RTL, model, assembler, firmware, tests, proofs and documents. The owner directed the work, made the decisions and did not write code. The working rule was that no claim counts until a check confirms it, preferably one the AI did not design: sigrok's decoders, another vendor's tests, the sign-off tools, the clean-room model and the equivalence check against the netlist. Claude also ran as the fresh agents in the protocol draws. [How AI was used](ai-usage.md) <!-- LOCK: owner decision on how GPT's jobs are credited; keep this paragraph consistent with ai-usage.md. -->

### What the checks found

- **A pad glitch at reset, visible only in gates.** A pin driven high with a pull-up fell for an instant when reset released it: enable and data cleared in separate flip-flops, and routing let the data win. RTL simulation cannot see this. The fix holds pad data whenever its enable falls; the routed netlist now passes. [Account](verification.md#reset-could-pull-a-driven-high-gpio-low-gate-level)
- **A bench one clock early.** A loose Ethernet latency assertion hid a pin monitor that skipped the first clock. The chip was right; the test now asserts exactly 485 clocks. [Account](verification.md#the-ethernet-test-monitor-stamped-every-event-one-clock-early)
- **A judge that was too fast.** The draw's judge ran the host about 200 times faster than real SPI allows (next section).
- **Timed gate-level failures in the harness.** The first SDF run failed at all corners because test timers had sub-picosecond fractions at 15.152 ns and two tests read an RTL-only signal. After the harness fix every test passes. [Fix](https://github.com/jeddfadhley/protocol-emulator-asic/commit/a0f520c3)

## Protocol draw results

The pool was every sigrok decoder that reads logic signals, minus protocols the chip already had, measurement tools, CPU buses and buses wider than 16 signals: 38. The rules were committed first. drand public randomness rounds chose ten by SHA-256 on 7 December at 12:00 UTC and ten of the remaining 28 at 18:30; anyone can rerun the draws. [Pool](../stranger/pool.txt) · [Draw script](../stranger/draw.py) · [Rules](../stranger/README.md#the-rules)

Each protocol went to a fresh AI agent (Claude) with no project history and no human help. It could read the manual, examples, assembler, model, judge and the protocol's sigrok decoder, and change none of them. **The agents could read the judge and the target decoder, so this is not a hidden test.** The host may load firmware and supply data; the firmware does the protocol work. Only transmitters were tested. [Agent instructions](../stranger/prompt.txt)

<!-- draws -->

| Draw | Reference model, real sigrok-cli | Chip RTL through SPI | Notes |
|---|---|---|---|
| 1: swim, cec, aud, lfast, seven_segment, usb_power_delivery, morse, rc_encode, sda2506, microwire | 9 of 10 | 9 of 10 | swim was not judged because the judge crashed on its decoder; it passes on the RTL. Two passes used host help (a CRC-32, a Morse table). LFAST fails through SPI. |
| 2: sle44xx, em4305, ir_sirc, ir_rc6, tdm_audio, t55xx, maple_bus, xy2-100, flexray, dsi | 10 of 10 | 9 of 10 | No host help. FlexRay fails through SPI. |

Sources: [draw 1 grades](../stranger/README.md#grades), [sigrok 47821435900](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47821435900), [draw 2 grades](../stranger/README.md#grades-1), [sigrok 47897966685](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47897966685), [RTL reruns](../stranger/README.md#rule-8-reruns-on-the-rtl), [stranger-rtl 48221258774](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48221258774).

Draw 1 used an earlier revision of the manual, draw 2 this chip's. Every attempt was rerun on the final RTL with each host access sent over the SPI pins at SCK = clk/8. The RTL matched the model on every clock of all 30 attempt runs (100.6 million clocks), and no verdict changed. <!-- LOCK: stranger-rtl 48221258774 ran on 65634bd (before the pad fix); rerun on the lock commit. Round 3 (branch stranger-round3: isolated sandboxes, withheld own-protocol code, seed drand 34676212) is in progress; add its pre-registered result here if published. -->

**Why LFAST and FlexRay fail.** Both refill the transmit FIFO from the host during the frame. FlexRay drains a 16-bit word every 100 clocks and LFAST every 160; a host write over SPI takes about 220, but the model's judge writes in one clock. Padding the model's host accesses reproduces both failures. Staging each frame in the packet RAM for DMA, with the agents' firmware unchanged, makes both pass on the RTL; that follow-up is not blind and does not change the counts. [Host-rate experiment](../test/stranger_slowhost.py) · [DMA retry](https://github.com/jeddfadhley/protocol-emulator-asic/blob/4201c56/stranger/retries/README.md) <!-- LOCK: the DMA retry (FlexRay 296/296, LFAST 192/192) is on branch gpt-recipes-final 4201c56; repoint once on the lock commit, or delete the last two sentences. -->

## Maple Bus

Maple Bus, the Dreamcast controller bus, came up in draw 2. Its two wires take turns as clock and data, and each frame ends with the XOR of its bytes. The chip has no XOR instruction, so the agent set the CRC polynomial to x⁸ + 1, under which the CRC unit computes the XOR. The transmitter is 42 instructions. [Agent's notes](../stranger/maple_bus/NOTES.md)

<!-- maple -->

On the RTL through SPI, the decoder recovered 24 of 24 payload bytes in six frames with no warnings, and the RTL matched the model for all 41,221 clocks. The program follows sigrok's byte order; a real Dreamcast would need its own test. [RTL result](../stranger/results-rule8/test2/maple_bus.rtl.json)

## Hardware and area

The layout was built in CI with Tiny Tapeout's flow (LibreLane 3.1.0rc1) from commit `f997836`, constrained at 66 MHz (15.15 ns) and checked at every corner. The recommended clock is 50 MHz, which the firmware and manual assume, so the difference is margin. [Constraint](../src/config.json) · [gds run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918)

<!-- area -->

| | Value |
|---|---|
| Slot and process | 8 × 4 tiles (1.23 mm²), IHP SG13CMOS5L |
| Memories | three 512 × 16 SRAM macros (programs), one 1,024 × 16 (packet RAM): 0.216 mm², 17.6% of the tile |
| Standard cells | 40,545, including 2,430 flip-flops; utilisation 61.4% with macros, 53.0% standard cells only |
| Setup slack at 66 MHz, slow / typical / fast | +0.617 / +1.796 / +2.269 ns |
| Hold slack, fast / typical / slow | +0.110 / +0.296 / +0.635 ns |
| DRC, LVS, antenna | 0, 0, 0; precheck passes |
| Power estimate, OpenROAD default activity, 66 MHz | 17.9 mW; worst IR drop 0.4 mV |
| Gate-level tests | zero delay: 172 pass, 3 skipped; timed (SDF, 66 MHz): 169 of 169 at each corner |

Source: `stats/metrics.csv` in the `tt_submission` artifact of [run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918); timed gate level [48276273354](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48276273354), which leaves out three long bit-error-rate tests. <!-- LOCK: replace every number in this table from the gds run on the lock commit (lock-candidate gds 48281354655 was still running); the site's area figure (docs/figures/v5-area.json) is from run 47723215536 and must be regenerated from the lock run. -->

The area went to three full engines with their own program memories rather than one larger core, so three protocols run at once without sharing a schedule.

## Demos

- **DMX512 to WS2812 bridge.** Engine 0 receives DMX lighting data, engine 1 drives an LED strip, and the channels pass through the packet RAM with no host after setup. The delay from the last kept DMX slot's start bit to the strip's first rising edge is counted from the programs in advance: **1,984 to 1,989 clocks, 39.68 to 39.78 µs at 50 MHz**. Over 1,160 random frames on the model every latency fell in the window, every value occurred, and sigrok's DMX and WS2812 decoders read the bytes sent. The RTL matches the model clock for clock; timed gate level passes at the typical corner. [bridge.md](bridge.md) · [gl-timed 48279906796](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48279906796)
- **VGA video.** 640 × 480, 64 colours: engine 0 makes the sync, engine 1 draws a synthwave sky, sun and moving road from packet RAM, engine 2 draws a car. The website's recording comes from the browser model. <!-- LOCK: the scene programs (vga_scene, vga_car, sw/designs/synthwave.json) are on branch video2, not yet on the lock; link them and the RTL frame test once merged. -->
- **Audio.** The three engines play eight bars of *Smooth Grooves* on ten pins; engine 2's CRC unit makes the drum noise. [Arrangement](band.md) · [Listen](listen.md)
- **Playground.** The model and assembler run in the browser, with guided examples and every register and pin per clock. [Playground](playground/index.html)

## Limits and reproduction

### Limits

- **No silicon; board timing not yet measured.** The chip runs on a Basys 3 FPGA board: the bitstream from [basys3 48274166148](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274166148) (same chip RTL as the lock) reads chip ID 0x5045, version 5, at 50.000 MHz and passes its self-test. Pad timing and real devices are not yet measured on the board. <!-- LOCK: update with board traces. -->
- **The draws tested transmitters in simulation**, and the agents could read the judge. Receivers are checked by device models, sigrok and the capture replay, not by a blind draw.
- **Host rate.** SCK is at most clk/8; sustained data faster than one word per about 220 clocks must be staged in the 1,024-word packet RAM.
- **Firmware counts clocks.** Programs with a divider retune through CLKDIV; programs tuned to a fixed count, such as 10BASE-T at 5 clocks per bit, assume 50 MHz.
- **Proof scope.** Digital edges and data independence only, MISO excluded; the program proofs are bounded to one or two frames.
- **Memories start undefined.** The host writes program memory and packet RAM before use.

### Reproduce

From the repository root, in the dev container or with the tools listed in the README:

```sh
./reproduce.sh -j4                            # model, lockstep, chip tests, mutants, sigrok (quick: 40 seeds)
./reproduce.sh --full -j4                     # CI scale, plus the program proofs
formal/ni_pad.sh && formal/ni_pad_sanity.sh   # pad-timing proof and its 48 negative checks
formal/lat_reflex.sh                          # reflex latency theorem (about 3 minutes)
python3 test/stranger_rtl.py test2            # draw 2 on the RTL: 9 pass, FlexRay fails (exit status 1)
```

The full reproduction ran in CI in about two hours with no failed stage. [reproduce 48274160339](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274160339) · [Quick start](../README.md#quick-start) <!-- LOCK: tools/reproduce.py still prints stale claim strings ("129 chip tests", "60 of 60"); fix its claim table, rerun on the lock commit and cite that run. -->
