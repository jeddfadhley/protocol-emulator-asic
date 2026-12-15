# x00a: TRIRUN sender, notes

## Claimed grade: **pass**

The firmware does all of the protocol: SYNC, cutting the bytes into octal
digits (MSB first, across byte boundaries, with the zero padding bits), the
trits as run lengths, the checks C1/C2 (computed on the chip from the data
digits), END, and the ≥1000-sample gap between frames. For each message the
host only puts the bytes in the packet RAM and starts DMA channel 0. That is
n + 2 writes: RAM_ADDR, one word per byte, then DMA0 (the limit is n + 4).
The host also reads PC0 (reads are not counted) so that it only writes the
RAM while the engine is idle.

One choice about how the data is laid out: each byte goes in its own RAM
word, in bits 15..8 (`b << 8`). This only places the value in a word. It
adds no bits, timing or checks. The firmware takes the bits from bit 15
down with PULL_THRESH 8.

## Programs and size

`trirun_tx.pasm`, engine 0, CLKDIV 0 (1 tick = 1 clock = 1 sample):

- 113 words over two pages (origin 0).
- 90 of those words are instructions: 18 one-word jump-table entries, 3
  two-word `ljmp`s and 66 other instructions.
- The other 23 words are filler `nop`s that never run. They are there only
  so that the jump tables land at fixed addresses.

Only one engine is used.

How it works:

- **Registers.** X = 8 + current symbol (END is 16). S and T are held as
  running sums in the CRC register's two halves (V and H, swapped with
  `mov crc, crc swap`; the CRC unit itself is never stepped). Only their
  sums mod 8 are used.
- **Symbol work in a fixed time.** All of a symbol's work takes exactly 39
  ticks at the start of its low run, whichever path it takes: next digit,
  load C1/C2, END, or go idle. The paths are padded to equal length with
  `skip` and delays.
- **Getting bits.** Each bit is `skip !txdata` + `pull ifempty noblock` +
  `out y,1` + `in y,1`. Once the OSR is used up and the FIFO is empty,
  `out` gives zeros, and those zeros are the padding.
- **End of data.** When the data runs out (OSR empty and no FIFO word), the
  firmware builds `C1<<13 | C2<<10` in the OSR and reads it as two more
  digits. Flag 0 records this. On the next "no data" check it sends END
  (flag 1). After END it goes to the gap.
- **Run lengths.** The low trit comes from a jump table (`mov pc, x`) into
  "sleds" of `nop [24]`. The high trit comes from a second table at word
  `63 - X` (`mov pc, ~x`, so no add is needed). Every run is 50 + 25·trit
  ticks exactly; SYNC is 200 and the gap is ≥ 1035.

## How I checked the waveform

- **Worked example.** `stranger/kit/run_tx.py x00a` with `[165, 60]`. Every
  edge in the trace sits at the TASK.md example's offset from the SYNC rise
  (200, 275, 375, …, 1450).
- **Own decoder.** `check.py` is a strict decoder I wrote from TASK.md's
  "Errors" procedure: windows, SYNC, END, gap, m list, C1/C2, padding. It
  decodes the run_tx.py trace from the clock setup() returned. It also
  requires every run in a frame to be exactly nominal (50/75/100, SYNC
  200, gap ≥1000).
- **Test sets.** Lengths 1..16, all-0/all-255/edge bytes, and many random
  sets of 8–16 messages with 1–16 bytes. All decode exactly, with exact
  nominal runs; the shortest gap is 1054.
- **Host rule.** run_tx.py reports "host rule: OK" every time.
- **Decoder catches errors.** Changing one run's length in a trace makes the
  decoder report a check mismatch or a timing error.

Nominal-exact runs leave the full ±10 samples (±5 % scale and ±2 edge
displacement) inside every window.

## Manual: what was hard, missing or unclear

- **isa.md "Instruction encoding" / "Program memory and pages".** There is
  no `.org` directive (programming.md "Syntax"). Placing jump tables at
  fixed words took filler `nop`s.
- **Restart starts at PC 0.** isa.md "Restart" says it resets the PC, which
  implies 0 relative to ORIGIN. So word 0 cannot also be a table entry. I
  biased the table index (X = 8 + d) to get around this.
- **`mov pc, ~x`.** It is not stated explicitly that the `~`/`::` ops apply
  with destination PC. I relied on "Ops: 1 invert" applying to any
  destination, and the model agrees.
- **OSR "empty" with a threshold below 16.** isa.md 2.4 describes `out`
  from an empty OSR only at count 16. I relied on the OSR, after 8 shifts
  of a `b<<8` word, holding zeros: the shift fills with zeros. The model
  agrees.
- **Host side, model vs RTL.** The difference between ModelBench (3 clocks
  per read) and the SPI RTL bench (~220 clocks per access) is not in the
  manual. That gap caused my first bug: the next `send()` saw PC0 still at
  the idle `pull` before the DMA word had landed, so two messages merged.
  I fixed it by having `send()` wait, with reads only, until the PC leaves
  the idle pull.
- **Assumption about DMA (isa.md 3a).** The firmware treats "OSR empty and
  TX FIFO empty" as the end of the message. This holds because DMA refills
  the FIFO within a few clocks, while the engine reads a new byte at most
  every ~260 clocks, and the host does not touch the packet RAM during a
  frame. isa.md 3a states no DMA throughput bound under contention, but
  there is no contention here.

## Decisions I am unsure of

- The `b << 8` data layout (above) counts as giving values only.
- Not tested on the RTL (not available here). The design does not depend on
  host timing within a frame: all data is in the FIFO/RAM before SYNC, and
  there are no IMEM writes after setup.
