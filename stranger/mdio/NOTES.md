# MDIO on PEMU — notes

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py mdio`):

    mdio: PASS  (38337 clocks, decoder mdio)

I also ran 40 other rng seeds through the same judge with a scratch script
(`.tmp/multi.py`, which only replaces the beacon). All 40 passed. The second
judge did not run: `judge.py --export` works, but `sigrok-cli` is not
installed in this sandbox, so `pemu.sigrok_cli compare` stopped with
FileNotFoundError. The stand-in judge runs the same unmodified `pd.py`.

## Firmware

`mdio_master.pasm` has **15 instructions** and runs on engine 0 at CLKDIV 3.
That gives 6 ticks = 24 clocks per bit, so MDC runs at 2.08 MHz (802.3 allows
up to 2.5 MHz) and each half of the MDC period is 240 ns.

- MDC is pin 0 (uio[0]). It is driven by side-set, and the host enables its
  output.
- MDIO is pin 1 (uio[1]). It is open drain: PIN_OUT stays 0, and the program
  drives `pindirs` (released = 1 through the pull-up). The PHY can then drive
  the line during read turnarounds.
- Each frame is two TX words: [ST OP PHYAD REGAD TA] and [DATA]. The firmware
  sends a 32-bit preamble of 1s and then the 32 frame bits MSB first. It
  inverts each word with `mov osr, ~osr`, so 1 = release and the host passes
  the natural bit values.
- MDIO changes while MDC is low. Every bit is sampled at the MDC rising edge
  and autopushed, giving two RX words per frame; for reads the second word is
  the PHY's data.
- For reads, the host sends TA and DATA as all 1s, so the controller simply
  releases the line.

## What the host does besides feeding data

Nothing protocol-related. It sets the pin directions (MDC driven low, MDIO
released) and builds the two 16-bit header/data words per frame from rng's
fields. After each frame it reads back the two sampled words and checks them:
the header echo, and for reads the value the PHY returned.

## The other side (stimulus in attempt.py)

`Phy` is a GPIO device model of a PHY's management interface:

- clause 22 registers;
- clause 45 MMDs, each with its own address register and post-read increment;
- it answers reads by pulling MDIO low just after MDC rising edges (TA2 = 0,
  then 16 data bits) and releases the line after the last bit.

The scenario mixes these frame types, all generated from rng:

- clause 22 writes;
- clause 22 reads, some of them reading back earlier writes;
- clause 45 sequences: an ADDRESS frame, then 1–3 WRITE / READ / READ-INC
  frames.

Registers that are read before anything writes them get a random "reset
value" from rng, preloaded into the PHY. The expected texts are the decoder's
`decode` class, for example `WRITE: 1234 PHYAD: 05 REGAD: 17` and
`ADDR: 0100 READ:  BEEF PRTAD: 03 DEVAD: 01`. Clause 45 address frames
produce no `decode` text, so none is expected for them.

## Hard, missing or unclear in the manual

- programming.md "Syntax" says nothing about how `.wrap` interacts with code
  placed after it. I put a label after `.wrap` and reach it only by `jmp`.
  This worked as I expected: the wrap only applies when PC == WRAP_TOP
  (isa.md 2.1).
- isa.md section 1 and the "Open-drain" tip cover open drain with `pindirs`
  well. It was not obvious that a GPIO pin with OE = 0 shows as 1 in the
  trace (periph.resolve: the pull-up). I relied on this for MDIO's idle and
  released levels, and for MDC before the host enables it (it reads 1 for a
  few clocks before the host drives it low; there is no rising edge, so the
  decoder ignores it).
- Choice I wasn't sure about: I drive MDIO open drain instead of
  push-pull-with-tristate as real STAs do. On the wire this gives the same
  levels with a pull-up, and it keeps turnaround handling trivial (released =
  high-Z).
- Choice I wasn't sure about: the PHY model drives a read's data just after
  the rising edge, with a 1-clock delay. The controller samples at the rising
  edge, where the 2-flop input synchronizer (isa.md section 1) means it still
  sees the previous, stable bit. It reads the correct bit because data is
  held for ≥ 12 clocks before each rising edge.
- Not covered: the real sigrok-cli comparison (not installed here).
