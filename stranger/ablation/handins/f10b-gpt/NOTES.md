# ORDINAL-4 sender

**Claimed grade — pass.** Engine 0 runs `ordinal.pasm`, 320 assembled
instruction words out of 512, including two alignment NOPs and both words
of each far jump. Engines 1 and 2 are unused.

## Host and FIFO

Setup sets Q0–Q3 high before enabling their drivers. The host gives the
engine the data length and tag in the high and low bytes of one FIFO word,
then two raw data bytes per word, earlier byte first. An unused low byte
is zero. I treated the list length as message metadata because the engine
needs to distinguish an odd final byte from a pair ending in zero. The
length never goes on the wires. This costs 1 + ceil(len(data) / 2) writes,
at most 9. There is no host calculation of symbols, check or timing.

The first word includes the tag so the engine can start immediately. From
the header pull to the first data-word pull there are 658 clocks, then
880 clocks per pair. This leaves room for a status read and a write at
about 220 clocks each. The host uses `bench.send` for FIFO flow control.
The next header pull discards any padding. No finish routine is needed.
At the last write there can be at most one frame underway and four more
headers in the FIFO. Even five maximum frames at 9,320 clocks each including
the gap fit easily inside the 100,000-clock tail.

## Firmware and ablation

I would have used packet RAM and DMA to buffer a frame and a packet RAM
table for the symbol masks. Instead, the four-word FIFO streams packed
values and the lookup tables are instructions. After SOF all wires are
low. Each high nibble raises all four in order, and each low nibble lowers
them. `page` followed by `out pc, 4` selects one of 16 jumps on page 1 or
2. Pages 3 and 4 supply edges two and three. The common fourth edge is on
page 0. SOF and EOF use their own fixed orders.

The scalar MAC starts at 7 via multiplication by 1. For each payload
byte, X is its one-based index and Y is the last index. The ISR copies
the top OSR byte for MACC while both nibbles remain available to OUT.
The largest sum is 7 + 136 × 255 = 34,687, so ACC0 holds it all.
For high and low bytes H and L, 256H + L is congruent to 5H + L modulo
251. The latter is at most 930. Subtract 251 once and up to three more
times while nonnegative, then add 251 back. Every intermediate in this
reduction fits signed 16 bits. Y = 0 marks the resulting check byte and
routes the next return to EOF.

## Timing

CLKDIV 1 gives two clocks per tick. The tables use 18 ticks plus a
two-tick far jump, or one 20-tick SET, between edges. A dispatch takes
three ticks for PAGE, OUT PC and the selected JMP. All paths from a
group's last edge to the next first edge take 50 ticks.

| Path | Ticks including the last SET and excluding the next SET |
| --- | --- |
| SOF to tag | 32 + 10 + 5 + 3 |
| High to low nibble | 32 + 16 + 1 + 1 |
| Low to next payload byte | 18 + 2 + 22 + 5 + 3 |
| Low to check | 18 + 2 + 27 + 3 |
| Check to EOF | 18 + 1 + 31 |

SKIP preserves the tick of each cancelled addition. EOF to the next
queued SOF takes 22 + 1 + 24 × 30 + 7 = 750 ticks, or 30 µs.
A missing header can only lengthen idle.

## Verification

Run from the repository root with `PYTHONPATH=sw python3 -B stranger/f10b/check.py`.
The script runs the supplied transmit runner through the ablation checker
and decodes the trace from the reported setup clock to the reported end.
It masks to four pins, checks idle and single-bit changes, separates
frames at 400 clocks and checks the final silence. It checks exact
40/100/1,500-clock spacings, ranks each order by removing wires from a
sorted list, verifies group count, delimiters, data range and weighted
check, and compares decoded messages in order.

Four 16-message runs passed, plus an empty capture. They cover the worked
examples, every length, all 256 byte values, the largest sum and reduction
boundaries near 251, 502 and 753. The longest runner test took 243,448
clocks. Host and ablation checks passed. The first three batches also
passed together on the model with accesses stretched to 204, 220 and 260
clocks each. This checks FIFO timing under slower host traffic. I could
not run the independent judges or RTL here.

## Manual feedback and decisions

- In programming.md “Test bench”, the timing table gives 204 clocks per
  RTL access, while TASK.md estimates 220. I used the larger estimate for
  planning and tested both. The FIFO documentation explains overflows,
  but an example budgeting status reads as well as writes for a sustained
  stream would have helped.
- In isa.md §2.4, IN takes the low source bits even with IN_RIGHT. I
  initially shifted 0xFFFA right by eight and got 255 where I needed 250.
  The trace check exposed this. Copying the low byte to the top with
  `in isr, 8` before shifting in zeros fixes it.
- In programming.md “Syntax” there is no alignment directive. For the
  computed jumps in isa.md §3 “Program memory and pages”, I counted both
  words of LJMP and padded page 0 explicitly. A page-alignment assertion
  in the assembler would make these tables easier to maintain.
