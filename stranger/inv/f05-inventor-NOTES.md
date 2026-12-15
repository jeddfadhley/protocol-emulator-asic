# f05 (odd check): inventor's notes

Two protocols. Each has different signalling, a different message shape and
a different check:

| | f05a GAPQUAD-251 | f05b RAILFLIP-T2 |
|---|---|---|
| wires | 1 (idle high) | 2 (both idle low) |
| symbol | dibit = high-gap length 1..4 T, closed by a 1 T low pulse | 1 bit = one toggle; which wire toggles carries the bit |
| clocking | self-timed by pulses, 4 duration classes | one edge every 1 us on either wire, a single interval class |
| framing | 4 T start pulse, END = idle >= 400 samples | silence >= 500 samples; length field in the header |
| check | position-weighted sum of dibits mod 251 (arithmetic, base-4 symbols) | CRC-8 whose polynomial alternates with bit position, plus a 2-bit parity close that returns both wires to idle |
| message | `[b0, b1, ...]`, 1..16 bytes | `{"ch": 0..7, "words": [0..7 x u16]}` |

## f05a GAPQUAD-251

Nearest known protocols:
- **NEC / pulse-distance IR coding**: a fixed mark, then a space whose length
  is the bit. NEC has 1 bit per symbol and 2 space lengths, a 9 ms + 4.5 ms
  leader, fixed 32-bit frames, and an inverted-byte check. GAPQUAD sends a
  dibit per symbol (4 space lengths), has variable length with no length
  field (the length comes from the END gap), and uses a different check.
- **Sony SIRC** (pulse-width), **RC-5** (Manchester): different coding.
- **4-PPM (IrDA FIR)**: puts a pulse in one of 4 fixed slots of a symbol
  period. Here the symbol period itself varies (pulse-interval
  modulation, not slotted PPM), and nothing in it is IrDA framing or CRC-32.
- Check: **ISBN-10** (weights 10..1, mod 11), **Luhn**, **Fletcher/Adler**
  (running sums mod 255/65521). Ours weights each *dibit* symbol (not
  byte) by its 1-based position, offsets each symbol by +1 (so a run of
  zero symbols still adds to the sum, and a lost or added zero symbol
  changes it), and reduces mod the prime 251 so the check fits one byte.
  It detects every single-symbol error (position·delta with delta in
  ±1..3 is never 0 mod 251 for positions <= 64) and every swap of two
  unequal adjacent symbols.

Design decisions:
- T = 40 samples (800 ns). The shortest run allowed by the timing rules is
  40·0.97 − 4 ≈ 35 samples, which is more than 25.
- Receiver windows are fixed integers, |L − 40n| <= 8 + 2n: 30–50, 68–92,
  106–134, 144–176. The gaps between windows are rejected. I chose integer
  tables over rate tracking so that two independent decoders classify
  every run the same way, which is what the agreement check needs.
- The 1 T closing pulse after every symbol means the last gap is always
  closed, so the END gap (>= 400 samples) is easy to tell apart from data.
- Broken senders: unweighted sum; dibits sent LSB first (check computed
  over the correct order); 12 % slow; 240-sample inter-frame gap; the last
  closing pulse left out.

## f05b RAILFLIP-T2

Nearest known protocols:
- **Data-Strobe (IEEE 1355 / SpaceWire)**: D carries the bit level, and S
  toggles when D does not, so exactly one wire changes per bit. In
  RAILFLIP, *which* wire toggles is the bit (Z = 0, O = 1). The level of a
  wire means nothing. The bit period is fixed and checked (D/S is
  rate-free), and there are no tokens or parity per character.
- **Two-phase dual-rail (asynchronous circuits)**: the same "toggle a rail"
  idea, but those are handshaked circuit channels with an acknowledge. Here
  there is no acknowledge, timing is fixed, and there is framing, a
  length, a CRC and a closing rule.
- **Quadrature / Gray-code signalling**: also changes one wire per step,
  but the direction is the information there. Not the same.
- Check: ordinary **CRC-8** variants (0x07 ATM/SMBus, 0x31 Dallas/Maxim)
  use one polynomial. Here the LFSR is *time-varying*: even bit positions
  use 0x07, odd positions use 0x31. No standard CRC is computed this way,
  so the result cannot be reproduced with any single-polynomial CRC table.
  Every step is invertible (both polynomials have the x^0 term), so every
  single-bit error is still detected.
- The **closing parity pair** is new as far as I know. A wire's final level
  is the parity of its toggle count, so returning to idle forces an even
  count of 0s and of 1s. The 2-bit closing (11 if the zeros so far are
  even, 01 if odd) does that, and the receiver checks it exactly. It works
  as a second, wire-level check.

Design decisions:
- T = 50 samples (1 us). The same wire can toggle on consecutive bits, so a
  per-wire run can be one bit period: at least 50·0.97 − 4 ≈ 44 samples,
  which is more than 25.
- One interval class (40–60), frame gaps >= 500, and everything else is an
  error. Two wires changing in the same sample is always an error. There
  are no relationships between wires beyond edge order, so the 200 ns
  setup/hold rule never comes into play.
- The header count k (0..7) fixes the frame length to 16k+16 bits. A frame
  with no words is allowed (ch only).
- Broken senders: single-polynomial CRC; words sent LSB first; closing
  pair left out; a 1.24 us bit period; a 300-sample inter-frame gap.

## Things I was unsure of, and what I decided

- **Scaled captures outside RATE_TOL.** The receiver windows are wider than
  RATE_TOL ± jitter strictly needs. The margin covers the 50 MHz
  quantisation and 1 sample of rescaling. So a capture scaled by 7.5 %
  (the organiser's scale_out) is often *accepted* by both protocols. The
  envelope asks the spec to say exactly what is outside the tolerance, and
  both specs do: every window is an exact integer range. I decided that
  agreement on the exact window matters more than rejecting every
  out-of-RATE_TOL capture, and that tight windows would risk rejecting
  valid jittered signals.
- **Behaviour after an error** is left open ("a receiver may stop"). A
  capture with any error is invalid, so messages reported after an error
  never matter.
- **payload_bits for f05b** counts the 3-bit word count as information
  (6 + 16k).
- **Checking my own specs.** I wrote a second decoder for each protocol
  from SPEC.md alone (kept in .tmp/chk, not handed in). Over 15 extra
  seeds × 60 perturbations of every kind, including scale_in, it agreed
  with ref.py on everything, as well as on the organiser's agreement set.
