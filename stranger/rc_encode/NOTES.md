# rc_encode on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py rc_encode`):

    rc_encode: PASS  (14355 clocks, decoder rc_encode)

The second judge (real sigrok-cli) could not be run here: `sigrok-cli` is not
installed on this machine (`python3 -m pemu.sigrok_cli compare` stops with
FileNotFoundError). Only the stand-in decoder's verdict has been checked.

## What was built

- `rc_tx.pasm`, engine 0, **16 instructions**: an xx1527 (EV1527-style)
  encoder. It uses one unit U = 8 ticks (CLKDIV 0, so U = 160 ns). A 0 bit is
  high for U then low for 3U, a 1 bit is high for 3U then low for U, and each
  24-bit frame ends with a sync pulse: high for U, then low for 31U. The line
  idles low. Every path through the program was counted so that each pulse
  is exact. The bits are read with autopull, LSB first, with
  PULL_THRESH = 8, so each TX word carries one byte and a frame takes three
  words.
- `attempt.py`: the decoder runs with option `linecoding = xx1527`, and the
  judged class is `ANNOTATION = "code-word-addr"`. There are 12 frames, each
  with a random 20-bit address and 4 random key bits from `rng`. The expected
  text is `Address 0x%X %X %X` (address byte 0, byte 1, high nibble), the
  decoder's own format.
- `selfcheck.py` (my own extra check; the judge does not use it). It runs 20
  seeds and checks both `code-word-addr` and the key bits in `code-word-data`
  (`" K0 = b, K1 = b, ..."`). It also checks that no bit decodes as `U`. All
  20 seeds were OK.

## What the host does besides feeding data

Nothing protocol-related. Like the example, it loads and configures the
engine. It writes the frame bytes into the packet RAM and starts DMA channel
0 from them. That keeps the TX FIFO full, so the engine never stalls in the
middle of a frame. A stall would stretch a low pulse and corrupt a bit. The
host computes nothing for the protocol: no checksum, no encoding.

## Decisions I was unsure about

- **Which line coding and class.** With the default coding (SC52x2/HX22x2)
  and `remote = none`, the decoder shows only bits and pin labels. It has no
  per-message text, and its `maplin_l95ar` model gives only button/on-off
  texts. I chose `xx1527`, which shows each whole frame as text. The judge
  compares only one class, so I picked the address, which carries 20 of the
  24 bits. The key bits are sent from `rng` too and decode correctly, but
  only `selfcheck.py` checks them.
- **Frame shape.** The decoder starts a frame on the first edge. It reads 24
  bits as (high, low) pairs that each end on the next rising edge. The next
  falling edge (the end of the sync's high pulse) makes it print the code
  words. It then skips 8× that high time. So the sync goes after the data:
  high U, then low 31U, longer than the 8U skip. Before the first frame the
  line is low and idle, so the first rising edge is bit A0's.

## Manual: hard, missing or unclear

- isa.md §2.1/§2.4: it is easy to miss that an autopull `out` that stalls
  shows up on the wire as a stretched pulse. I avoided the issue with DMA
  (programming.md "Bursts at wire speed") rather than relying on host speed.
- programming.md "Assembler": `pull_thresh` = 8 together with `out_right`
  for byte-per-word feeding is not shown in any example. §2.4 ("before an
  OUT, if the OSR count is at least PULL_THRESH, the OSR is refilled") was
  enough to work it out.
- Otherwise the manual was sufficient for this protocol. Its section numbers
  are out of order (2.6 comes before 2.4), which makes cross-references
  slightly confusing.
