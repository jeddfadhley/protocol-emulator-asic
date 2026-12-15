# Examiner notes: mdio

Spec relied on (from memory, no network): IEEE Std 802.3-2022, Clause 22 —
22.2.2.13 (MDC), 22.2.2.14 (MDIO), 22.2.4.5 and Table 22-10 (management frame
format; 22.2.4.5.1 IDLE, .2 PRE, .3 ST, .4 OP, .5 PHYAD, .6 REGAD, .7 TA,
.8 DATA), 22.3.4 (MDIO timing relationship to MDC, Figures 22-17/22-18).
Clause numbers are as I remember them from 802.3-2018/2022; the URL
(standards.ieee.org/ieee/802.3/10422/) is my best recollection of the
802.3-2022 page.

## Choices

- **Clause 22 only.** It is the original and by far most common MDIO frame
  (every 10/100/1000 PHY); Clause 45 (ST = 00, address frames, 1.2 V
  signalling in 45.4) is a different device class. The decoder handles
  both; mixing them would be a test of two protocols.
- **Reads and writes.** OP is a real field; a read is half the protocol and
  the part transmitters get wrong (turnaround, releasing MDIO). Reads need
  the PHY, so `peers()` attaches `PhyBus`: 32 PHYs (all addresses, so any
  PHYAD answers; an absent PHY would leave TA bit 2 at 1, which the decoder
  flags), plain register file, reset values from `phy_reset_value()`.
  The PHY drives 200 ns (10 clocks) after the rising MDC edge, inside the
  spec's 0..300 ns, and needs the full 32-bit preamble (no preamble
  suppression; supporting it is optional for a PHY, 22.2.4.5.2).
  `synth()` runs the same PhyBus over the STA waveform (one clock latency:
  its pull applies from the next clock), so synth and judge agree. I could
  not run it on the real bench here; if the bench applies the pull on the
  same clock, the PHY timing shifts by 20 ns (still within spec and far
  from the next rising edge at >= 400 ns).
- **Annotation class `decode`**: one text per frame carrying op, data,
  PHYAD and REGAD — the most content. For reads the data is the PHY's,
  which `expected()` computes by replaying the messages through the same
  register model.
- **Clock 50 MHz.** A frame is 64 MDC cycles = 25.6 us = 1280 clocks.
- **MDC 2.5 MHz** is the standard's maximum and what most MACs use. The
  judge only checks the spec minima (high/low 160 ns, period 400 ns), so a
  slower MDC also passes; the spec has no maximum period (MDC is aperiodic).
- **MAX_CLOCKS 1,000,000**: 14 frames at even 1 MHz MDC are ~45k clocks;
  host traffic (setup plus <= 8 words per message over SPI) adds well under
  200k. Stated in TASK.md so the programmer knows. TAIL_CLOCKS 2000: the
  decoder emits the text on the last rising edge of the frame.
- **Messages** (14): write 31/31 = 0x0000 then read it; write 0/0 = 0xFFFF
  then read it; 0xAAAA/0x5555 write; 0x8001/0x7FFE write to PHY/REG 1 or
  16; back-to-back reads of 0/31 and 31/0; read of an unwritten register;
  two back-to-back writes and a read-back; random fill. Frames are
  fixed-length in Clause 22, so "varied lengths" does not apply.
- **Payload bits**: 1 (read/write: the information, though OP is 2 wire
  bits) + 5 + 5 (+16 data). Budget: write 8 words, read 6.

## Limits (limits())

1. MDC high >= 160 ns, low >= 160 ns, period >= 400 ns (22.2.2.13, 22.3.4).
2. STA MDIO setup >= 10 ns / hold >= 10 ns around rising MDC (22.3.4,
   Fig. 22-17). With 20 ns samples this is exactly "no MDIO change on the
   clock MDC rises" (0 ns fails; 20 ns meets 10 ns). Applied to every MDIO
   change; the PHY's changes are 200 ns after an edge and so never hit it
   for a legal MDC.
3. Read frames: first TA bit must read 1, i.e. nobody drives it (22.2.4.5.7).
   The decoder does not check TA bit 1 for reads.
Not checked by limits because the decoder does: 32-bit preamble (SHORT
PREAMBLE error), TA of writes, TA bit 2 of reads, OP validity. No minimum
IDLE time exists in Clause 22.

Unsure: whether STA push-pull drive-high fighting a PHY pull-low would be
visible on this bench; the trace only shows the wire, so "must stay
released during read data" is enforced only through the decoded data.

## Broken waveforms

- `mdc_5mhz`: MDC 100 ns high/low (limits; also garbles reads).
- `preamble_31`: off-by-one preamble (decoder short-preamble error; PHY ignores frame).
- `lsb_first`: fields LSB first (texts differ).
- `data_on_clock_edge`: MDIO changes on the MDC rising clock (setup/hold limit).
- `ta_driven_on_read`: STA drives 0 in read TA bit 1 (TA limit).
