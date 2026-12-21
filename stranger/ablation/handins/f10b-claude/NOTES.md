# f10b, ORDINAL-4 transmitter: notes

## Grade claimed: pass

All signalling, framing, timing and the check come from the firmware. The host
sends values only: one word `{len(data), tag}`, then the data bytes two per
word (at most 9 words for 15 data bytes; the limit is 20). The length is part
of the message's value; the firmware uses it to know where the data ends.

## Programs

One program, `ordinal4_tx.pasm`, on engine 0 at CLKDIV 1 (1 tick = 2 clocks):
224 words, of which 21 are `nop` padding that places the tables at the start of
pages (203 real words). Engines 1 and 2 are unused.

| Page | Words used | What |
|---|---|---|
| 0 | 48 | pull, SOF, byte loop, EOF, silence |
| 1 | 62 | a nibble whose four toggles rise |
| 2 | 61 | a nibble whose four toggles fall |
| 3 | 32 | the check byte |

- Each group toggles all four wires, so the polarity alternates: SOF falls,
  high nibbles rise, low nibbles fall, EOF rises. It is fixed by code position.
- `out pc, 3` jumps on V >> 1 (the first two wires); the next bit, V & 1, picks
  the order of the other two. Both branches take the same number of ticks.
- The check: the multiply unit sums i * Bi (scaled by 256). At the end
  S = 7 + sum, q = (S * 33421) >> 23 = floor(S / 251), and S mod 251 =
  (S + 5q) & 255. `check.py` confirms this for every S from 0 to 34687 (the
  largest possible).
- Nominal timing is exact: 40 clocks inside a group, 100 between groups, 1504
  clocks (30.08 us) of silence between queued messages.

## How the waveform was checked

`python3 stranger/f10b/check.py` (top directory; about 15 s) runs
`run_tx.py --trace` and decodes the pin changes with a strict decoder written
from TASK.md (E1 to E9 and the exact edge spacings). It covers 11 message sets:
the example, all-0 and all-255 messages of 15 bytes, every data length 0 to 15,
check values near the modulus, 52 tag-only messages, and 8 random sets of 16.
Each set runs twice: at the model's host speed under `ablation_check.py`, and
with every host access slowed to 220 clocks (`slow_run.py`) to imitate SPI.
All 22 runs decode to the messages sent with no error; host rule OK, and
ABLATION RULE: OK in the 11 runs that apply it. The toggle order of the worked
example was also compared with the strings in TASK.md.

Not checked: the RTL (it is not available here), and a second decoder written
by somebody else. The decoder here has the same author as the firmware.

## Unavailable features I would have used

- **Packet RAM (and DMA)**: a table of the 16 permutations, filled by the
  firmware, looked up per nibble; DMA for the message bytes. Instead the
  permutations are code (pages 1 and 2, entered with `out pc`), and the bytes
  go through the 4-word TX FIFO, packed two per word. A word lasts 880 clocks
  on the wire, against about 440 for one STATUS read and one push over SPI.
- **CRC register as a spare register**: I would have kept the byte index i
  there. Instead Y holds both i (low 5 bits) and the bytes left (above them).

Wait timeouts, the line decoder and half-clock writes would not have been used.

## Hard, missing or unclear in the manual

- isa.md 8.3: there is no way to clear ACC that is clearly free of the packet
  RAM except MUL with 0 (BIAS with bit 0 = 1 touches no RAM, but the ablation
  rule forbids it). Clearing with `mput mac.mul` works.
- isa.md 8: no divide or modulo recipe; a reciprocal example would help.
- isa.md 2.4: it had to be inferred that `pull ifempty` uses PULL_THRESH with
  autopull off (section 3, PUSH / PULL, confirms it), so "threshold 0 = 16"
  gives "pull when all 16 bits are out".
- programming.md, "Syntax": there is no alignment directive or label
  arithmetic, so code tables need `nop` padding counted by hand.
- isa.md 3: with `page n` then `out pc, 3` the target is word 0 to 7 of page n.
  This follows from the text, but there is no example of a jump table.

## Decided while unsure

- The silence is made after each message, so a message that reaches an idle
  chip starts at once, and queued messages are 30 us apart. If the host is
  late, the silence is longer; the spec's decoder rule has no upper limit.
- For an odd number of data bytes the unused low half of the last word is 0;
  the firmware never sends it.
- `finish()` polls STATUS (reads only) until the engine waits at its first
  `pull` with an empty FIFO, so it returns after the last silence.
