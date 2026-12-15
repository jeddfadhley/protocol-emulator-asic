# f11b — SKEW-PAIR sender: notes

## Claimed grade: **pass**

The firmware produces every part of the protocol: the announce, the unit
(U = 100 samples, S = 1200), the 3-bit cells (lead wire and lag), the 4-bit N
field, the CRC-8 (on the engine's CRC unit), zero padding up to an even K,
the end of the message, and the ≥ 1000-sample gap between messages.
The host computes nothing. It writes the message's values as given, one per
packet-RAM word: [N, d0, d1, …], where N is the length of the list. Then it
starts DMA channel 0, which feeds them to engine 0's TX FIFO. That is
1 (RAM_ADDR) + N + 1 (values) + 1 (DMA0) = **N + 3 writes**, against a limit of
N + 4. The rest of what the host does is reads: it polls event flag 0, the
firmware's "ready" flag, so it knows when it may load the next message.
There are no pin-register, PINMAP or PINCFG writes in send() or finish().

## Files

- `handin.py`: setup / send / finish.
- `skewpair.pasm`: the firmware for engine 0, **generated** by `gen.py`.
  gen.py lays the code out in pages and computes the padding delays. The
  .pasm is what handin.py loads; gen.py is not needed at run time.
- `check.py`: a strict decoder I wrote from TASK.md only. `fuzz.py`: random
  test runs through `stranger/kit/run_tx.py`.

## Instruction count

There is one program, `skewpair.pasm`, on engine 0 at CLKDIV 0. It has **141
instructions**, which the page padding makes 178 words in memory:
- page 0: idle / header / announce / inter-message gap, 32 words
- page 1: even-cell copy (with the end-of-message test), 59 words
- page 2: odd-cell copy, 50 words
- the rest of pages 0 and 1 is `nop` padding, never executed. It is
  there so that each cell copy sits inside one page (jumps stay in their
  page). Cell copies pass control to each other with `ljmp`.

## How it works (short)

- **Configuration:** OUT_RIGHT, PULL_THRESH = 8, CRC_OUT,
  CRCPOLY = 0x3100 (0x31 left-justified). The firmware itself loads
  CRC = 0xFF00 at the start of every message.
- **Getting each value into the shift register:** each value is pulled
  (from bits 7..0 of the word), bit-reversed (`mov osr, ::osr`), shifted
  down 8 places, then `mov osr, osr` resets the count. So every source gives
  exactly 8 "counted" bits, sent MSB first and fed to the CRC by
  `out null, 1`.
- **N field:** N's top nibble is fed to the CRC only, so the stream carries
  its 4 low bits but the CRC covers the full byte N.
- **Refill:** when the 8 bits run out, the next value comes from the TX FIFO
  if one is there. Otherwise the CRC is loaded once (`mov osr, ::crc`, flag
  1). After that, zeros follow. All three refill paths take the same 9 ticks.
- **Cells:** each cell fetches its 3 bits into ISR (v = 4w + L−1). The
  lead is chosen with `skip x<y` (3 < v) and an immediate `set pins`.
  L−1 = `in y, 2`, delayed in 100-tick loop units. The lag is a constant
  `set pins` (0 or 3: there is an even-cell copy and an odd-cell copy). The
  rest of the 6U is ~v & 3 units.
- **End of message:** before each even cell, the firmware tests "flag 1 set
  and OSR used up", that is, "the CRC is out". If so, it ends the message.
  That gives K = 2·ceil((12+8N)/6), which is the spec's K.
- **Timing:** every path is constant-time, counted in ticks. Edges are
  exactly on the 100-sample grid.

## How I checked the waveform against TASK.md

1. I wrote `check.py`, a strict decoder taken from the TASK.md text. It
   applies every rule in "Errors": sample 0 is idle; edges are ordered by
   time, A first on ties; the announce order is A↓ B↓ A↑ B↑; S is in
   570..1870; each interval is checked with |48d − 4kS| ≤ S. It checks the
   lead-to-lead time (6 units), that the lag is on the other wire and 1..4
   units after the lead, K, that the padding is zero, the CRC-8 (my
   implementation gives 0xF7 for "123456789" and 0x1E for the worked
   example), the ≥ 1000-sample gap, and that every edge belongs to a
   message. It also reports how far each edge is from the ideal grid.
2. The worked example `{"data": [167]}` gives exactly TASK.md's edge list:
   0 A, 400 B, 800 A, 1200 B, 1800 A, 1900 B | 2400 B, 2700 A | …
   | 6000 A, 6100 B. The script compared all 20 edges.
3. `fuzz.py 25`: 25 runs of 8 to 16 messages each, 237 messages in all. Every
   length 0..15 is covered, with values drawn from 0, 255 and random. Each
   run goes through `run_tx.py`, the same runner and host-word rule as the
   judge. All messages decoded and matched; the worst edge was 0.00 samples
   off the grid. The host rule was OK throughout. The smallest gap between
   messages was 1241 samples. The longest run was about 400 k clocks
   (limit 16 M).

## What was hard, missing or unclear in the manual; decisions

- **No subroutines, and jumps stay in their 64-word page** (isa.md,
  "Program memory and pages"). A constant-time bit fetcher is 20 words,
  and I needed parity-specific cell copies, so I had to plan the page layout
  and pad with nops. The assembler has no `.org`/`.align`, so a generator
  script computes the padding.
- **CRC_OUT and the destination** (isa.md 2.3) says "every completed
  `OUT dst, 1` feeds its bit". It is not explicit that `out null, 1` counts,
  or that `out null, 8` does not feed. I confirmed both in `sw/pemu/model.py`
  (it feeds only when n == 1, for any destination).
- **`mov osr, osr` resets the OSR count to 0.** This follows from the MOV
  destination table ("7 OSR (count = 0)"). I rely on it to make each byte 8
  counted bits; the manual does not mention it as a technique.
- **`skip` chains:** "a cancelled skip cancels nothing", so two conditions
  can't be ANDed with two skips in a row. I used a balanced skip+jmp diamond
  instead (the end-of-message test).
- **My own bug, found by the checker:** my first end test read a flag set
  while fetching the *next* cell's 3 bits. Padding bits in b1/b0 then ended
  the message one pair early. The fix was to test before the fetch.
- **Decision: U = 100 samples** (the nominal middle of 50..150), so the
  rate error is 0. **Gap:** the firmware itself waits about 1000+ ticks after
  each message before it raises "ready", so the gap does not depend on host
  speed. On the RTL, where host access is slower, gaps only get longer, and
  the firmware's timing does not depend on host traffic.
- **Decision: host data format.** The host writes each value as given, one
  per word, with N first. I take N (the list length) to be a message value,
  as the spec's "N, the number of integers" suggests. The firmware does the
  4-bit truncation and the bit order itself.
- **Not verified here:** the RTL rerun over SPI. I rely on the manual's
  statement that the model matches the RTL clock for clock. The only host
  timing the firmware depends on is that DMA delivers each value before it
  is needed: values sit in RAM before DMA starts, and refills are hundreds
  of clocks apart.
