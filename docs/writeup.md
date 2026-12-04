# PEMU: write-up

*Entry for the Jane Street protocol emulator ASIC competition. This is the
overview, about five pages; each section links to the detailed document.*

**PEMU is a chip that speaks hardware protocols in firmware.** Two small
engines drive and sample pins with timing exact to the clock. UART, I2C,
CAN, USB and 10 Mbit/s Ethernet are programs of 2 to 64 instructions, and
a new protocol needs no new silicon.

**Its one promise: data cannot move an edge.** When a pin changes depends
only on the program and the decisions it explicitly asks for, never on the
values it is handling. This is proven for every program and every input,
by comparing two copies of the engine ([section 4](#4-how-we-know-it-works)).
It is the property a trading system wants from its network hardware, and
constant-time cryptography from its code. What it makes possible:

- **It learns protocols nobody wrote.** It records any signal and plays it
  back with every edge on the recorded clock. A TV remote is cloned by
  recording it once, carrier included.
- **It answers on a schedule.** An Ethernet trigger recognises a chosen
  frame and sends a pre-staged reply **9.70 µs after the frame ends, every
  time**, with no host involved.
- **It is judged by code we did not write.** sigrok's open-source protocol
  decoders read PEMU's output on 26 protocols and agree on every one.

At a glance:

- **33 protocols**, each tested against a model of the device on the other
  end, 17 of them added after the hardware was frozen. Beyond protocols:
  **640×480 VGA video**, a **music box** and a **MIDI synthesizer**, on a
  chip with no video or audio hardware.
- **Checked from every side:** a separate reference model compared on
  every clock, formal proofs, 93 chip tests passing on the routed layout
  with real gate delays at three corners, 59 of 59 planted bugs caught, and
  an FPGA board matching the model register for register.
- **Layout signed off** in an 8x4-tile Tiny Tapeout slot on IHP 130 nm: 50 MHz
  on typical silicon, about 10 mW, with the PEMU emu drawn in metal.
- **Try it in a browser:** [playground/index.html](playground/index.html).

![PEMU block diagram: a host talks SPI to the chip; two engines with their own program memories, a packet RAM with DMA, and a pin block](figures/block-diagram.svg)

## 1. The problem

A protocol emulator has to speak whatever wire protocol it is pointed at:
UART today, a sensor's one-off bus tomorrow, Ethernet the day after. Fixed
silicon for each protocol cannot keep up. A CPU bit-banging pins cannot meet
the timing, because interrupts and caches make every edge a little late, by
a different amount each time. PEMU's answer is to make **timing the one
thing the hardware guarantees**, and leave everything else to firmware.

## 2. The design

Two engines run programs from their own 64-word memories. **Every
instruction takes exactly `1 + delay` ticks**, stalls only where the
program asks to wait, and can move its output to the falling clock edge
for 10 ns resolution at 50 MHz. Around the engines:

- **Shift registers, side-set and FIFOs**, after the RP2040's PIO, so a
  serial protocol's inner loop is two to four instructions.
- **Wait timeouts with a trap**, so a hung bus or a missing sensor is handled
  on the chip, without host polling.
- **A CRC unit** with any polynomial up to 16 bits, fed bit by bit as data
  moves.
- **Edge waits and a timestamp counter**: a logic analyser in four
  instructions.
- **A packet RAM with DMA**, so a whole Ethernet frame streams at wire speed
  without waiting for the slow host link.
- **Differential outputs and any-edge waits**, which is how 31 instructions
  speak 10BASE-T Ethernet with no Ethernet hardware.
- **Constant-time conditionals.** `skip <cond>` cancels the next
  instruction when a condition holds, but the cancelled instruction still
  takes its tick, so a branch costs the same time either way. Add and
  wait-for-either-of-two-events complete the set.

A host (the Tiny Tapeout board's RP2040, or a PC) loads programs and moves
data over SPI; arithmetic-heavy layers (CRC-32, IP) run there.

This is the complete UART transmitter. Because every instruction takes
`1 + [n]` ticks, the bit timing can be read straight off the source:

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
TD+/TD- as a differential pair; each 100 ns bit has its mid-bit transition
exactly 50 ns in. This waveform is drawn from simulation of the shipped
firmware, not by hand:

![10BASE-T waveform from eth_tx: Manchester-coded preamble, start-of-frame delimiter and broadcast address on TD+ and TD-](figures/ethernet.svg)

Details: [isa.md](isa.md) (the spec), [programming.md](programming.md)
(a tutorial), [ethernet.md](ethernet.md), and the README's comparison with
PIO and TI's PRU.

## 3. Does it generalise?

**Blind tests.** We froze the hardware and added five protocols that played
no part in its design: 1-Wire, NEC infrared, a PS/2 keyboard host, ARM's
Serial Wire Debug and CAN transmit. All five fitted. A full CAN receiver did
not, and that told us exactly what was missing: v4 added compare, add and
wait-for-either, and the CAN receiver, which acknowledges frames, now fits in
64 instructions. On the final chip, twelve more from industries the design
never considered fitted with no workaround:

- **Cars:** LIN, SENT
- **Lighting and access control:** DALI, Wiegand
- **Debug:** JTAG, MDIO
- **Audio:** I2S, PDM microphones
- **Drones and radio control:** S.BUS, DShot
- **Data links:** IrDA, HDLC

Some reuse the hardware in ways it was not designed for: the CRC unit as a
parity checker, and bit-reversed as the X.25 checksum. After the layout was
signed off, VGA video, a music box and a MIDI synthesizer came next; they
are not protocols at all.
([new-protocols.md](new-protocols.md), with every program and its size.)

![A VGA frame produced by the PEMU RTL: the PEMU emu beside the words PEMU and HELLO, in green on dark blue, with a border](figures/vga-frame.png)

**Protocols nobody wrote: record and replay.** `record` (7 instructions)
captures any signal into the packet RAM, edge by edge. `replay` (11) plays
it back by DMA with every edge on its recorded clock: a random 100-edge
signal comes back with every interval exact. `replay_ir` (15) adds the
38 kHz carrier, which makes it a learning infrared remote. In the test, a
remote's button press is recorded and replayed through an LED into a
receiver module, and the chip's own NEC decoder reads back the same button.
The host never touches the recording, so PEMU can emulate a device it has
heard only once.

**A reply at a fixed time: the Ethernet trigger.** `eth_trigger` (24
instructions) is the Ethernet receiver with one more job. The CRC unit
hashes the first 112 bits of each frame as they arrive, at no instruction
cost. On a match, the engine waits the 9.6 µs interframe gap and fires
`eth_tx` on the other engine, which sends a reply staged in advance. It
leaves **485 clocks (9.70 µs) after the trigger frame's last edge**, for
short and long frames and for senders 100 ppm off at different phases. The
host decides what to say; the chip decides when, to the clock. Building it
also found a real bug in the shipped receiver: frames longer than its
buffer were followed by phantom frames. The firmware is fixed and a new
test covers it.

**The stranger test.** Our blind tests were run by the chip's designers.
The [stranger test](../stranger/README.md) removes them:

- **No one chose the protocols.** Ten are drawn from sigrok's decoder list
  by a public random beacon (drand, 7 December 2026), with the rules
  committed before the draw.
- **Fresh AI agents do the work.** Each gets only the manual, the
  assembler and the model.
- **sigrok judges.** Its decoder must read the chip's output exactly.

Every result is published, failures included. *Results: to be added after
the draw.*

## 4. How we know it works

Correctness rests on checks anyone can re-run, not on review.

| Check | What it shows |
|---|---|
| **Timing non-interference** | Two engine copies run the same program with all data and inputs free. If they make the same control decisions, every PC, delay, tick and pin-write clock is identical, unbounded (k-induction). Programs that never branch on data are proven constant-time. Dropping any assumption gives a counterexample, so none is vacuous. |
| **Programs against their specs** | The shipped UART transmitter gives an exact 8N1 frame for all 256 byte values. The Ethernet transmitter gives exact Manchester code, checked every 10 ns, for every 18-bit frame. Both run on the real engine RTL (bounded proofs). |
| **Hardware proofs** | Cycle exactness, FIFO safety and ordering, traps, DMA rules: all inputs, bounded plus induction. |
| **Lockstep co-simulation** | The RTL and a separate Python model agree on every register, pin and RAM word, every clock, over random programs (about 700,000 clocks per CI run). |
| **Protocol tests** | 93 tests run real firmware against device models that enforce each protocol's own rules, through the chip's real SPI pins. |
| **Judged by others' code** | sigrok's decoders, which we did not write, decode PEMU's output on 26 protocols; every value matches. |
| **Mutation testing** | 59 realistic bugs planted one at a time; all 59 caught. This checks the tests themselves. |
| **Timed gate-level** | All 93 tests pass on the routed netlist with real gate delays, at three process corners, at 50 MHz. |
| **Real hardware** | On a Basys 3 FPGA board: the self-tests pass, and the chip matches the model register for register over 18,000 single-stepped ticks. |
| **Sign-off** | Tiny Tapeout CI: DRC, LVS, antenna and precheck clean. |

They have caught real mistakes, which is the evidence that they bite:

- An SPI interface that lost a byte per read.
- A comparison no test exercised at equality.
- A power-up strap that worked only with zero gate delays.
- A first `skip` whose timing depended on its condition, which the
  non-interference proof now rules out for good.
- The Ethernet receiver's phantom frames.

Details: [verification.md](verification.md), and the AI's own mistakes in
[ai-usage.md](ai-usage.md).

## 5. The chip

IHP 130 nm (SG13CMOS5L), 8x4 tiles: 29,100 cells (0.46 mm², 39% of the
area), 4,096 latch bits of memory, about 10 mW. It runs at 50 MHz on
typical silicon (+2.13 ns slack), and at about 49.5 MHz at the worst
corner (1.08 V, 125 °C).

![The routed PEMU layout, with the three latch memories labelled](figures/layout.jpg)

The layout was the hardest engineering problem. This process routes on
three metal layers, and the first 8x4 layouts ran out of GitHub's 6-hour
limit while still wiring. The router's reports pointed at the memories.
Two redesigns fixed it: one read port per program memory, and latch arrays
instead of flip-flops (half the size). The final layout takes 2 h 25 min.
The emu at the top right is drawn on the top metal layer, in the one corner
with no logic under it. ([verification.md](verification.md#6-physical-implementation))

## 6. Limitations

- **Arithmetic is minimal**: add, compare and the CRC unit. Heavier work
  (CRC-32, IP checksums) runs on the host.
- **Programs are at most 64 instructions**; the CAN receiver uses every word.
- **CAN** acknowledges standard data frames only. **USB** is low speed and
  cannot answer a host fast enough to enumerate. **Ethernet** is half
  duplex, with frames up to 124 bytes received and 117 sent.
- **At the worst corner 50 MHz is just out of reach** (-0.18 ns). Use 45 MHz
  when hot and at low voltage. Every protocol except Ethernet still works
  there; Ethernet needs exactly 50 MHz, so it needs typical conditions.
- **Proofs about programs are bounded** (one UART frame, an 18-bit Ethernet
  frame). The timing non-interference proof is unbounded.
- **Not yet tried with outside equipment:** a laptop's Ethernet port, or
  the sensors and transceivers. The Tiny Tapeout board driver has run only
  against the model.

## 7. How it was built, and trying it

The project owner directed the work and ran the hardware; an AI (Claude,
through Claude Code) wrote the RTL, software, tests and documents
([ai-usage.md](ai-usage.md)).

To try it, open [playground/index.html](playground/index.html) in a
browser: write a program, press Run and watch the pins. Its simulator is
checked against the reference model on every clock. To rerun the checks:

```bash
pip install -r test/requirements.txt    # cocotb, pytest; needs Icarus Verilog
cd sw && python -m pytest -q tests      # model, firmware, sigrok checks
cd ../test && make                      # the 93 chip tests on the RTL
../formal/run.sh && ../formal/ni_run.sh # proofs (Yosys + Yices)
```

Or run it on a Basys 3 FPGA board ([fpga.md](fpga.md)).
