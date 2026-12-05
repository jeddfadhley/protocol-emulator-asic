# PEMU: protocols in firmware, timing in hardware

*An entry for the Jane Street protocol emulator ASIC competition. Judges
short on time: [the ten-minute tour](judges.md) has browser demos, the
evidence, the limits and one command to rerun the checks.*

**PEMU is a chip that speaks hardware protocols in firmware.** Two small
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
  on every clock, 129 chip tests, 180 tests written from the spec alone by
  another company's AI (all pass), and code we did not write: sigrok's
  decoders agree with PEMU in all 26 cross-checks
  ([section 5](#5-how-we-know-it-works)).

The layout is signed off in an 8x4-tile Tiny Tapeout slot on IHP 130 nm
([section 6](#6-the-chip)).

![PEMU block diagram: a host talks SPI to the chip; two engines with their own program memories, a packet RAM with DMA, and a pin block](figures/block-diagram.svg)

## 1. The problem

A protocol emulator must speak whatever protocol it is pointed at. Fixed
silicon per protocol cannot keep up, and a CPU bit-banging pins cannot meet
the timing: interrupts and caches make every edge late by a varying
amount. PEMU makes **timing the one thing the hardware guarantees**, and leaves everything else to firmware.

## 2. The design

Two engines run programs from their own 64-word memories. **Every
instruction takes exactly `1 + delay` ticks**, stalls only where the
program asks to wait, and can move its output to the falling clock edge
for 10 ns resolution at 50 MHz. Around the engines:

- **Shift registers, side-set and FIFOs**, after the RP2040's PIO.
- **Wait timeouts with a trap**, so a hung bus is handled on the chip.
- **A CRC unit** (any polynomial up to 16 bits), **edge waits** and a
  **timestamp counter**.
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
2026 for fresh AI agents to write. Results will follow the draw.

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

*Work in progress for v5, not on this chip:* a small neural recogniser.
On fresh real captures, voting over 5 recordings of each wire, it was
right 98.3% of the time when it answered (71% of wires), but it missed its
own pre-declared gate on simulated signals (89.7% against 95%). It is
planned as retrainable firmware on v5, beside the rule-based checks.
Details: [instruments.md](instruments.md).

![The v5 recogniser, step by step: listen, fingerprint, tiny network, load decoder, then the decoder confirms or the answer is "not sure"](media/clips/v5-recogniser-pipeline.gif)

*v5, work in progress, not on this chip: how the recogniser names a wire.*

## 5. How we know it works

| Check | What it shows |
|---|---|
| **Timing non-interference** | Two copies of the whole chip run the same program on different data. Whenever the program's branches, waits and FIFO checks go the same way, each pad can change only in the same half clocks in both. Proven for all programs and any run length; breaking any assumption breaks the proof. It is about the RTL, not the layout. Cycle exactness, FIFO safety, traps and DMA rules are proven too. |
| **Programs against their specs** | On the engine RTL, the UART transmitter gives an exact 8N1 frame for every byte, and the Ethernet transmitter exact Manchester code, to 10 ns, for every 18-bit frame (bounded proofs). |
| **Lockstep co-simulation** | The RTL and a separate Python model agree on every register, pin and RAM word, every clock, over random programs (about 700,000 clocks per CI run; 100 million on a second simulator, Verilator). |
| **Protocol tests** | 129 tests run real firmware against device models that enforce each protocol's own rules, through the chip's real SPI pins. sigrok's decoders, which we did not write, agree on all 26 cross-checks (21 protocols); on every CI run the real sigrok-cli gives exactly our runner's annotations (33 of 33 decoder runs). |
| **Tests from another AI** | OpenAI's ChatGPT agent, given only the public spec, wrote 180 tests (60 blind, then 120 aimed at areas we named). We ran them unmodified: all 180 pass on the RTL. Its reading of the spec found 14 unclear places, now clarified ([results](../sealed/README.md)). |
| **Mutation testing** | Bugs planted one at a time, to test the tests. Our checks catch all 59 written by hand, the outside AI's tests 56. Of 300 bugs chosen by a tool, the pre-declared blind run caught 90.3%. Five tests added afterwards raise that to 93.0%, and every bug left changes nothing visible. (An earlier "60 of 60" was miscounted; the script is fixed.) |
| **Timed gate-level** | 126 of the 129 tests pass on the routed netlist at three corners at 50 MHz, none failing (3 very long runs: RTL only). Cell delays only, no wire delays or setup checks; static timing covers those. |
| **FPGA** | On a Basys 3 board the FPGA matches the model register for register over 18,000 single-stepped ticks. |

A solver searching for the shortest program found a 3-instruction edge
timestamper (ours was 4) and showed that the 4-instruction WS2812 driver
cannot be shortened (over an instruction subset, with bounded checks).

The checks have caught real mistakes, such as an SPI interface that lost
a byte per read and a recorder that could capture a running signal
inverted ([verification.md](verification.md); the AI's own mistakes are in
[ai-usage.md](ai-usage.md)).

## 6. The chip

IHP 130 nm (SG13CMOS5L), 8x4 tiles: 29,100 cells (0.46 mm², 39% of the
area), 4,096 latch bits of memory, about 10 mW; DRC, LVS, antenna and
precheck clean. Static timing gives 50 MHz on typical silicon (+2.13 ns
slack) and about 49.5 MHz at the worst corner (1.08 V, 125 °C), where
45 MHz is advised; Ethernet needs exactly 50 MHz, so typical conditions.

![The routed PEMU layout, with the three latch memories labelled](figures/layout.jpg)

The hardest problem was wiring: the first 8x4 layouts ran past GitHub's
6-hour limit. One read port per program memory and latch memories fixed it
([verification.md](verification.md#6-physical-implementation)).

## 7. Limitations

- **Arithmetic is minimal** (add, compare, the CRC unit); CRC-32 and IP
  checksums run on the host.
- **CAN** acknowledges standard data frames only; **USB** is low speed and
  cannot enumerate; **Ethernet** is half duplex (frames up to 124 bytes in,
  117 out).
- **Proofs about programs are bounded** (one UART frame, an 18-bit Ethernet
  frame); the timing non-interference proof is unbounded.
- **The instruments are tested in simulation**, except autodetect, which
  on real captures is right only about half the time. The X-ray misnames
  about a quarter of receivers outside its model family. The bit-error-rate
  tester has no clock recovery. Autodetect holds 127 edges and does not
  recognise CAN or USB.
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
