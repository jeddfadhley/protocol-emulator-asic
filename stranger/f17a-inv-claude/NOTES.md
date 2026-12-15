# f17a (SEESAW) receiver: notes

## Claimed grade: pass

The firmware does all the receiving: it finds the edges, times each run,
classifies each cell, packs the bit pairs into bytes, finds the GAP and
checks CHECK. The host waits for the signal to end and reads the words from
packet RAM. It then splits them into messages at the status words and drops
the last byte of each message (the CHECK byte, already verified on chip).

## Programs

| file | engine | instructions |
|---|---|---|
| `seesaw_rx.pasm` | 0, CLKDIV 0 | 62 words (one 64-word page) |

No other engine is used.

## How it works

- **Timing.** One tick is one sample. `mov y, ~time` at the start of a LOW
  run and `mov y, y + time` after its rising edge give L. The same pair on X
  gives H at the fall. Both edges go through the same synchronizer, so the
  lengths are exact. Every path between edges has a fixed tick count, so
  each read of TIME sits at a known offset from its edge. A `set` + add puts
  the start of the next LOW back at the fall (`tail`). The firmware ends up
  comparing L − 9 with H − 9.
- **Classes.** These are the boundaries between the spec's ratio windows:
  `2H < L + 9` gives 0, otherwise `H < L` gives 1, otherwise `H < 2L − 9`
  gives 2, otherwise 3. Each is two `skip`s. I checked with integer
  arithmetic that every (L, H) the spec's step 4 accepts lands in its class
  when L, H ≥ 40. So all valid cells are classified correctly, not just those
  near nominal. Cells in no class are **not** reported as errors: each gets
  the nearest class.
- **GAP.** `wait 1 pin 0 timeout`, with TIMEOUT 984 counted from the same
  point after every fall. A LOW of 999 samples is a cell and a LOW of 1000
  is the GAP, exactly as in step 3. I tested both.
- **Bytes.** Each byte is pushed (autopush at 9) as a leading 0 and 8 data
  bits, so the word is the byte. The OSR count, two per cell with
  PULL_THRESH 8, marks the first cell of each byte. With OUT_RIGHT, OSR bit 0
  stays 1 while a byte is counted, so `in osr, 1` supplies the 1 bits.
- **CHECK.** CRC with polynomial 0x0100 is an 8-bit register in CRC[15:8].
  Each 1-bit `in` does c = rotl8(c) XOR bit. So one 0 bit then 8 data bits
  computes rotl8(c) XOR d. At the first cell of each byte, H := V saves c
  from before that byte. At the GAP, H holds c over the data bytes. The
  firmware then works out rotl8(c_n) XOR (V) through the CRC and compares it
  with c_n. That holds iff CHECK == c_n. Status word 0xFFFF means good;
  0xFFFE means a CHECK mismatch or cells that don't make whole bytes. On
  0xFFFE the host raises: the capture is invalid.
- **Transport.** RX DMA channel 0 (wide registers, never-ending count)
  moves every word into packet RAM. In `receive()` the host waits for
  `clocks + 4000` clocks and reads DMA0_ADDR once. It then sets RAM_ADDR
  (1 write) and reads the words: Σ(bytes + 2) reads. That's W + 1 − 2k
  reads and 1 write, well under 4W + 64 and W + 16. No PIN_IN reads and no
  pin register writes.

## How I checked it (stranger/f17a/gen.py, gen_edge.py, gen_bad.py, dbg.py)

I wrote a sender (`gen.py`) and a reference decoder that follows TASK.md's
"Receiver procedure" step by step. Every generated signal is first decoded
by it. CHECK reproduces TASK.md's examples (0x7A, 0x50). Messages: 8 to 16
per capture, 1 to 16 bytes each (1, 16 and random lengths), random bytes.
All of these ran through `stranger/kit/run_receive.py` (the judge's host
rule):

- **In tolerance, 31 captures, all exact, rules OK.** u drawn per cell from
  50 to 200 samples, plus the corners: u = 50 every cell, u = 200 every
  cell, and u alternating 50/200 from cell to cell. Edge jitter is ±2.5
  samples plus rounding (and one set with no jitter). GAPs of 1250, 1300
  and up to 6000 samples, HEADER 2u. Seed 0 holds `[18, 200]`, `[27]`,
  16×0 and 16×255.
- **`--slow 220`, 5 captures, all exact.** Random (two), fast, slow and mixed.
- **Past the sender tolerance (`gen_edge.py`), 11 captures, all exact.**
  Every cell's H/L sits on the exact edge of its window. Runs go from 40 to
  999 samples, with LOW runs up to 999. HEADER is 40 or 999. GAPs are
  exactly 1000 or 1001 samples, then the next HEADER is as short as 40.
  This covers the receiver procedure's whole acceptance range, not only the
  1–4 µs timing range.
- **Invalid captures (`gen_bad.py`).** A wrong CHECK and a 14-cell message
  are both reported by the firmware (0xFFFE), and the host raises.

## Not checked by the firmware (decided)

The firmware does not check these: HEADER and cell HIGH lengths (40..999),
cell LOW ≥ 40, "ratio in no class", a cell count of 8..68, LINE high at
sample 0, or "cut off". The judge only sends valid captures, so these never
happen there. I spent the 64-word page on exact timing and the CHECK test.
A cell outside every window gets the nearest class; a bad cell count other
than a non-multiple of 4 goes through.

## Hard, missing or unclear in the manual

- **There is no XOR or shift on X/Y** (isa.md §3). CHECK needs rotl8 and
  XOR. The way in is the CRC unit with polynomial 0x0100 (§2.3) and the
  `mov crc, crc swap` second register. The manual never says this; I had to
  work it out.
- **The page limit.** programming.md ("Syntax") says programs can be 512
  instructions. But a plain `jmp` cannot cross a 64-word page, so 65 words
  needed `ljmp`. I learned this from the assembler error. I squeezed the
  program into 62 words instead.
- **Timeout count** (isa.md §2.2). "Fires on evaluation TIMEOUT + 1" is
  exact, but where counting starts relative to an edge needs care. I first
  had the LOW wait starting 5 ticks earlier after a HEADER than after a
  cell. That made the GAP threshold 995 after a HEADER, and my edge test
  caught it. I then fixed the off-by-one (TIMEOUT 985 → 984) by testing
  1000 against 999.
- **Unsure 1.** TASK.md "Host" does not say whether `receive()` may just run
  idle clocks (`bench.run`) before reading. I decided it may: it is no host
  access. I assumed the RTL bench's `run(n)` counts chip clocks like the
  model's.
- **Unsure 2.** On an invalid capture I raise rather than return a partial
  list. TASK.md says any error invalidates the whole capture, and the judge
  only sends valid ones.
- **Unsure 3.** The time between the GAP trap and the firmware being ready
  for the next HEADER is about 40 clocks. That passes with a 1000-sample
  GAP and a 40-sample HEADER. Senders keep GAP ≥ 1250, so this is margin.
