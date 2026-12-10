# 10BASE-T Ethernet on Chronium

## At a glance

- Real 10 Mbit/s Ethernet (10BASE-T) with **no Ethernet hardware**: `eth_tx` is 16 instructions, `eth_rx` 15.
- The packet RAM and DMA feed them at wire speed; the host handles ARP, ping and UDP.
- A trigger can send a reply exactly 9.70 µs after a matching frame, with no host involved.
- Tested in simulation against a laptop model; not yet connected to a real laptop.

![10BASE-T waveform from eth_tx: Manchester-coded preamble, start-of-frame delimiter and broadcast address on TD+ and TD-](figures/ethernet.svg)

## Overview

Chronium speaks real 10 Mbit/s Ethernet (10BASE-T) with no Ethernet hardware
on the chip. Two short programs do the line coding: `eth_tx`
(16 instructions) and `eth_rx` (15 instructions). The packet RAM and DMA
feed them at wire speed. The aim: plug the chip into a laptop, and the
laptop sees a link, can `ping` the chip, and receives the chip's UDP packets
in Wireshark. In simulation all of that works against a laptop model
(`eth_ping`, below), and on the FPGA board frames pass between the engines;
a real laptop has not been connected yet.

```
   laptop  <-- Cat5 cable -->  RJ45 jack with magnetics
                                 TD+/TD-  <- 2 x 33 ohm <-  GPIO0 / GPIO1 (eth_tx, PINCFG.DIFF)
                                 RD+/RD-  -> comparator  ->  IN8 = ui_in[0]  (eth_rx)
                                                  PEMU  <-- SPI -->  host (RP2040, or a PC via the FPGA bridge)
```

## What the chip does, and what the host does

| Layer | Where | How |
|-------|-------|-----|
| Manchester line code, 10 Mbit/s | engines | `eth_tx` / `eth_rx` firmware, cycle-exact at 50 MHz |
| Link pulses (so the other side shows "link up") | engine 0 | `eth_tx`, using a WAIT timeout as a 1.3 ms timer |
| Preamble/SFD detection, end of frame | engine 1 | `eth_rx`: "1, 1" ends the SFD; a WAIT timeout ends the frame |
| Moving frames to and from memory | DMA | packet RAM words 0-63 receive, 64-127 transmit |
| FCS (CRC-32) | host, or the chip with `eth_tx_fcs` / `eth_rx_fcs` (the 32-bit CRC unit) | `sw/pemu/eth.py`; `sw/programs/eth_tx_fcs.pasm`, `eth_rx_fcs.pasm` |
| ARP, IPv4, ICMP, UDP | host | `sw/pemu/eth.py`, plain Python (also MicroPython) |

## How the firmware works

**Transmit.** 10BASE-T sends each bit as two halves: the inverse of the bit,
then the bit. Every bit therefore has a transition in its middle, and the
receiver locks onto those. At 50 MHz one bit is 5 clocks. The inner loop is
4 instructions and exactly 5 ticks:

```
bit:
    mov pins, ~x       side 1 [1]   ; first half: inverted bit (2.5 ticks)
    mov pins, x late   side 1       ; second half: the bit, half a tick late
    out x, 1           side 1       ; next bit from the OSR (refilled by autopull + DMA)
    jmp y--, bit       side 1
```

`PINCFG.DIFF` makes GPIO1 the inverse of GPIO0, so one `mov pins` drives
the differential pair. Side-set drives the pair's *direction*: between
frames both wires are released, which puts 0 V across the transformer
(10BASE-T idle). After the last bit the line stays positive for 300 ns
(TP_IDL). While no frame is waiting, the `wait 1 flag 0 timeout` that
waits for the host doubles as a timer: every 12th timeout sends a 100 ns
normal link pulse, one every 15.7 ms (the standard asks for 16 ± 8 ms).

A bit is 5 clocks, so each half has to be 2.5 clocks. The mid-bit write is
`mov pins, x late`: its pins change half a clock after the instruction, on
the falling clock edge. So both halves of every bit are exactly 50 ns, as
the standard specifies, from a 50 MHz clock. This half-clock timing is a
general Chronium feature (every pin has 10 ns resolution), not an Ethernet
special case.

**Receive.** After each mid-bit edge, the bit is the line level just after
it. The receiver waits for an edge (`wait any edge`), samples the line,
and starts waiting again exactly 3 clocks later. That skips the possible
transition at the bit boundary (2-3 clocks after the edge) and catches the
next mid-bit edge (4-6 clocks after). Because it re-locks on every bit, a
clock error between the two sides never builds up:

```
data:
    wait any edge 0 timeout   ; mid-bit edge
    in pins, 1                ; the bit is the level just after it
    jmp x--, data             ; back exactly 3 clocks after the edge
```

To find the start of a frame, the receiver hunts for two 1 bits in a row:
the preamble is 1010...10 and the SFD ends in 11. Each hunting path re-waits
exactly 3 clocks after its edge, using free wraps and fall-throughs. When
the line stops toggling, the data WAIT times out. The trap handler then
pushes the last partial word and the number of unused bits, and raises
flag 1 for the host.

## Measured tolerance (receive)

The tolerance test (`sw/tests/test_eth.py`) sends frames from an independent
10 Mbit/s clock at every phase relative to Chronium's clock:

| Sender clock error | Edge jitter ±0-4 ns | ±6 ns | ±8 ns |
|--------------------|---------------------|-------|-------|
| 0 ppm | 100% | 100% | 60% |
| ±100 ppm (the standard's limit) | 100% | ~80% | ≤3% |
| ±2000 ppm | 100% | ~65% | 0% |

The ±4 ns column is part of CI. The limit comes from sampling at 50 MHz
(20 ns): over a short cable, jitter is a few nanoseconds.

On the Tiny Tapeout demo board the clock is only as accurate as the
board's crystal (one board measured +92 ppm); see
[tt-demoboard.md](tt-demoboard.md#ethernet-on-the-demo-board).

The first version of `eth_rx` failed 1 frame in 30 at ±2 ns jitter. This
sweep found it: two hunting paths re-waited 4 clocks after an edge instead
of 3, so the receiver could slip onto boundary transitions just as the SFD
arrived. Restructuring the hunt so that every path re-waits after exactly
3 clocks fixed it.

## Using it

**Laptop side.** Give the laptop's Ethernet adapter a static address, for
example `192.168.7.1`, netmask `255.255.255.0`. USB-Ethernet adapters work.
The link comes up at 10 Mbit/s half duplex by parallel detection; nothing to
configure.

**Chip side**, from the FPGA host (see [fpga.md](fpga.md)) or the demo
board's MicroPython:

```python
chip.eth_start()                       # load eth_tx + eth_rx, arm the receive DMA
chip.eth_send(eth.udp_frame(b"hi"))    # broadcast UDP to port 7777, see it in Wireshark
chip.eth_serve()                       # answer ARP, ping and UDP echo as 192.168.7.2
```

Then, on the laptop, `ping 192.168.7.2`.

`pemu_board.eth_selftest()` runs the same firmware with no hardware at all:
engine 0 transmits, engine 1 receives through the on-chip loopback.

**Electrical.**
- **Transmit:** GPIO0 (TD+) and GPIO1 (TD-), each through a 33-47 Ω resistor,
  to the TD pins of an RJ45 jack with built-in magnetics (for example a
  HanRun HR911105A breakout).
- **Receive:** RD+/RD- go to a comparator with about 100 Ω across the pair
  and the common mode biased into the comparator's input range. On the
  Basys 3, the FPGA's differential input buffer is the comparator (see
  [fpga.md](fpga.md)). On the ASIC, use an external comparator into
  `ui_in[0]`.
- If nothing is received, swap RD+ and RD-: the receiver needs the
  standard polarity.

## Trigger: a reply at a fixed time, with no host

[`eth_trigger.pasm`](../sw/programs/eth_trigger.pasm) (21 instructions) is
the receiver with a different job. While each bit arrives, the CRC unit
hashes the first 112 bits of the frame (both MAC addresses and the
EtherType) at no cost in instructions. When the frame ends, that 16-bit
signature is compared with the one the host asked for. On a match, the
engine waits the 9.6 µs interframe gap that 10BASE-T requires and raises
flag 0. The unchanged `eth_tx` on the other engine then sends a reply that
the host staged in the packet RAM beforehand.

**The reply leaves 485 clocks (9.70 µs) after the end of the matching
frame, every time** (measured from the sender's scheduled end of the frame;
from the last edge on the receive pin it is 483.5 clocks, 9.67 µs): for short and long frames, and for senders whose clocks
are 100 ppm off and at other phases (the receiver samples to one clock,
20 ns). The host decides what to send and when to re-arm. The chip decides
whether and when to send it, with timing that software cannot match. It is
a pre-armed order sent from hardware, at the scale of a 1.7 mm² chip.

- Scenarios ([`sw/pemu/more/ethtrigger.py`](../sw/pemu/more/ethtrigger.py)):
  `eth_trigger` sends five frames. Three match, one is from another
  sender, and one has another EtherType; exactly the three are answered,
  each with the reply staged for it, at the same latency. In
  `eth_trigger_phase` the sender is 100 ppm fast at another phase. Both
  pass on the model and the RTL.
- Limits: the signature is 16 bits, so about 1 in 65,536 unrelated headers
  would match too. Add the source MAC to the header, or check the reply's
  trigger on the host, if that matters. One reply is staged at a time,
  and the host re-arms it.

## Limits

- Frames up to 124 bytes are received whole (longer ones are captured up to
  124 bytes and the rest skipped). Frames up to 117 bytes, FCS included, can
  be sent. A default ping (98 bytes plus FCS) fits both ways.
- Half duplex, no collision detection. On a point-to-point cable to a laptop
  this does not matter.
- The host computes the FCS and handles every protocol above Ethernet. The
  chip moves bits at wire speed; the host only touches whole frames.
- The firmware's timing assumes a 50 MHz clock (5 clocks per bit), and
  10BASE-T allows only ±0.01%, so Ethernet needs exactly 50 MHz. The
  layout passes static timing at 66 MHz at three PVT corners, nominal RC
  only (setup slack +0.617 ns at the slow corner, 1.08 V, 125 °C; gds run
  48342849016, `src/config.json`), so at 50 MHz, scaled and not
  re-analysed, full-cycle register paths have about 5.5 ns of setup margin
  and half-cycle paths about 3.2 ns. No simulation ran above 50 MHz, and
  pad paths rest on the Tiny Tapeout template's assumed 4 ns I/O delay and
  6 fF load.

## Verification

- `eth_loopback`: the transmitter and receiver against each other, on-chip.
- `eth_tx`: a link-partner model samples the pins twice per clock and
  checks every bit cell (two halves of exactly 50 ns), the preamble, TP_IDL length, link pulse width and spacing, and
  the FCS.
- `eth_rx`, `eth_rx_drift`: frames from an independent clock (phase offset,
  +100 ppm, ±3 ns jitter), interleaved link pulses, and a frame longer than
  the buffer.
- `eth_ping`: a laptop model sends ARP and ping; the chip, driven by the
  host code through its real SPI pins, answers both.

All of these run on the Python model, on the RTL through SPI, and on the
gate-level netlist in CI.
