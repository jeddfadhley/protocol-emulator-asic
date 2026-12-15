# Examiner notes: lpc (receive round)

Sources (from memory; no network): Intel *Low Pin Count (LPC) Interface Specification*
rev 1.1 (Aug 2002): §2 signal list (LAD[3:0] with pull-ups, LFRAME#, LCLK), §4.2.1 cycle
fields (START, CYCTYPE+DIR, ADDR, TAR, SYNC, DATA), §5.1 memory and §5.2 I/O cycle field
order. LPC takes its electrical/clock timing from *PCI Local Bus Specification* rev 2.2 §4.2.3
(3.3 V clock spec: Tcyc >= 30 ns, Thigh/Tlow >= 11 ns, clock may change frequency at any
time and may stop only low; signal timing Tval 2..11 ns, Tsu 7 ns, Th 0 ns). Some subsection
numbers inside §4.2.1 I could not check without the document, so TASK.md cites only §4.2.1.

## What the decoder can read (why the signal looks the way it does)

I read decoder/lpc/pd.py closely. It cannot follow every legal LPC signal, and two of its
quirks decide the signal's shape:

1. **It treats every edge while LCLK is high as another rising edge.** `oldlclk` is never
   updated on a rising edge, so after the first low it stays 0 and any wait() return with
   lclk = 1 is a step. A LAD change while LCLK is high therefore inserts a bogus clock.
   => LAD changes only while LCLK is low.
2. **START is off by one.** In IDLE it sees LFRAME# low and moves to GET START without
   reading LAD; the START annotation (and the transition) uses LAD at the edge where
   LFRAME# is seen high again. Sampled correctly (all lines show the previous clock's
   value at the rising edge), that LAD is CYCTYPE and every later field shifts by a
   nibble; on odd nibbles the decoder raises (negative shift).
   => LFRAME# changes while LCLK is **high** (1 sample after the rise at the earliest).
   Quirk 1 then gives one extra step at the LFRAME# change, where LFRAME# already shows
   its new value and LAD still the old one. That realigns the decoder exactly: START is
   read on 0000, CYCTYPE, ADDR, TAR, SYNC, DATA and TAR all land on the right nibble.
   I checked this beyond the selftest: cycle-type, sync and data texts all match and there
   is no warning annotation at any corner (scratch check, since deleted).

Both rules are legal for the sender: PCI only requires a value driven for clock j to change
after rising edge j (hold >= 0) and to be stable >= 7 ns before rising edge j+1. Different
output delays for LFRAME# (host only) and LAD (shared, also driven by the peripheral) are
normal. The real sampling point (the rising edge) always sees the right value: LAD stable
>= 1 sample before and >= 2 samples after; LFRAME# >= 1 sample before and >= 1 after.

## Settings

- **Cycles:** only I/O read and memory read (one byte). The decoder parses every cycle in
  read order (ADDR, TAR, SYNC, DATA, TAR); write cycles (DATA before TAR) produce warning
  annotations, DMA has no ADDR (decoder raises), firmware-memory and bus-master cycles are
  not decoded. Reads are also the cycles where a monitor sees both sides of the bus.
- **Reply:** the bus monitor sees the normal reply: SYNC = 0000 (ready) on the first SYNC
  clock and the data byte. No wait states (0101/0110): the decoder reads exactly one SYNC
  nibble, so long/short waits would misalign it. Said in TASK.md.
- **START:** 0000 (cycle for a target), LFRAME# held 1 or 2 clocks (spec lets the host hold
  it longer; peripheral uses the last START). The decoder adds one START text per extra
  clock; not the judged class.
- **Annotation class `addr`:** carries 16 or 32 bits per message (data carries 8; cycle
  type is implied by the address width shown, 4 or 8 hex digits).
- **Pins:** LAD[0..3] on ui_in[0..3] (bits 16-19, contiguous nibble), LCLK on ui_in[7]
  (bit 23), LFRAME# on uio[0] (bit 0). Idle: LCLK low (stopped), LFRAME# high, LAD 1111.

## Messages

12 per test, `{"cycle", "addr", "data"}`; both cycle kinds always present. Addresses drawn
from: 0, all-ones, well-known LPC addresses (0x80, 0x2E, 0x4E, 0x60, 0x3F8; 0xFFFFFFF0,
0xFFBC0000, 0xFF000000, 0x000F0000), walking one, walking zero, uniform. Data from 0x00,
0xFF, 0x5A, 0xA5 or uniform. Payload bits = 3 (CYCTYPE+DIR meaningful bits) + 16/32 + 8.

## Clock and timing

Chip clock 50 MHz (signals are ~2,200-3,700 clocks; no reason to lower it).

Real LPC hosts run LCLK at the PCI 33.33 MHz. At 50 MHz sampling that is 1.5 samples per
cycle with 11-19 ns phases: it cannot be represented (phases vanish). PCI 2.2 §4.2.3.1 lets
the clock run at any lower frequency and change at any time (LPC parts and LPC flash
programmers do run slow clocks), so I lowered it. Decision: the shortest cycle in which the
rules above fit with margin on both sides: high >= 2 samples (rise + an LFRAME# change while
high) and low >= 2 samples (LAD change + >= 1 sample setup with one sample of play), i.e.
80 ns (12.5 MHz); the longest is twice that, 160 ns (6.25 MHz), nominal 120 ns = 33.33/4 MHz.
This is tighter than the spec (which allows anything >= 30 ns and stops), unavoidable at
this sample rate and stated in TASK.md.

Per LCLK cycle, independently (whole samples):

| parameter | range | basis | fast | slow |
|---|---|---|---|---|
| LCLK high | 2..4 (40-80 ns) | PCI Thigh >= 11 ns, any freq <= 33 MHz | 2 | 4 |
| LCLK low | 2..4 (40-80 ns) | PCI Tlow >= 11 ns | 2 | 4 |
| LFRAME# change after rise | 1..high-1 | Tval >= 2 ns (rounded up to 1 sample), hold 0 | 1 | high-1 |
| LAD change after fall | 0..low-1 | stable >= 7 ns before next rise (1 sample) | 0 | low-1 |
| LFRAME# START length | 1..2 clocks | LPC §4.2.1 START | 1 | 2 |
| idle clocks between cycles | 0..6 | no minimum in spec; small real-host gaps | 0 | 6 |
| idle clocks before first / after last | 2..6 | clock started/stopped (CLKRUN#-style, stops low) | 2 | 6 |

Corners: **fast** = every parameter at its short/early end; **slow** = every parameter at
its long/late end (also the minimum-setup case for LAD). Random timing draws each per cycle.
Spec Tval max (11 ns) is shorter than one sample, so the "late" LAD change in the low phase
is wider than a 33 MHz device would show; at our slower clock only setup/hold matter to the
receiver, and the sheet gives them exactly.

## Unsure

- Exact §4.2.1.x subsection numbers and the PCI table numbers (cited from memory).
- Whether to allow write cycles: excluded only because the decoder cannot prove them.
- The LCLK range is my decision (see above); the spec's own range cannot be sampled.
