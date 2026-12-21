# f07b SEESAW receiver, plain-PIO run

**Claimed grade: pass.** The firmware finds the edges, counts the bursts,
forms digits and bytes, frames on the end burst and the silence, and checks
the CRC. The host pops words and arranges them.

## Size

| Engine | Program | Words | Job |
|---|---|---|---|
| 0 | edges.pasm | 14 | polls A and B; one pulse per edge: short = same wire as the last edge, long = other wire |
| 1 | digits.pasm | 32 | toggle count -> digit -> byte, end burst, silence timer, words to the host |
| 2 | crc.pasm | 32 | CRC-8 bit by bit, remainder-is-zero answer |

Sum 78. They would not fit one shared 32-word PIO block.

Between the engines: uio pins 0 (pulse), 1-2 (digit), 3 (VALID), 4 (CRC ok)
and event flag 0. The signal pins ui_in[0..1] are only read.

## Words to the host

`0x100 | byte` for T (as 0000tttt), each data byte and C, then `0x300` for a
good frame or `0x200` for a bad check. A frame that is not a whole number of
bytes ends in some other value. No word is 0, so an empty FIFO needs no status
poll. The host drops the last byte (C) and any frame not ended by `0x300`; it
computes nothing. No host writes during receive().

An empty read is followed by a pause to 300 clocks. For the slowest sender
that is at most about 3.75 n + 17 reads per message of n data bytes; the limit
is 4 n + 20.

## How it works around the missing features

- **Edge waits, `skip x==y`:** polling every 5 clocks with `jmp x!=y`. An edge
  is on the same wire as the last one exactly when the levels are back to what
  they were two edges ago.
- **Wait timeout:** counted `jmp pin` / `jmp x--` loop, 32 x 6 clocks. Silence
  is declared about 200-215 clocks after the last edge (spec: 150 < d < 500).
- **CRC unit:** the register is shifted out in OSR; when the top bit was 1,
  the XOR with 0x1D is done by copying runs of bits, inverted where 0x1D is 1.
  At most 40 clocks per digit; the fastest digit is 44 clocks or more.
  The message enters at the low end, so the start value is 0xB3 (0xFF moved
  back 8 bits, on past T's four 0 bits). It is made from `set x, 21`, reversed
  and stepped 27 times, because `set` holds 5 bits (crcconst.py finds this).
- **More than 32 words:** three engines instead of one long program.
- **Packet RAM/DMA:** not needed; the 4-word FIFO is enough (below).

## How it was checked

All on the model; there is no RTL here. check.py holds a sender and an
independent decoder, both written from TASK.md; the decoder confirms each
capture before it is played. Results are in check.log.

- 88 captures, all exact: rates 0.97, 1.00 and 1.03; jitter random, always at
  +-2 samples, and alternating +-2 (shortest and longest intervals); gaps
  1000, 2500 and random; 0 to 14 data bytes; all 0x00, all 0xFF, random; 8 to
  16 messages; host accesses undelayed, +204 and +220 clocks.
- Three of the 88 are outside the sender's range but inside the receiver's: edge
  spacing about 45, 100 and 146 with silences of about 504 to 604 samples.
  Messages were right; the read limit is not judged there, as such slow
  signals last longer than the limit is made for.
- Twelve of them have a wrong-C frame and a misaligned short frame among the
  good ones: only the good ones come back.
- fifo_sweep.py: all-zero data at rate 0.97 (shortest bytes) with a slow host.
  The RX FIFO reaches 4 words but nothing is lost, up to +230 clocks.
- run_receive.py and pio_check.py, with and without --slow 220: rules OK,
  PLAIN-PIO RULE: OK.

## Limits of the receiver

- These errors are not reported by themselves: a 6-toggle end burst where 5
  is right (or the reverse), a missing second end burst, extra bursts after
  it, a first burst on wire B, edges under 30 samples apart, silences of 151
  to 499 samples, D > 62. None occurs in a valid capture.
- A frame cut off by silence is rejected by its CRC or byte alignment, not by
  the missing end burst itself.
- Edge spacing right down to 30 samples, sustained, was not tested; the CRC
  engine could fall behind there. A sender cannot go below about 44.

## The manual: hard, missing or unclear

- isa.md section 1 does not say outright that an engine can read back a uio
  pin the chip itself drives without loopback mode. The table (input =
  uio_in[i]) and the bench (wires resolved from the drivers) say it can; the
  design relies on it, with the 2-clock synchronizer delay. Loopback was not
  usable because it cuts off the real inputs.
- isa.md 2.4 / programming.md: autopush after an `in` that goes past the
  threshold pushes the whole ISR (used for the end word). It follows from "or
  more", but an example would help.
- isa.md, MOV: that `mov osr` sets the count to 0 ("full") and `mov isr` to 0
  ("empty") is only a remark in the destination list; it is central when the
  OSR count is used as a counter.
- No unavailable item is used. The ones I would have used: CRC unit, `wait any
  edge`, wait timeout, `skip`.

## Decided unsure

- T is sent to the host as a full byte with four 0 bits on top: that keeps
  every word alike, and it is the form the CRC is defined over.
- C is passed to the host and dropped there by position. No room was left in
  engine 1 to hold back one byte. I count this as arranging words, since the
  check itself is done in the firmware.
- setup() sets flag 0 once so that engine 2 loads its start value.
