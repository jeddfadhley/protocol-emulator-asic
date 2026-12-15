# FlexRay transmitter on Chronium: notes

## Claimed grade: pass

All protocol work happens in the firmware: TSS, FSS, BSS, every header,
payload and CRC bit, the 11-bit header CRC, the 24-bit frame CRC, FES, DTS,
the idle delimiter and all bit timing (5 clocks per bit at CLKDIV 0).

The host only packs the message's fields into words and moves them with
DMA (`handin.py`):
- word0 = `0 | ppi | nfi | sync | startup | id[10:0]`
- word1 = `len(data)/2 (7 bits) | cycle (6) | dynamic | 0 0`
- data words = two data bytes each.

The one value the host works out is `len(data)/2`, the word count. TASK.md
defines it as the header's payload length field, and the firmware needs it
to count its loop. I counted this as passing a field, not as protocol work.

Per message the host writes RAM_ADDR, 2 + len/2 RAM words, DMA0_ADDR and
DMA0_COUNT. That is len/2 + 5 writes, within the limit of len + 7.
`finish()` makes no writes: it polls (reads are free) until the DMA is done,
the TX FIFO is empty and engine 0 is stalled at its `pull`, waiting for a new
frame.

## Programs and instruction counts

| File | Engine | Instructions | Role |
|---|---|---|---|
| `flexray_tx.pasm` | 0 | 154 (3 pages) | the whole frame on pin 8, frame CRC-24 |
| `flexray_hcrc.pasm` | 1 | 42 | the 11-bit header CRC |

**How it works.**
- **Frame CRC (engine 0).** The CRC unit runs in CRC32 mode with poly
  0x5D6DCB << 8 and init 0xFEDCBA << 8. Every `out pins, 1` feeds it, so the
  frame CRC grows as the bits go out. The firmware rebuilds the init value
  before each frame with `set`/`in`, because after a frame the register
  holds the residue 0.
- **Sending the CRC.** `mov osr, crc` gives CRC[23:8]. Feeding the CRC its
  own bits shifts it left, so a second `mov osr, crc` before the third CRC
  byte gives CRC[7:0].
- **Header CRC (engine 1).** Engine 0's CRC unit is busy with the frame CRC,
  and the polynomial is a host register that firmware cannot switch. So
  engine 1 does the header CRC with its own CRC unit. Engine 0 sets flag 0
  at a fixed tick of the frame. Engine 1 then reads the line back in
  loopback mode (`CTRL.LOOPBACK`, `in pins, 1` on pin 8), takes 20 samples
  from sync to length in the middle of each bit, and drives the 11 header
  CRC bits on pin 8 at their bit starts. Engine 0 writes nothing on pin 8
  during those bits. It reads them back with `in pins, 1` (CRC_IN) so they
  also go into the frame CRC.
- **Fixed choices.** TSS is 7 bits. The DTS is LOW for 2 bits, then HIGH.
  The idle time between frames is at least 82 clocks (16 bits), and longer
  if the host is slow. Before the first frame the line is HIGH for about 368
  clocks.
- **Timing.** Every path through a frame has a fixed tick count, so there
  are no stalls inside a frame:
  - The payload loop takes 100 ticks per data word.
  - A frame with no payload jumps over the loop with `skip !xneg` + `jmp`,
    which takes the same time either way.
  - The DMA has every word in RAM before the frame starts, and send() does
    not touch the RAM until the previous message's DMA has finished.

## How I checked the waveform

I wrote my own decoder from TASK.md and the spec as I know it (`check.py`),
plus a message generator (`genmsgs.py`). I ran
`stranger/kit/run_handin.py flexray MSGS.json --trace ...` and then
`check.py MSGS.json TRACE`. The checker:
- finds each TSS falling edge and samples every bit in its middle;
- checks the TSS length (3..15 bits), the FSS, the BSS before every byte,
  every header field against the message, the reserved bit, the header CRC
  and the frame CRC (bit-serial reference CRCs written separately from the
  firmware), the FES, and the DTS (LOW 1..60 bits, then a HIGH bit);
- checks that every edge from the TSS to the end of the FES or DTS HIGH bit
  is an exact multiple of 5 clocks after the TSS edge, that there are at
  least 11 idle bits before each TSS, and that no edges follow the last
  frame.

Runs:
- 13 seeds of 6 to 8 messages: static and dynamic frames, null frames,
  payloads of 0, 2, 8, 16, 254 bytes and random lengths.
- Every run: `host rule: OK` and `ALL OK`.
- The 254-byte frames have 2630 bits. Every edge was exactly on the 5-clock
  grid, with no deviation at all.
- I also checked the checker: a trace with one edge moved by 1 clock and a
  trace with two changes swapped were both caught (edge off the grid; bad
  BSS, data and CRC errors).

I could only run on the model. Nothing in the firmware depends on host
timing during a frame, so the RTL run should give the same waveform with
longer gaps between frames.

## Hard, missing or unclear in the manual, and decisions I was unsure of

- **The CRC unit's polynomial cannot be changed by firmware** (isa.md 2.3,
  register map). Two CRCs with different polynomials in one frame need two
  engines. The manual does not say how one engine can pass a computed
  value to another. Flags carry 1 bit; the RX FIFO goes to the host. I used
  loopback read-back of the shared output pin instead.
- **Loopback and the pin a second engine drives.** isa.md 1 says "a value
  written at one edge is seen by the instruction evaluated at the next".
  I sampled 2 ticks after each write to leave a margin. The exact timing
  of a flag set by one engine and waited for by another (isa.md 3, "Event
  flags": the next tick) I worked out from the text and confirmed only
  through the decoded header CRCs and the 5-clock grid.
- **Which `IN`/`OUT` feeds the CRC.** isa.md 2.3 says "every completed
  `OUT dst, 1`" feeds its bit. I rely on this:
  - `out x, 7`, `out y, 2` and `in x, 4` do **not** feed the CRC;
  - `out y, 1` **would** feed it, even though the destination is not a pin.
  The text says so, but this is easy to miss; a sentence about it would
  help.
- **Constants wider than 5 bits.** There is no way to load one in firmware
  except building it in the ISR (`set x` + `in x, n`). The CRC init values
  are built that way.
- **Host-side packing (decision).** I took TASK.md's "split into bytes or
  words as you like" to allow packing the header fields into two words in
  wire order. I also took the payload length (len(data)/2) to be a field.
- **Protocol choices (decision).** TSS 7 bits and DTS LOW 2 bits are both
  inside the allowed ranges.
- **CRC check values.** Without the spec text I could not check my CRCs
  against a published example frame. Both CRCs follow TASK.md's definition
  exactly (polynomial, init, MSB first, no final inversion, header CRC over
  sync, startup, id and length; frame CRC over the 40 header bits and the
  payload). The firmware and my checker were written separately and agree.
