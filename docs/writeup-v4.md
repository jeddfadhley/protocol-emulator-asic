*Archived: the write-up as it stood before the v5 rewrite of 7 December 2026 (mostly v4-era text). The current write-up is [writeup.md](writeup.md).*

# PEMU: protocols in firmware, timing in hardware

*An entry for the Jane Street protocol emulator ASIC competition. Judges
short on time: [the ten-minute tour](judges.md) has browser demos, the
evidence, the limits and one command to rerun the checks.*

**PEMU is a chip design that speaks hardware protocols in firmware.** Three small
engines drive and sample pins with timing exact to the clock. UART, SPI,
I2C, CAN and 10 Mbit/s Ethernet are programs of 2 (SPI) to 64 (CAN
receive) instructions, and a new protocol needs no new silicon.

<!-- START -->

![The PEMU emu, drawn in metal on the chip's own layout: an emu, a sun, an egg and the letters PEMU in the top-right corner of the routed design](figures/chip-art.jpg)

*The emu, in top-layer metal in a free corner of the signed-off layout.*

**Its one promise: data cannot move an edge.** Data decides whether a pin
changes, never when, except through a branch, wait or FIFO check the
program makes on that data. This is proven on the RTL, at the pads, to the
half clock, for every program and input ([section 5](#5-how-we-know-it-works)):
the property a trading system wants from its network hardware.

![Animation: the UART waveforms of two different bytes, then 160 bytes drawn on top of each other; every edge falls on the same 8.64 µs grid](media/clips/promise-data-never-moves-an-edge.gif)

*Different data, different edges, same grid. Simulation: the real
`uart_tx` firmware on PEMU's reference model; 882 edges, none off the grid.*

- **Flexible.** 27 protocols, each tested against a model of the device
  on the other end; 17 were written for hardware already frozen.
  It also makes **640×480 VGA video**, a **music box** and a **MIDI
  synthesizer** with no video or audio hardware.
- **It learns protocols nobody wrote.** It records any signal and plays it
  back with every edge on the recorded clock.
- **It answers on a schedule.** An Ethernet trigger recognises a chosen
  frame and sends a pre-staged reply **9.70 µs after the frame ends**, in
  every simulated case, with no host involved.
- **It measures other chips** by where they stop understanding signals
  damaged by exact amounts ([section 4](#4-measuring-other-chips-the-timing-x-ray)).
- **Checked from every side:** formal proofs, a reference model compared
  on every clock, 144 chip tests, 180 tests written from the spec alone by
  another company's AI (all pass), and code we did not write: sigrok's
  decoders agree with PEMU in all 26 cross-checks
  ([section 5](#5-how-we-know-it-works)).

The layout passes Tiny Tapeout's checks in an 8x4-tile slot on IHP 130 nm
and meets 50 MHz at the slow corner ([section 6](#6-the-chip)). It is a
submitted design, not a manufactured chip: it is made only if the entry
places in the top 4.

**This is v5.** Over v4 (tag `v4-final`) it adds a third engine, 512-word
instruction SRAMs (v4: 64 words), a 1,024-word packet RAM, a shared
multiply-accumulate unit with an on-chip neural protocol recogniser,
CRC-32, and receive line decoding for USB full speed, 10BASE-T and CAN.
Every v4 program runs unchanged. Results marked (v4) were measured on v4
and not yet rerun on v5.

![PEMU v5 block diagram: a host talks SPI to the chip; three engines, each with its own 512 by 16 instruction SRAM, CRC-32 and a line decoder for USB full speed, 10BASE-T and CAN receive, share a 16 by 16 multiply-accumulate unit and a 1,024 by 16 packet RAM with DMA, and drive the pins. What v5 added over v4 is shaded pink.](figures/v5-block-diagram.svg)

*v5 block diagram. Pink marks what v5 added over v4: the third engine, 512-word instruction SRAMs, CRC-32, the line decoders, the shared MAC and the larger packet RAM.*

## 1. The problem

A protocol emulator must speak whatever protocol it is pointed at. Fixed
silicon per protocol cannot keep up, and a CPU bit-banging pins cannot meet
the timing: interrupts and caches make every edge late by a varying
amount. PEMU makes **timing the one thing the hardware guarantees**, and leaves everything else to firmware.

## 2. The design

Three engines run programs from their own 512-word instruction SRAMs
(8 pages of 64 words; a far jump is `page n` then `jmp`). **Every
instruction takes exactly `1 + delay` ticks**, stalls only where the
program asks to wait, and can move its output to the falling clock edge
for 10 ns resolution at 50 MHz. Around the engines:

- **Shift registers, side-set and FIFOs**, after the RP2040's PIO.
- **Wait timeouts with a trap**, so a hung bus is handled on the chip.
- **A CRC unit** (any polynomial up to 32 bits on v5; v4: 16), **edge waits** and a
  **timestamp counter**.
- **A shared multiply-accumulate unit (v5)** that any one engine at a time
  owns; its run time does not depend on the data (proven,
  `formal/mac_run.sh`).
- **Receive line decoding (v5)** per engine: clock recovery, NRZ, NRZI,
  Manchester and biphase-mark decoding and bit destuffing, so a program
  sees clean bits (USB full speed at 12 Mbit/s, 10BASE-T, CAN).
- **A packet RAM with DMA**, so a whole Ethernet frame streams at wire
  speed, and **differential outputs** for 10BASE-T.
- **Constant-time conditionals.** `skip <cond>` cancels the next
  instruction, but the cancelled instruction still takes its tick, so a
  branch costs the same time either way.

A host (the Tiny Tapeout board's RP2040, or a PC) loads programs and moves
data over SPI.

**What PIO and PRU lack.** The RP2040's PIO has no wait timeouts, CRC
unit, packet DMA, half-clock outputs or differential pairs. TI's PRU is a
full 32-bit RISC core. Neither comes with a proof that data cannot move
its timing.

The complete UART transmitter; its bit timing can be read off the source:

```
.wrap_target
    pull                    ; wait for a byte from the host (line idles high)
    set pins, 0      [7]    ; start bit: 1 + 7 = 8 ticks
bitloop:
    out pins, 1             ; next data bit onto the pin ...
    jmp x--, bitloop [6]    ; ... held for 1 + 1 + 6 = 8 ticks; X counts 8 bits
    set pins, 1      [5]    ; stop bit: 6 ticks here ...
    set x, 7                ; ... + 1 here + 1 for the pull = 8
.wrap                       ; back to the top, at no cost
```

![Screen recording of the playground: a message is typed, Run is pressed, engine 1 receives the text and the waveform zooms in to single bits](media/clips/playground-uart.gif)

*The same program in the [playground](playground/index.html#uart): type,
press Run, and engine 1 reads the text back. Simulation, in your browser;
the recording is slowed down, so its run time is not the real one.*

**Ethernet with no Ethernet hardware.** `eth_tx` (16 instructions) drives
a differential pair, each mid-bit transition exactly 50 ns in (simulated):

![10BASE-T waveform from eth_tx: Manchester-coded preamble, start-of-frame delimiter and broadcast address on TD+ and TD-](figures/ethernet.svg)

Details: [isa.md](isa.md), [programming.md](programming.md), [ethernet.md](ethernet.md).

## 3. Does it generalise?

**Blind tests.** We froze the hardware and added five protocols that played
no part in its design (1-Wire, NEC infrared, PS/2, ARM's Serial Wire Debug,
CAN transmit). All five fitted; a full CAN receiver did not. That failure
showed what was missing, so v4 added compare, add and wait-for-either, and
the receiver now fits in exactly 64 instructions. Twelve more protocols,
from cars (LIN, SENT) to drones (S.BUS, DShot), were then written for the
unchanged hardware. All 27:

| Instructions | Protocols (instructions) |
|---|---|
| 2-8 | SPI controller 2, PDM microphone 3, WS2812 4, SENT 5, UART transmit 6, JTAG 7, DShot 7, USB low-speed transmit 8, IrDA transmit 8 |
| 10-19 | USB receive 10, UART receive 11, I2S 12, SWD 13, Wiegand 13, SD card 15, Ethernet receive 15, Ethernet transmit 16, IrDA receive 16, 1-Wire 18, DHT22 19, SPI device 19 |
| 21-30 | NEC 21, CAN transmit 21, S.BUS 21, HDLC receive 23, MDIO 25, DALI 26, I2C 27, DMX512 27, PS/2 29, LIN 30 |
| 37-64 | rotary encoder 37, HDLC transmit 42, CAN receive with acknowledge 64 |

([new-protocols.md](new-protocols.md) has every program and its tests.)

![A VGA frame produced by the PEMU RTL: the PEMU emu beside the words PEMU and HELLO, in green on dark blue, with a border](figures/vga-frame.png)

**Protocols nobody wrote: record and replay.** `record` (12 instructions)
captures any signal into the packet RAM, edge by edge; `replay` (11) plays
it back by DMA with every interval exact to the clock; `replay_ir` (15)
adds the 38 kHz carrier, making a learning infrared remote (simulated).

**A reply at a fixed time: the Ethernet trigger.** `eth_trigger` (21
instructions) hashes the first 112 bits of each frame in the CRC unit as
they arrive; on a match, `eth_tx` on the other engine sends a pre-staged
reply **485 clocks (9.70 µs) after the frame's last edge**, for short and
long frames and senders 100 ppm off (simulated, to one 20 ns clock).

**The stranger test.** Under committed [rules](../stranger/README.md), a
public random beacon draws ten protocols from sigrok's list on 7 December
2026 for fresh AI agents to write. The ten protocols (drand round
34613812) were given to fresh AI agents with only the manual. On v4 (the
official run), 9 of 10 pass every required judge, including the real
sigrok-cli; USB Power Delivery needed the host to compute its CRC-32, and
swim could not be judged because the stand-in judge crashes on its decoder
(a harness bug). A separately labelled v5 run of the same draw: also 9 of 10
on every required judge, and USB Power Delivery passes with no host help
thanks to v5's CRC-32. [Results, failures included](../stranger/README.md#results).

## 4. Measuring other chips: the timing X-ray

A receiver samples each bit at moments its designer chose, which no
datasheet gives. Because PEMU's edges cannot move, it can send a chip
signals damaged by exact amounts and map where the chip stops
understanding; the map's shape gives away the design. **All results are
from simulation.** Against PEMU's own `uart_rx` and sigrok's UART decoder, whose insides are known from their code, all of
about 11,700 map cells matched the prediction. It recovered the hidden
design of 120 of 120 simulated UARTs with invented parameters; of 80
receivers outside its model family it called 59 "unknown" and misnamed 21.

![Maps of where a glitch breaks two simulated UARTs: glitch position across, width down; blue means the byte still arrived](figures/xray-uart-glitch.png)

*A 3-sample vote (top) needs the glitch to cover two samples, hence the
flat floor; one sample (bottom) gives a point. The X-ray named both.*

**Try it in your browser:** the [X-ray explorer](xray-explorer/index.html)
runs the real firmware, paints the map, and counts the cells that match
the prediction; simulated receivers have sliders for their hidden design.

![Screen recording of the X-ray explorer painting both maps live; the counter of cells matching the prediction reaches 2,790 of 2,790](media/clips/xray-paint-live.gif)

*The X-ray explorer painting PEMU's own `uart_rx` map. Simulation; the
recording is slowed down so the painting is visible.*

A **bit-error-rate tester** (3 + 14 instructions) checks every bit of a
standard PRBS-7 or PRBS-15 at up to 4.5 Mbit/s with no shared seed.
**"What is this wire?"** names an unknown signal among 18 protocols and
loads its decoder. In simulation it is right on 99.2% of clean signals
(97.7% with jitter and a glitch). Real captures are much harder: on
held-out public logic-analyser files, run once, it was right on **46.1%**
of windows. It answers 64% of the time and is then right 72% of the time,
and it rejected only 64% of wires carrying no protocol.

**On v5, a small neural recogniser runs on the chip** as engine firmware
on the shared multiply-accumulate unit, bit-exact with its reference in
every test vector. The shipped network (`r6_ft`) is right about 98% of the
time when it answers, but on messy real captures it answers for only
about half of the wires: 44.4%, or 51.2% with the vote rule v5 ships
([round 7](../sw/pemu/nn/ROUND7.md)). Those figures come from the set
used to choose the vote rule, so they are optimistic; the final locked
test on unseen captures has not been run yet. Details:
[instruments.md](instruments.md).

![The v5 recogniser, step by step: listen, fingerprint, tiny network, load decoder, then the decoder confirms or the answer is "not sure"](media/clips/v5-recogniser-pipeline.gif)

*v5: how the recogniser names a wire.*

![How the chip recognises a wire: run-length window of up to 128 runs, 83 features, an integer network with 83 inputs, 16 hidden and 7 outputs, then a vote over several windows; the answer is a class or not sure. About 98 percent right when it answers; answers 44.4 percent of messy real wires, 51.2 percent with the vote.](figures/v5-recogniser.svg)

*How the chip recognises a wire, with the honest numbers. They were measured on a selection set of real wires; the final locked test has not been run yet.*

![The recogniser as three programs, one per engine, using 477, 494 and 464 of 512 instruction words, sharing one multiply-accumulate unit.](figures/v5-recogniser-split.svg)

*The recogniser is three programs, one per engine, passing the shared MAC along with flags.*

## 5. How we know it works

| Check | What it shows |
|---|---|
| **Timing non-interference** | Two copies of the whole chip run the same program on different data. Whenever the program's branches, waits and FIFO checks go the same way, each pad can change only in the same half clocks in both. Proven for all programs and any run length; breaking any assumption breaks the proof. It is about the RTL, not the layout. Cycle exactness, FIFO safety, traps and DMA rules are proven too. |
| **Programs against their specs** | On the engine RTL, the UART transmitter gives an exact 8N1 frame for every byte, and the Ethernet transmitter exact Manchester code, to 10 ns, for every 18-bit frame (bounded proofs). |
| **Lockstep co-simulation** | The RTL and a separate Python model agree on every register, pin and RAM word, every clock, over random programs (about 700,000 clocks per CI run; 100 million on a second simulator, Verilator). |
| **Protocol tests** | 144 tests run real firmware against device models that enforce each protocol's own rules, through the chip's real SPI pins. sigrok's decoders, which we did not write, agree on all 26 cross-checks (21 protocols); on every CI run the real sigrok-cli gives exactly our runner's annotations (33 of 33 decoder runs). |
| **Tests from another AI** | OpenAI's ChatGPT agent, given only the public spec, wrote 180 tests (60 blind, then 120 aimed at areas we named). We ran them unmodified: all 180 pass on the RTL. Its reading of the spec found 14 unclear places, now clarified ([results](../sealed/README.md)). |
| **Mutation testing (v4)** | Bugs planted one at a time, to test the tests. Our checks catch all 59 written by hand, the outside AI's tests 56. Of 300 bugs chosen by a tool, the pre-declared blind run caught 90.3%. Five tests added afterwards raise that to 93.0%, and every bug left changes nothing visible. (An earlier "60 of 60" was miscounted; the script is fixed.) |
| **Timed gate-level (v4)** | All 144 tests pass on the routed netlist at three corners at 50 MHz (the 3 longest in a separate run). Cell delays only, no wire delays or setup checks; static timing covers those. |
| **FPGA (v4)** | On a Basys 3 board the FPGA matches the model register for register over 18,000 single-stepped ticks. |

A solver searching for the shortest program found a 3-instruction edge
timestamper (ours was 4) and showed that the 4-instruction WS2812 driver
cannot be shortened (over an instruction subset, with bounded checks).

The checks have caught real mistakes, such as an SPI interface that lost
a byte per read and a recorder that could capture a running signal
inverted ([verification.md](verification.md); the AI's own mistakes are in
[ai-usage.md](ai-usage.md)).

## 6. The chip

IHP 130 nm (SG13CMOS5L), 8x4 tiles, with SRAM macros for the three
instruction memories and the packet RAM. After full routing, static timing
meets 50 MHz at the slow corner (1.08 V, 125 °C) with +2.13 ns of setup
slack (+4.33 ns typical, +4.75 ns fast), with no failing path; route DRC,
antenna and LVS are clean ([layout notes](v5-layout-notes.md)). Tiny
Tapeout's own GDS, precheck and gate-level test pass
([run 47723215536](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)).
(v4, latch memories: 29,100 cells, about 10 mW, about 49.5 MHz at the slow
corner.)

![Slow-corner setup slack after routing: minus 7.50 nanoseconds at the start, minus 6.78 after the registered host decode and parallel line decoder, plus 2.13 nanoseconds after the early differential-pin decision, SRAM pin buffers and slow-corner repair.](figures/v5-timing.svg)

*Closing 50 MHz at the slow corner: four fixes took the worst slack from -7.50 ns to +2.13 ns.*

![The routed v4 layout, with its three latch memories labelled](figures/layout.jpg)

*The v4 layout. [Tiny Tapeout's 3D viewer](https://jeddfadhley.github.io/protocol-emulator-asic/viewer.html)
shows the latest layout built from this repository.*

The hardest problem was wiring: the first 8x4 layouts ran past GitHub's
6-hour limit. One read port per program memory and latch memories fixed it
([verification.md](verification-details.md#physical-implementation)).

## 7. Limitations

- **Arithmetic is minimal** (add, compare, the CRC unit and the shared
  multiply-accumulate unit); IP checksums run on the host.
- **No silicon.** The chip has not been made; it is made only if the
  entry places in the top 4.
- **CAN** acknowledges standard data frames only; **USB** cannot enumerate
  (low speed sniffs and injects, full speed receives only); **Ethernet** is half duplex (frames up to 124 bytes in,
  117 out).
- **Proofs about programs are bounded** (one UART frame, an 18-bit Ethernet
  frame); the timing non-interference proof is unbounded.
- **The instruments are tested in simulation**, except autodetect, which
  on real captures is right only about half the time. The X-ray misnames
  about a quarter of receivers outside its model family. The bit-error-rate
  tester has no clock recovery. The rule-based autodetect holds 127 edges
  and does not recognise CAN or USB; the neural recogniser answers for
  only about half of real wires.
- **Not yet tried with outside equipment** (a laptop's Ethernet port,
  sensors); the Tiny Tapeout board driver has run only against the model.

## 8. How it was built, and trying it

The project owner directed the work and ran the hardware; an AI (Claude,
through Claude Code) wrote the RTL, software, tests and documents. A second
AI model reviewing the entry proposed the non-interference proof ("one
promise"), record and replay, and the Ethernet trigger. The last features
were built by AI agents and attacked by separate sceptical AI reviewers
([ai-usage.md](ai-usage.md)).

To try it, open [playground/index.html](playground/index.html) in a
browser: write a program, press Run and watch the pins (its simulator is
checked against the reference model on every clock). The commands to rerun
every check are in the [README](../README.md#quick-start); the design also
runs on FPGA boards ([fpga.md](fpga.md)).
