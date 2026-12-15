# Oregon Scientific v3.0 OOK transmitter on Chronium: notes

## Claimed grade

**pass.** The firmware does all of the protocol: the 24-bit preamble, the
sync nibble, sending every nibble LSB first, the Manchester bit timing, the
8-bit nibble sum (sent low nibble first), the line going low after the last
cell and the gap between messages.

The host only packs the message's fields into 16-bit words:

| word | contents |
|------|----------|
| 0 | `len(data)` (n, 1..12) |
| 1 | `id` |
| 2 | `channel << 12 | rolling << 4 | flags` (field order unchanged) |
| 3.. | data nibbles, four per word, first nibble in bits 15..12, the last word zero-padded |

That is 3 + ceil(n/4) writes per message (4 to 6). The limit is
ceil((32 + 4n)/8) + 4, which is 9 to 15. `finish()` makes no writes. It
polls `STATUS` and `PC0` (reads are free) until the engine has taken every
word and is waiting at its header `pull` again. It reaches that point only
after the last bit cell and the gap that follows it.

## Programs

| file | engine | instructions |
|------|--------|--------------|
| `ook_tx.pasm` | 0 | **64** (exactly one page, origin 0, wraps back to `top` for free) |

Settings: CLKDIV = 625, so one tick is 626 clocks. A half cell is 39 ticks
= 24,414 clocks (the spec gives 24,414.0625), so the bit rate is
1024.0026 Hz (+2.6 ppm). The pin is 8 (`uo_out[0]`), driven by `set pins`
for the preamble and sync and by `mov pins, ::x` for data and checksum bits,
with OUT/SET base 8 and count 1. The OSR shifts left with autopull at 16
bits.

How it works:

- `mov x, ::isr` after `out isr, 4` puts nibble bit 0 in X[15].
- `mov pins, ::x` drives X[15]. The second half is `mov x, ~x` followed by
  `mov pins, ::x`.
- `mov x, x + x` shifts X left to bring up the next bit.
- The checksum is `mov y, y + isr` per nibble. It goes out as 8 bits of
  `::y`: low nibble first, each nibble LSB first.
- The nibble counter (n + 7) is kept in the CRC register, which the CRC
  unit does not use here.
- Every path between two pin writes is exactly 39 ticks, counted in the
  source comments.
- After the checksum there is `set pins, 0` at the end of the last cell,
  then a 32 x 32-tick wait (12.8 ms) before the next header pull. The
  measured gap is 12.93 ms between the end of the last cell and the next
  rising edge.

## How the waveform was checked

- `make_msgs.py` writes a set of messages: the TASK.md example, n = 1, 2,
  3, 4, 8, 11 and 12, random fields, all-ones (0xFFFF/15/255/15 with
  twelve 15s, checksum wrap) and all-zeros.
- `stranger/kit/run_handin.py ook MSGS.json --trace ... --max 100000000`
  ran the hand-in. The default `--max` of 50M clocks is below TASK.md's
  100M, and my 10-message set needs 51.6M.
- `check_trace.py` is my own decoder, written from TASK.md:
  - It splits the bursts on pin 8.
  - It fits the half-cell grid to every edge by least squares and checks
    the rate against 1024 Hz ±1 %.
  - It checks every edge against the fitted grid (±10 % of a cell) and
    that no level inside a message lasts more than one cell.
  - It decodes the Manchester pairs (1 = high then low).
  - It compares the bits with the bits expected from TASK.md: 24 ones,
    0xA, the nibbles, then the checksum, every nibble LSB first.
  - It checks the gap of at least 10 ms, the line being low at the start
    and at the end, and the 100M-clock total.
- Results:
  - 2-message run: PASS. The worst edge is 0 clocks off the fitted grid,
    the rate is 1024.0026 Hz and the gap is 12.93 ms.
  - Full 10-message run: see "Full run" below.

## Hard, missing or unclear in the manual; decisions

- **No shift for X/Y, and only one MOV op at a time** (isa.md §3, "MOV
  destinations and ops"). There is no shift or `~::` combined. I built a
  left shift from `mov x, x + x` (§2.5, add) and inverted in a separate
  instruction. It works, but the manual never says that `mov x, x + x`
  (source = destination) is allowed. The assembler accepted it and the
  model doubles X.
- **No spare register for a third counter.** I used the CRC register as
  storage (`mov crc, x` / `mov x, crc`) with CRC_IN/CRC_OUT off. §2.3
  implies it is a plain register then, but does not say so.
- **Program size and pages** (isa.md "Program memory and pages",
  programming.md "Syntax"): my first version was 65 words. A `jmp` back to
  word 0 from word 64 is rejected. I replaced it with the free wrap, so
  the program is exactly 64 words. It would help if the manual said
  plainly that a `.wrap` from the last word of a page back to word 0
  needs no `ljmp`.
- `EngineConfig(pull_thresh=16)` is encoded as 0. The manual says
  "threshold field of 0 means 16" (§2.4), so this is consistent, but it is
  worth knowing.
- `hostapi.send()` polls at most 100,000 times (about 300k clocks). That
  is too short for a 1 kbit/s protocol, where a FIFO slot frees only every
  16 ms. I wrote my own polling loop. This is in `sw/pemu`, not the manual.
- The runner's default `--max` (50M) is below TASK.md's 100M limit.
- **Header word n.** I decided that sending `len(data)` as a word counts
  as passing the message's fields, not as protocol work. It carries the
  same information as the length of the `data` list.
- **Gap margin.** I chose 12.8 ms of firmware wait (12.93 ms measured)
  rather than cutting it close to 10 ms. This leaves about 110 ms per
  maximum-length message, so roughly 15 such messages fit in 100M clocks.
  If the judge sends many more long messages than that, the run would be
  too long whatever the gap is.
- **Rate.** 24,414 clocks per half cell instead of 24,414.0625. Over a
  116-bit message this drifts by 14.5 clocks against the ideal grid, far
  inside ±4,883. A least-squares fit to my own edges is exact.
- **RTL.** I could only run the model. The program uses no late writes,
  no DMA and no MAC. Its timing depends only on tick counts, and the
  host's FIFO pushes happen milliseconds before the engine needs each word,
  so a slower SPI host on the RTL should not change the waveform.

## Full run

All 10 messages in `make_msgs.py`'s set (72 to 116 bits each) pass:

- Every message decodes to exactly the expected bits.
- The rate is 1024.0026 Hz on every message.
- The worst edge is 0.0 clocks off the fitted grid.
- Every gap is 12.933 ms.
- The host writes per message are 4 to 6 (limits 9 to 14), and `finish()`
  made 0 writes.
- The whole run takes 51,589,753 clocks, of which the last pin change is
  at 50,942,081.

`check_trace.py` printed PASS.
