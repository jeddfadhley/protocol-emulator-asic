# ORDINAL-4 transmit

**Claimed grade — pass** for tags 0 through 255 and data lengths 0 through 15.
`ordinal.pasm` assembles to **192 instruction words** on engine 0, including
both words of the long jump. Pages 0, 1 and 2 each use 64 words.

## Host and firmware

I treated the data length as message metadata. The host writes that length
and the tag followed by the data, two unmodified bytes per RAM word, first
byte in the upper half. The unused low half of an odd-length payload is
zero and the firmware ignores it. For n payload bytes including the tag,
this costs 3 + ceil(n/2) writes including RAM_ADDR, length and DMA0.
The host never calculates a symbol, a wire interval or a check.

The whole record is in RAM before TX DMA starts. The host polls COUNT
before reusing RAM. Transfers can queue behind the previous message in
the four-word FIFO. Firmware alone decides when to start each message.
No finish hook is needed. When the final DMA reads have completed, at
most four words are pending in or headed to the FIFO. Even a frame in
progress and two more complete frames take less than 30,000 clocks
including their gaps, well within the 100,000-clock tail.

Page 0 sends SOF, feeds payload bytes to the MAC with weights starting
at 1, sends the check and emits EOF. The CRC halves save the length and
the spare byte. Flag 0 marks the check byte. A nibble V jumps to word 3V
on page 1 for rising edges or page 2 for falling edges. Each entry writes
two levels and jumps according to the last wire. The third level leaves
only that wire unchanged. The fourth level is common to the page.

For S = 7 + sum(i times byte i), the maximum is 34687. The firmware takes
the high word of 261 times S as its quotient estimate. Since 261 times 251
is 65536 minus 25, the real quotient before rounding is underestimated by
at most 34687 times 25 / (251 times 65536), less than 1. Subtracting 251
times the estimate leaves a value in 0..501. One conditional subtraction
finishes the reduction. All three MAC operations used during transmission
(MULA, MUL, MACC) are scalar and need no RAM access.

## Timing

CLKDIV 1 gives two clocks per tick. A 20-tick instruction or 19 ticks and
a jump put the edges inside each group exactly 40 clocks apart. The paths
from the fourth edge to the next first edge each take 50 ticks.

| Transition | Ticks, including the fourth edge instruction |
|---|---|
| SOF to tag | 32 + 2 + 9 + 7 |
| High to low nibble | 22 + 22 + 6 |
| Low nibble to another payload byte | 15 + 4 + 15 + 9 + 7 |
| Low nibble to check | 15 + 4 + 24 + 7 |
| Check to EOF | 15 + 3 + 32 |

From the last EOF edge to a queued SOF the firmware takes
1 + 1 + 13 + (29 × 25) + 10 = 750 ticks, or 30 microseconds.
An empty FIFO at the initial pull extends idle. I aimed for the nominal
sender gap even though TASK.md gives the receiver only a minimum.

## Verification

Run `python3 stranger/f10b/check.py` from the repository root. It invokes
`stranger/kit/run_tx.py` with the default tail and reads the change trace.
It recovers the initial low four bits at setup return, checks single-wire
edges, splits at 400 clocks, checks group sizes and permutations, and
ranks each permutation using 6a + 2b + c. It verifies both delimiters,
reconstructs bytes, recomputes the check with ordinary modulo, compares
the entire message list and checks final idle and cutoff.

All 78 messages across five runs passed, covering the examples, every
length, every byte value, sums 32767 and 32768, repeated shortest frames
and repeated maximum sums. All host budgets passed. Exact spacings were
40, 100 and 1500 clocks. The longest run took 242882 clocks including the
tail. The worked example took 1660 clocks from first to last edge and
carried check 0xA1.

I also ran the same trace check on all 256 tags with empty data in one
stress run and separately checked the reduction arithmetic for every S
from 7 to 34687. For a slow-host test I delayed ModelBench accesses to
220 clocks, then repeated with RAM bursts at 136 clocks per word plus
transaction overhead. Both ten-message tests included shortest-to-longest
transitions and kept the same exact spacings. These were model tests.
I had no RTL run or judge decoders.

## Manual observations and decisions

- ISA sections 8.2 and 8.3 give busy times in clocks while section 2.1
  counts instruction delays in ticks. I used a one-tick delay on each
  MUL immediately followed by MGET. The easy detail to miss was operand
  extension. An initial all-255 test exposed signed interpretation of S.
  The firmware now sets UA for S and keeps B signed for the -251 factor.
- ISA section 3, “Program memory and pages”, explains computed jumps.
  The assembler syntax in Programming Chronium has no page alignment
  directive listed. Balancing both code size and timing was the hardest
  part. I used full pages and checked both table label offsets at setup.
- ISA section 3a distinguishes a DMA read from FIFO arrival one clock
  later. I interpreted COUNT zero as safe for RAM reuse because the last
  read has already issued. It does not indicate transmission completion.
  Packing byte pairs also keeps the next record ready on a slow host.
