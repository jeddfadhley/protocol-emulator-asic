# 10BASE-T Ethernet on PEMU

## At a glance

- Real 10 Mbit/s Ethernet (10BASE-T) with **no Ethernet hardware**: `eth_tx` is 25 instructions at 60 MHz, `eth_rx` 15.
- The packet RAM and DMA feed them at wire speed; the host handles ARP, ping and UDP.
- A trigger can send a reply in 9.633333 µs after an aligned matching frame at 60 MHz, with no host involved.
- Tested in simulation against a laptop model; not yet connected to a real laptop.

![10BASE-T waveform from eth_tx: Manchester-coded preamble, start-of-frame delimiter and broadcast address on TD+ and TD-](figures/ethernet.svg)

## Overview

PEMU speaks real 10 Mbit/s Ethernet (10BASE-T) with no Ethernet hardware
on the chip. Two short programs do the line coding: `eth_tx`
(25 instructions at 60 MHz, 16 at 50 MHz) and `eth_rx` (15 instructions). The packet RAM and DMA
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
| Manchester line code, 10 Mbit/s | engines | `eth_tx` / `eth_rx` firmware, cycle-exact at 50 and 60 MHz |
| Link pulses (so the other side shows "link up") | engine 0 | `eth_tx`, using a WAIT timeout as a 1.09 ms timer at 60 MHz |
| Preamble/SFD detection, end of frame | engine 1 | `eth_rx`: "1, 1" ends the SFD; a WAIT timeout ends the frame |
| Moving frames to and from memory | DMA | packet RAM words 0-63 receive, 64-127 transmit |
| FCS (CRC-32) | host, or the chip with `eth_tx_fcs` / `eth_rx_fcs` (v5's 32-bit CRC unit) | `sw/pemu/eth.py`; `sw/programs/eth_tx_fcs.pasm`, `eth_rx_fcs.pasm` |
| ARP, IPv4, ICMP, UDP | host | `sw/pemu/eth.py`, plain Python (also MicroPython) |

## How the firmware works

The Tiny Tapeout board profile uses **60 MHz**. The 50 MHz FPGA profile remains available. The board driver selects Ethernet setup from the transport clock. To select firmware on a Python host, call `pemu.ethfirmware.program(name, core_hz)`. Direct assembly of the top-level PASM uses its 50 MHz defaults. The two transmitters have separate [60 MHz sources](../sw/programs/60mhz/). The three raw receivers share source with named delay overrides. Use `eth_tx_cfg(core_hz=...)` or `eth_tx_fcs_cfg(core_hz=...)` for the matching link pulse divider. For a triggered reply select `program("eth_tx_trigger", 60_000_000)` on engine 0 and `program("eth_trigger", 60_000_000)` on engine 1; the TX selection changes the idle entry of the same transmitter. Reserve flags 7 (prepare) and 0 (fire) for this pair. The 50 MHz profile uses flag 0 alone. Clear the participating flags before first enabling the pair.

For standalone assembly of the 60 MHz raw receiver use `-D HUNT_DELAY=2 -D DATA_DELAY=1` on `eth_rx.pasm` or `eth_rx_fcs.pasm`. On `eth_trigger.pasm` also pass `-D GAP_DELAY=17 -D ARM_TX=0xe067` (SET FLAG 7), and assemble `60mhz/eth_tx.pasm` with `-D IDLE_ENTRY=1` for the matching transmitter.

| Setting or measurement | 50 MHz | 60 MHz |
|---|---:|---:|
| CLKDIV | 0 | 0 |
| Core clocks per bit / half-bit | 5 / 2.5 | 6 / 3 |
| Second-half write | falling edge (`late`) | rising edge |
| Raw RX WAIT re-arm after mid-bit edge | 3 clocks | 4 clocks |
| HUNT_DELAY / DATA_DELAY / TIMEOUT | 1 / 0 / 4 | 2 / 1 / 4 |
| Line RX BITINC / SAMPLE | 13107 / 0xC0 | 10923 / 0xC0 |
| 32-bit FCS on the wire (3.2 µs) | 160 clocks | 192 clocks |
| 112-bit trigger header on the wire (11.2 µs) | 560 clocks | 672 clocks |
| Trigger gap, 32 iterations | 32 × 15 = 480 clocks | 32 × 18 = 576 clocks |
| Ordinary TX interframe gap | host must space requests | firmware guards 576 clocks after release |
| TP_IDL high / normal link pulse high | 15 / 5 clocks | 18 / 6 clocks |
| Idle pulse divider / timeout | 11 / 65535 | 14 / 65535 |
| Pulse start-to-start, continuously idle | 786452 clocks, 15.72904 ms | 983064 clocks, 16.3844 ms |

**Transmit.** At 60 MHz, `mov pins, ~x side 1 [2]` holds the inverted bit for three clocks. An ordinary `mov pins, x`, `out` and `jmp` occupy the next three. Each bit takes 100 ns including FIFO word boundaries. In `eth_tx_fcs`, the first MOV takes two clocks and the branch or CRC feedback preparation takes the third. The last payload bit and all 32 complemented CRC bits follow the same cadence. The CRC preset, polynomial 0x04C11DB7, reflected wire order and residue 0xC704DD7B are independent of the clock.

PINCFG.DIFF drives inverse levels on the two legs. After the data, both TX variants drive TP_IDL positive for 300 ns (16 + 2 clocks), then release the pair. A pending second request waits through a 576-clock guard. From release to the next preamble the complete paths take 583 clocks with host FCS and 589 with on-chip FCS. Both exceed the 9.6 µs minimum. During continuous idle, pulse spacing in clocks is `(divider + 1) × (TIMEOUT + 2) + pulse_width + 3`. The target range is 8–24 ms. The accelerated tests use TIMEOUT 400 and divider 2 and observe 1,215 clocks between 100 ns pulses at 60 MHz.

**Receive.** In `eth_rx`, `eth_rx_fcs` and `eth_trigger`, WAIT first records the current level. Re-arming on clock four skips even a boundary quantized to clock four and catches a mid-bit edge on clock five, six or seven. Both SFD hunt branches, the data loop and the full-buffer drain re-arm at the same offset. TIMEOUT 4 gives the edge four more clocks to arrive. In `eth_rx_line` the hardware re-locks on Manchester mid-bit edges. BITINC is `round(65536 × 10 MHz / core_hz)`; SAMPLE 0xC0 is a phase (three quarters of a bit) at all clock rates. The three-instruction receive loop, CRC and good/bad status layout are shared.

## Measured tolerance (receive)

At 60 MHz the model sweep uses 17 start phases (0 through 16 ns), three period offsets (−100, 0 and +100 ppm) and bounded ±3 ns edge jitter. The shared model/RTL scenarios exercise raw RX at six combinations of phase and drift, and the line decoder at both drift extremes with good and damaged frames. Positive `EthSource.ppm` lengthens the bit period. The stimulus schedules absolute line edges independently of the core clock.

The historical **50 MHz** tolerance test (`sw/tests/test_eth.py`) sends frames from an independent
10 Mbit/s clock at every phase relative to PEMU's clock:

| Sender clock error | Edge jitter ±0-4 ns | ±6 ns | ±8 ns |
|--------------------|---------------------|-------|-------|
| 0 ppm | 100% | 100% | 60% |
| ±100 ppm (the standard's limit) | 100% | ~80% | ≤3% |
| ±2000 ppm | 100% | ~65% | 0% |

The ±4 ns column is part of CI. The limit comes from sampling at 50 MHz
(20 ns): over a short cable, jitter is a few nanoseconds.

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
engine reserves the transmitter with flag 7 at 60 MHz. TX finishes any link pulse, pulls the staged count and parks in a blocking wait for flag 0. The receiver counts 9.6 µs and raises flag 0 to launch. Ordinary host-driven TX uses the single-flag idle entry.

**At 60 MHz the aligned latency is 578 clocks (9.633333 µs)**, measured from the source's scheduled end of TP_IDL to the first driven preamble half-bit. The corresponding 50 MHz result is 485 clocks (9.70 µs). A final data transition and the end of TP_IDL are different reference points.

For an aligned 60 MHz sender, let the end of TP_IDL be clock zero. The final data midpoint is at −21 (three clocks of data and 18 of TP_IDL remain). The synchronized edge completes the drain WAIT at −18. The next WAIT arms at −14 and times out at −10. At −9 through −5 the engine reads and clears the CRC, compares, sets the reservation flag and loads X. The 576-clock loop starts at −4. The flag instruction executes at +572, then TX consumes the flag, jumps to the count instruction, shifts Y and loads the first bit. The first differential drive is observed at +578. Thus the timeout overlaps TP_IDL. An asynchronous sender's sampling phase changes the measured interval by up to one core clock (16.67 ns in these tests).

This count assumes a staged reply, an available TX engine and the test source's 300 ns TP_IDL. With a single fire flag, deliberately overlapping the flag with the NLP handler gave 578–588 clocks in the model. The reservation lets the current pulse finish hundreds of clocks before fire. The overlap regression schedules the frame from a previously observed link pulse, so it exercises the same collision window on the model and the SPI-driven RTL. A previous frame still occupying TX or a late DMA refill can delay the reply.

- Scenarios ([`sw/pemu/more/ethtrigger.py`](../sw/pemu/more/ethtrigger.py)):
  `eth_trigger` sends five frames. Three match, one is from another
  sender, and one has another EtherType; exactly the three are answered,
  each with the reply staged for it, at the same latency. In
  `eth_trigger_phase` the bit period is 100 ppm long and the start phase
  is 13 ns. The model and RTL both measured 578 clocks for all three
  aligned replies and 578.8726 and 578.2660 clocks for the two asynchronous
  replies. Fractional counts reference the external source's end of TP_IDL.
- Limits: the signature covers both MACs and EtherType and is 16 bits, so about 1 in 65,536 unrelated headers
  would match too. Use a stronger match if that matters. One reply is staged at a time,
  and the host re-arms it.

## Limits

- The board driver allocates 64 DMA words each way. Frames up to 124 bytes are received whole (longer ones are captured up to
  124 bytes and the rest skipped). Frames up to 117 bytes, FCS included, can
  be sent. A default ping (98 bytes plus FCS) fits both ways.
- Half duplex, no collision detection. On a point-to-point cable to a laptop
  this does not matter.
- The board driver computes FCS on the host. The alternative `eth_tx_fcs` and `eth_rx_fcs` paths generate and check it on chip. The wide-DMA receive test covers 1,518 bytes including FCS.
- Exact 50 ns halves require the matching core clock. The core oscillator contributes its full fractional frequency error to TX. For ±0.01% rate tolerance the 60 MHz range is 59.994–60.006 MHz. The board rating and RTL simulation establish neither the oscillator accuracy at the pins nor ASIC timing across PVT. See the [v5 layout measurements](v5-layout-notes.md).

## 66 MHz

The demo board's 66 MHz rating and the ASIC timing limit are separate. The project's [layout notes](v5-layout-notes.md#pin-and-fetch-timing-estimate-8-december-2026) estimate about 63 MHz at the slow corner. Establishing ASIC operation at 66 MHz requires extracted setup and hold timing.

The receive accumulator uses **BITINC 9930 (0x26CA), SAMPLE 0xC0**, an open-loop 10.000305 Mbit/s (+30.52 ppm). It resynchronizes on accepted edges. The line RX firmware is identical. Six-clock TX would send at 11 Mbit/s (+10%); seven clocks would send at 9.42857 Mbit/s (−5.71%).

For fractional TX, ideal transitions are spaced 3.3 core clocks apart. Rounding to whole clocks yields 45.455 or 60.606 ns halves and 90.909 or 106.061 ns bits. Even with the correct mean rate, an 8-bit interval can be 52 clocks (787.879 ns, −12.121 ns) and an 8.5-bit interval can be 57 clocks (863.636 ns, +13.636 ns). These exceed the **integrated MAU** zero-crossing windows of ±11 ns at 8 and 8.5 bit times. IEEE also gives a sufficient adjacent-edge test with ±5.5 ns for an integrated MAU. The ±3.5 ns figure applies to an external MAU with a jitterless input and the specified link model. [IEEE 802.3, Annex B.4.3.3, explaining Clause 14.3.1.2.3](https://www.my-wire.de/schnittstellenbeschreibung/ethernet.pdf#page=591)

With both clock edges and ideal 50% duty, the pad grid is 7.576 ns. Nearest-grid scheduling of 6.6 half-clocks per half-bit gives 45.455/53.030 ns halves, 98.485/106.061 ns bits and at most 3.030 ns absolute edge error over the five-position pattern. At 8 and 8.5 bit times the largest interval errors are 4.545 and 6.061 ns respectively. That ideal schedule fits the integrated-MAU long-interval windows. It needs a different sequencer with early/late writes on the required edges, including inverted halves, word boundaries and FCS. There is no 66 MHz TX image here. Actual compliance also requires the differential waveform and zero crossings at the specified loads and twisted-pair model. [IEEE 802.3, Annex B.4.3.3](https://www.my-wire.de/schnittstellenbeschreibung/ethernet.pdf#page=591)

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

The 60 MHz RTL suite drives the full chip over SPI. Cocotb rounds absolute half-clock edges to its 1 ps grid (three clocks take exactly 50 ns) and samples the pair after both edges. The monitor checks every half-bit against the 10 Mbit/s grid; a model/RTL loopback alone cannot establish the line rate. Historical gate-level and formal results use the 50 MHz profile.

```sh
PYTHONPATH=sw python -m pytest -q sw/tests/test_eth*.py sw/tests/test_scenarios_model.py -k eth
(cd test && make COCOTB_TEST_FILTER='_60mhz$')
(cd test && make COCOTB_TEST_FILTER=test_eth_clock_profile)
```

The clock-profile tests cover an already queued second frame on each TX path, an NLP coincident with the scheduled reply, and the line decoder at (−100 ppm, 1 and 12 ns) and (+100 ppm, 4 and 15 ns) at both 60 and 66 MHz. Each line-decoder case injects ±3 ns jitter, good and corrupt FCS, and checks the received bytes and status.

The model passed all 51 raw-receiver phase and period combinations. Across the full-chip cocotb runs, all 13 main 60 MHz scenarios and seven additional 60 MHz profile cases passed, including the 1,518-byte FCS check and the link-pulse overlap. All four 66 MHz receive cases also passed.

See the [other firmware and host clock conversions](clock-rates.md).
