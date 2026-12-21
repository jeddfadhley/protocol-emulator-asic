# f13b (WEAVE-8) receiver, plain-PIO chip

## Claimed grade: pass with host help

The host computes exactly two things (both in `handin.py`):

1. **The bit de-interleave** of a frame's data bits (`deinterleave()`): data
   bit q becomes bit `q div 2N` of codeword `q mod 2N`. Bits are only
   reordered; none is changed, and no codeword is decoded or checked.
2. **The length check** `E = 8 + 16 N`: the firmware counts the frame's words
   and leftover bits and pushes that count at the end of the frame. The host
   compares it with the N that the firmware decoded, and uses N to take the
   frame's words.

The host also turns the firmware's two error flags into an exception.
Everything else is moving words from one FIFO to another. The firmware finds
the edges, samples the bits, checks the CLK spacing, finds the frame ends,
decodes the header, computes all syndromes, corrects single-bit errors,
detects uncorrectable codewords and joins the nibbles into bytes.

## Programs

| Engine | File | Words | Work |
|---|---|---|---|
| 0 | `rx.pasm` | 30 | edges, bits, spacing limits, frame end, word/bit count |
| 1 | `feed.pasm` | 21 | feeds codewords to engine 2, parity of the nibble, joins two nibbles into a byte |
| 2 | `fix.pasm` | 28 | syndrome weight, correction, uncorrectable flag |

Sum: 79 words. They would not fit in one stock PIO block's shared 32 words.

- Engine 0 pushes, per frame: the header's 8 bits, N raw 16-bit words, a trailer.
- While the signal plays the host only stores those words. Afterwards it
  sends them, de-interleaved, through engines 1 and 2 (under 450 clocks a byte).
- Engines 1 and 2 talk over uio 0 and 4-7 (driven by the chip, read back at
  its own inputs) and flags 1 and 2. The signal pins are never driven.
- Flag 0 = CLK spacing error (engine 0 stops). Flag 7 = uncorrectable codeword.

**Why the decoder is small.** p3 p2 p1 p0 is n0 n1 n2 n3 with the parity P of
n XORed onto each bit, so a codeword is a palindrome or the complement of one
in its second half. With q = p ^ P(received n), the syndrome is
reverse(n) ^ q. Weight 0 or 1: n is right. Weight 3: n = ~reverse(q).
Weight 2 or 4: uncorrectable.

## Why this is not a full pass

The de-interleave did not fit. This is my design estimate, not a proof.

- A codeword's 8 bits are spread over the whole frame. For N = 16 that means
  holding up to 224 of 256 bits until the last row arrives. An engine has 64
  register bits, and those must also hold its counters.
- The FIFOs are queues, so a stored bit cannot be picked out of order.
- The host may store words, but the write limit (N + 4 per frame) lets each
  bit back into the chip only once. One pass through a queue plus what the
  registers hold is not enough for an 8 x 32 transpose, unless the host
  reorders words, which is also de-interleaving.
- The best split I found captures groups of 8 columns, then transposes 8 x 8
  blocks. I estimate it needs all three engines for that alone, and only 17
  of the 96 words are left next to the line receiver and the decoder.

**Unavailable items I would have used**

| Item | For | Instead |
|---|---|---|
| Packet RAM (`mput mac.wr` / `mac.rd`) and add | the de-interleave in firmware | the host does it |
| `wait any edge ... timeout` with the trap | edges and gap in one instruction | 2-clock `jmp pin` / `jmp x--` polls |
| `TIME`, `skip x<y` | edge spacing | fixed delays and a counted poll |
| more than 32 words | the length check in firmware | the host compares |

## How it was checked

`gen.py` is a sender written from TASK.md; it asserts TASK.md's two example
codewords. All results are on the model (`sw/pemu`); I could not run the RTL.
Run from the top directory.

- `python3 stranger/f13b/sweep.py` plays signals through `pio_check.py` and
  `run_receive.py`. 97 of 97 good
  signals were received exactly with all rules OK, and 36 of 36 bad captures
  were reported with the expected reason.
  - Corners: rate 0.97, 1.00 and 1.03; jitter 0 or always +-2 on every edge;
    gap 300 nominal (the shortest); host accesses at model speed and with
    `--slow 220`; 16 one-byte messages, 16 sixteen-byte messages, and every
    length 1..16; half of the codewords with one flipped bit.
  - 60 random tests of 8 to 16 messages: random rate, jitter and gaps
    (300 to 3000), with 0 %, 20 % or 100 % of codewords hit by one flipped bit.
  - Gaps of 12,000 clocks between one-byte messages, for the read limit.
  - Bad captures: double-bit errors in data and header, a frame cut short,
    a frame too long, CLK spacings of 30, 36, 64, 100 and 148.
- `python3 stranger/f13b/limits.py`:
  - all 256 received codewords in both halves of a word: right nibble, or
    flag 7 if uncorrectable, in every case;
  - the spacing limits: right to within one sample. The 2-clock poll
    makes 38 and 63 (either CLK level) and 150 (CLK low) depend on its phase:
    38 and 150 may be called errors, 63 may be accepted. 39..62 is always
    accepted; <= 37 and 64..149 are always errors. A sender inside the
    tolerance stays in 43..57 and >= 280;
  - DAT is sampled at most 2 samples after the CLK edge's index (the spec
    allows no DAT change within 10).

## Not checked by this receiver

- DAT setup/hold violations (a DAT edge within 10 samples of a CLK edge).
- CLK or DAT at 1 at the start or end of the capture. A capture that ends
  less than 150 samples after its last edge is not reported either: the pins
  hold their last level, so the frame still ends normally.
- Two CLK edges closer than 37 samples that cancel out are seen only through
  the frame's length.

## Limits on the sender's gaps

The host polls engine 0 every 1,400 clocks. Reads stay inside the limit for
12,000-clock gaps in the worst case (one-byte messages). Average gaps beyond
roughly 20,000 clocks could exceed it. TASK.md gives no maximum gap; I assumed
gaps near the nominal 500.

## The manual: hard, missing or unclear

- isa.md section 1: that two engines can exchange data over uio pins (drive, then read back through the synchronizer) has to be inferred
  from the input column of the pin table; only loopback mode is described for
  engine-to-engine data. I used it with 3 clocks between write and read.
- programming.md, "Test bench": nothing says that `EngineConfig` leaves
  `PIN_OE` alone. `setup()` must write 0x64 itself.
- PLAINPIO.md / TASK.md: it is not said whether the host may reorder words
  (as chained DMA channels could). I treated any reordering as host help.
- TASK.md: the hidden test may or may not contain flipped bits or invalid
  captures. I decided to correct the first, and to raise an exception on the
  second rather than return messages that the spec calls invalid.
