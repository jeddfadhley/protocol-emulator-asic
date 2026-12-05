# PEMU: write-up

*Entry for the Jane Street protocol emulator ASIC competition. This is the
overview, about five pages; each section links to the detailed document.*

**For judges:** [a ten-minute tour](judges.md): the idea, three things to
try in the browser, why the results can be trusted, the limits, and one
command to rerun the checks.

**PEMU is a chip that speaks hardware protocols in firmware.** Two small
engines drive and sample pins with timing exact to the clock. UART, SPI,
I2C, CAN and 10 Mbit/s Ethernet are programs of 2 (SPI) to 64 (CAN
receive) instructions, and a new protocol needs no new silicon.

![The PEMU emu, drawn in metal on the chip's own layout: an emu, a sun, an egg and the letters PEMU in the top-right corner of the routed design](figures/chip-art.jpg)

*The emu on the chip: drawn in top-layer metal in a free corner of the
signed-off layout, between the power stripes.*

**Its one promise: data cannot move an edge.** The clock on which a pin
changes is fixed by the program. Data can alter it only where the program
explicitly branches on that data. We prove this for every program and
every input ([section 5](#5-how-we-know-it-works)). It is the property a
trading system wants from its network hardware, and constant-time
cryptography from its code.

- **Flexible.** 27 protocols, each tested against a model of the device
  on the other end. 17 were written for hardware already frozen: five
  after the first freeze, twelve on the final chip with no change at all.
  It also makes **640×480 VGA video**, a **music box** and a **MIDI
  synthesizer** with no video or audio hardware.
- **It learns protocols nobody wrote.** It records any signal and plays it
  back with every edge on the recorded clock. In simulation, a TV remote is
  cloned by recording it once, carrier included.
- **It answers on a schedule.** An Ethernet trigger recognises a chosen
  frame and sends a pre-staged reply **9.70 µs after the frame ends**, in
  every simulated case, with no host involved.
- **It measures other chips.** It sends a chip signals damaged by an exact
  amount and infers how its receiver is built from where it stops
  understanding ([section 4](#4-measuring-other-chips-the-timing-x-ray)).
- **Checked from every side:** formal proofs, a reference model compared
  on every clock, 129 chip tests, 60 of 60 planted bugs caught, and code we
  did not write: sigrok's open-source decoders agree with PEMU in all 26
  cross-checks ([section 5](#5-how-we-know-it-works)).

The layout is signed off in an 8x4-tile Tiny Tapeout slot on IHP 130 nm
([section 6](#6-the-chip)).

![PEMU block diagram: a host talks SPI to the chip; two engines with their own program memories, a packet RAM with DMA, and a pin block](figures/block-diagram.svg)

## 1. The problem

A protocol emulator must speak whatever protocol it is pointed at. Fixed
silicon per protocol cannot keep up, and a CPU bit-banging pins cannot meet
the timing: interrupts and caches make every edge late by a different
amount each time. PEMU makes **timing the one thing the hardware
guarantees**, and leaves everything else to firmware.

## 2. The design

Two engines run programs from their own 64-word memories. **Every
instruction takes exactly `1 + delay` ticks**, stalls only where the
program asks to wait, and can move its output to the falling clock edge
for 10 ns resolution at 50 MHz. Around the engines:

- **Shift registers, side-set and FIFOs**, after the RP2040's PIO.
- **Wait timeouts with a trap**, so a hung bus is handled on the chip.
- **A CRC unit** with any polynomial up to 16 bits, fed bit by bit.
- **Edge waits and a timestamp counter**, for measuring signals.
- **A packet RAM with DMA**, so a whole Ethernet frame streams at wire speed.
- **Differential outputs and any-edge waits**, for 10BASE-T Ethernet.
- **Constant-time conditionals.** `skip <cond>` cancels the next
  instruction, but the cancelled instruction still takes its tick, so a
  branch costs the same time either way. There is also an add and a wait
  that ends on whichever of two events comes first.

A host (the Tiny Tapeout board's RP2040, or a PC) loads programs and moves
data over SPI.

**What PIO and PRU lack.** The RP2040's PIO has no wait timeouts (its
waits can hang forever), CRC unit, on-chip packet DMA, half-clock outputs
or differential pairs. TI's PRU is a full 32-bit RISC core;
neither comes with a proof that data cannot move its timing.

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

**Ethernet with no Ethernet hardware.** `eth_tx` (16 instructions) drives
a differential pair, each mid-bit transition exactly 50 ns in (simulated):

![10BASE-T waveform from eth_tx: Manchester-coded preamble, start-of-frame delimiter and broadcast address on TD+ and TD-](figures/ethernet.svg)

Details: [isa.md](isa.md), [programming.md](programming.md), [ethernet.md](ethernet.md).

## 3. Does it generalise?

**Blind tests.** We froze the hardware and added five protocols that played
no part in its design: 1-Wire, NEC infrared, a PS/2 keyboard host, ARM's
Serial Wire Debug and CAN transmit. All five fitted. A sixth, a full CAN
receiver, did not. That failure showed what was missing, so v4 added
compare, add and wait-for-either, and the receiver now fits in exactly 64
instructions. The hardware has not changed since. Twelve more protocols
were then written for it, from cars (LIN, SENT) to drones (S.BUS,
DShot), with no workaround. All 27:

| Instructions | Protocols (instructions) |
|---|---|
| 2-8 | SPI controller 2, PDM microphone 3, WS2812 4, SENT 5, UART transmit 6, JTAG 7, DShot 7, USB low-speed transmit 8, IrDA transmit 8 |
| 10-19 | USB receive 10, UART receive 11, I2S 12, SWD 13, Wiegand 13, SD card 15, Ethernet receive 15, Ethernet transmit 16, IrDA receive 16, 1-Wire 18, DHT22 19, SPI device 19 |
| 21-30 | NEC 21, CAN transmit 21, S.BUS 21, HDLC receive 23, MDIO 25, DALI 26, I2C 27, DMX512 27, PS/2 29, LIN 30 |
| 37-64 | rotary encoder 37, HDLC transmit 42, CAN receive with acknowledge 64 |

([new-protocols.md](new-protocols.md) has every program and its tests.)

![A VGA frame produced by the PEMU RTL: the PEMU emu beside the words PEMU and HELLO, in green on dark blue, with a border](figures/vga-frame.png)

**Protocols nobody wrote: record and replay.** `record` (12 instructions)
captures any signal into the packet RAM, edge by edge. `replay` (11) plays
it back by DMA with every interval exact to the clock. `replay_ir` (15)
adds the 38 kHz carrier: a learning infrared remote. In simulation, a
remote's button press, recorded and replayed through an LED, is read back
by the chip's own NEC decoder.

**A reply at a fixed time: the Ethernet trigger.** `eth_trigger` (21
instructions) hashes the first 112 bits of each frame in the CRC unit as
they arrive. On a match it waits the interframe gap and fires `eth_tx` on
the other engine, which sends a reply staged in advance. It leaves **485
clocks (9.70 µs) after the trigger frame's last edge**, for short and long
frames and for senders 100 ppm off at different phases (the receiver
samples to one clock, 20 ns).

**The stranger test.** In the [stranger test](../stranger/README.md),
whose rules are committed, a public random beacon draws ten protocols from
sigrok's decoder list on 7 December 2026 for fresh AI agents to write.
Results will be added after the draw.

## 4. Measuring other chips: the timing X-ray

A receiver samples each bit at moments its designer chose, which no
datasheet gives. Because PEMU's edges cannot move, it can send a chip
signals damaged by exact amounts and map where the chip stops
understanding; the map's shape gives away the design. **All results are from simulation.** Against two
receivers whose insides are known from their code, PEMU's own `uart_rx`
and sigrok's UART decoder, every one of about 11,700 map cells matched the
prediction. It recovered the hidden design of 120 of 120 simulated UARTs
with invented parameters. For 80 receivers built outside its model family
it said "unknown" for 59 and misnamed 21.

![Maps of where a glitch breaks two simulated UARTs: glitch position across, width down; blue means the byte still arrived](figures/xray-uart-glitch.png)

*A 3-sample vote (top) needs the glitch to cover two samples, hence the
flat floor; one sample (bottom) gives a point. The X-ray named both.*

**Try it in your browser:** the [X-ray explorer](xray-explorer/index.html)
runs the real `replay` and `uart_rx` firmware on the playground's chip
model, paints the map as it computes, and counts the cells that match the
prediction from `uart_rx`'s code; three simulated receivers have sliders
for their hidden sample tick and clock error.

A **bit-error-rate tester** (3 + 14 instructions) checks every bit of a
standard PRBS-7 or PRBS-15 at up to 4.5 Mbit/s with no shared seed.
**"What is this wire?"** names an unknown signal among 17 protocols and
loads its decoder (100% of clean simulated signals, 98.6% with jitter and a
glitch). Details: [instruments.md](instruments.md).

## 5. How we know it works

| Check | What it shows |
|---|---|
| **Timing non-interference** | Two copies of the engine run the same program on different data. Whenever they take the same branches, every pin changes on the same clock in both. Proven for all programs and unlimited run length; removing any assumption makes the proof fail, so each one is needed. Cycle exactness, FIFO safety, traps and DMA rules are proven too. |
| **Programs against their specs** | On the engine RTL, the UART transmitter gives an exact 8N1 frame for every byte, and the Ethernet transmitter exact Manchester code, to 10 ns, for every 18-bit frame (bounded proofs). |
| **Lockstep co-simulation** | The RTL and a separate Python model agree on every register, pin and RAM word, every clock, over random programs (about 700,000 clocks per CI run). |
| **Protocol tests** | 129 tests run real firmware against device models that enforce each protocol's own rules, through the chip's real SPI pins. sigrok's decoders, which we did not write, agree on all 26 cross-checks (21 protocols). |
| **Mutation testing** | 60 realistic bugs planted one at a time; all 60 caught. This checks the tests themselves. |
| **Timed gate-level** | 126 of the 129 tests pass on the routed netlist at three process corners at 50 MHz, none failing (the other 3, long bit-error-rate runs, ran on the RTL only). This simulation applies cell delays but not wire delays or setup checks; static timing puts the slow corner at about 49.5 MHz. |
| **FPGA** | On a Basys 3 board the FPGA matches the model register for register over 18,000 single-stepped ticks. |

A solver searches for the shortest program meeting a spec. It found a
3-instruction edge timestamper (ours was 4) and showed that the
4-instruction WS2812 driver cannot be shortened without changing its
waveform. These results hold over an instruction subset, and the
correctness checks are bounded.

The checks have caught real mistakes, such as an SPI interface that lost
a byte per read and a first `skip` whose timing depended on its
condition. Details:
[verification.md](verification.md), and the AI's own mistakes in
[ai-usage.md](ai-usage.md).

## 6. The chip

IHP 130 nm (SG13CMOS5L), 8x4 tiles: 29,100 cells (0.46 mm², 39% of the
area), 4,096 latch bits of memory, about 10 mW; DRC, LVS, antenna and
precheck clean. Static timing gives 50 MHz on
typical silicon (+2.13 ns slack) and about 49.5 MHz at the worst corner
(1.08 V, 125 °C): use 45 MHz there; Ethernet needs exactly 50 MHz, so
it needs typical conditions.

![The routed PEMU layout, with the three latch memories labelled](figures/layout.jpg)

The hardest problem was wiring: with three routing layers, the first 8x4
layouts ran past GitHub's 6-hour limit. One read port per program memory,
and latches instead of flip-flops for memory, fixed it
([verification.md](verification.md#6-physical-implementation)).

## 7. Limitations

- **Arithmetic is minimal**: add, compare and the CRC unit. Heavier work
  (CRC-32, IP checksums) runs on the host.
- **CAN** acknowledges standard data frames only. **USB** is low speed and
  cannot answer a host fast enough to enumerate. **Ethernet** is half
  duplex, with frames up to 124 bytes received and 117 sent.
- **Proofs about programs are bounded** (one UART frame, an 18-bit Ethernet
  frame); the timing non-interference proof is unbounded.
- **The instruments are tested in simulation only.** The X-ray misnames
  about a quarter of receivers outside its model family. The bit-error-rate
  tester has no clock recovery (the far end must be within a few tens of
  ppm). Autodetect holds 127 edges and does not recognise CAN or USB.
- **Not yet tried with outside equipment** (a laptop's Ethernet port,
  sensors, transceivers); the Tiny Tapeout board driver has run only
  against the model.

## 8. How it was built, and trying it

The project owner directed the work and ran the hardware; an AI (Claude,
through Claude Code) wrote the RTL, software, tests and documents. In
December a second AI model reviewing the entry proposed the
non-interference proof, record and replay, and the Ethernet trigger; the
"one promise" framing came from that review. The last features were
built by AI agents and attacked by separate sceptical AI reviewers
([ai-usage.md](ai-usage.md)).

To try it, open [playground/index.html](playground/index.html) in a
browser: write a program, press Run and watch the pins. Its simulator is
checked against the reference model on every clock. The commands to rerun
every check are in the [README](../README.md#quick-start); the design also
runs on FPGA boards: tested on a Basys 3, with ports for other boards
([fpga.md](fpga.md)).
