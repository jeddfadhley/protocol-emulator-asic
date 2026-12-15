# f12b — PLAID sender: notes

## Claimed grade: **pass**

The host pushes only the message's values into engine 0's TX FIFO: the
channel count C (the message's length) and then the C values, one word each
(C + 1 words, within the limit of ceil(12C/8) + 4). `finish()` only reads
STATUS. The firmware does everything else: the SYNC pulse, the slot clock,
DAT timing, the transposition into rows, the row parity (odd), the column
parity (even), the final DAT return to 0 and the GAP.

## Programs

- `plaid_tx.pasm`: **64 instructions** (exactly one page, origin 0), engine
  0, CLKDIV 0 (1 tick = 1 sample). CLK = side-set pin 0, DAT = OUT/SET
  pin 1.

How it works:
- **Load (CLK low).** For each channel, the firmware computes the parity p
  of its 12 bits. Each bit goes through `out null, 1` into the CRC unit,
  with CRCPOLY = 0x8000 and CRC_OUT on, so CRC[15] is a running XOR. The
  word `s = (v << 4) | (p << 3)` is then stored in packet RAM word C-1-j
  through the MAC (`mput mac.pw` / `mput mac.wr`).
- **Frame.** Each slot is 100 ticks: DAT changes at 0 (`out pins, 1`, which
  also feeds the row parity CRC), CLK rises at 25 and falls at 75. While
  CLK is high, a "prep" routine of exactly 50 ticks loads OSR with the next
  slot's value in bit 15. It also loads X with the address of the next prep
  routine, and the emit code dispatches with `mov pc, x`.
  - Data slots read s (`mac.rd`), output s[15] and write back 2·s. So row r
    gives bit 11-r, and row 12 gives p, because bit 3 has moved to bit 15
    after 12 doublings.
  - The parity slot is `~CRC[15]`.
  - The row counter lives in the CRC's H half (`mov crc, crc swap`).
- **After the last slot.** OSR = 0, so DAT falls 25 samples after the last
  fall. The firmware then waits about 1,030 ticks before it accepts the
  next message, so each GAP is 1,152 clocks or more.

## How I checked the waveform

- `check.py` is a strict decoder I wrote from TASK.md alone. It checks:
  - idle first and last samples, and cut-off;
  - the high and low run windows, and bursts and GAPs;
  - the hold rule (it reports the minimum |DAT edge − fall|; here 25);
  - SYNC first in a burst, with value 1;
  - K = 13(C+1), odd row parity and even column parity;
  - the decoded values against the messages sent.

  It also demands nominal timing: highs of exactly 50 or 150, lows of 50,
  and every DAT edge exactly 25 after a fall or 25 before a burst's SYNC
  rise.
- **Worked example.** The slot bits of the first frame for [2748, 5] match
  TASK.md's rows (`100 001 … 010 | 100`), and its edge times match too: DAT
  at −25, SYNC 0..150, DAT edge at 275.
- **Runs.** `run_tx.py` with a fixed set and 5 random sets (8–16 messages,
  C = 1..8, values that include 0 and 4095): all decode exactly, with no
  errors, and the host rule is OK.
- **Mutation test.** I corrupted traces three ways: a flipped DAT bit, a CLK
  pulse one clock longer, and a DAT edge 9 clocks from a fall. The checker
  reported each one.

## RTL / SPI robustness

The frame starts only after the whole message is in packet RAM. The host
never touches RAM, DMA, IMEM or pins after `setup()`, and pushes and STATUS
reads cannot move engine edges (isa.md 2.1, table). So the slow SPI host
cannot stretch a frame. The MAC reads have a 3-tick delay, one more than
B = 2, and nothing else contends for the RAM.

## Manual: hard, missing or unclear

- **Programming, "Syntax".** `set x, <label>` is not accepted: `set` takes
  only numbers or `.define`s. I used `.define`s and assert in `handin.py`
  that they equal the labels.
- **isa.md, "Program memory and pages" / OUT and MOV PC.** The manual does
  not say outright that the 6-bit `mov pc` value is relative to ORIGIN, as
  jump targets are. I used origin 0, so the question doesn't arise.
- **Side-set.** It is mandatory on every instruction with `.side_set`, and
  the manual has no optional form, so every instruction carries the CLK
  level. This shaped the design: all computing happens inside one CLK
  phase.
- **isa.md 2.1, restart.** It says restart sets the PC to 0, not to
  WRAP_BOTTOM, so word 0 is a `jmp load`.
- **isa.md 2.3, CRC.** It doesn't say that CRC_OUT ignores `out` with
  n > 1. It does say "every completed OUT dst, 1", and I relied on that
  (the parity is the same anyway, because the extra bits are zeros).
- **Decided, unsure.** Pushing C ahead of the values: I count it as a
  message value (its length), not host-side framing.
