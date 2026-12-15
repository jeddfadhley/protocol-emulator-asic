# f15b STAIRWALK sender: notes

## Claimed grade: pass

The firmware makes every edge, the OPEN and CLOSE framing (CLOSE's path is chosen
by returning to P=0,Q=1), the check byte K and the gap of at least 800 samples.
For each message the host writes only N and the N data bytes (one byte per word)
into the packet RAM, then starts DMA channel 0. That is RAM_ADDR + (N+1) words +
DMA0 = N+3 writes, under the limit of N+4. The host computes no line code, no
timing and no check. Giving N is just the message length.
K = (17N + Σ k·b_k) mod 256 is computed on the chip with the shared MAC:
`bias` clears it, `mula 17` / `macc N` adds 17N, and each byte does `mula k` / `macc b_k`.
`mget acc0` then gives K in the low byte.

## Programs

- `stairwalk_tx.pasm`: 60 instructions (one page, engine 0, CLKDIV 0, so 1 tick = 1 sample).

## How it works

The 2-bit pin value is v = P | Q<<1, and the rest value is 2 or 1. An outbound edge
writes 3 (UP) or 0 (DOWN). The return writes v (PULSE), or ~v, which is 3-v (CROSS).
Either way each write changes exactly one wire. Y holds v. The direction bit becomes
0 or 0xFFFF in X with `skip !xodd` + `mov x, ~null`. The path bit
conditionally inverts Y. Both branches take the same number of ticks. ISR counts the
remaining bytes, the CRC register (not fed) holds the weight k, and the OSR
count ends the 4-symbol loop (`jmp !osre`). The tick budgets are commented in the source.
At the end of a message the engine pushes one RX word. `send()` and `finish()` pop it
with reads only, so the next message's RAM and DMA writes never overlap a message
that is still going out.

## How I checked the waveform

- `decode.py` (here) is a strict decoder I wrote from TASK.md. It implements errors 1–9, the
  windows, the gap split, and the OPEN, CLOSE and K rules. It checks traces from `run_tx.py --trace`
  against the messages sent.
- I ran 4 sets of messages (`msgs1/11/12/13.json`, 59 messages in total). They include
  [78], [1,2,3], [0], [255], 15×255, 15×0, 0..14 and random lengths 1–15. All decode exactly
  with no errors.
- Every timing is exact: SHORT = 50 and LONG = 150 on every excursion, REST = 50 every time, and
  the gaps are 962–978 samples. The host rule was OK every time.
- I compared the edges of [78] by hand with the TASK.md example (times from OPEN, edge,
  wire). They are identical, including CLOSE as a pulse on Q.

## Manual: what was hard or unclear, and what I decided

- isa.md §8: the manual does not say outright whether MULA and MACC touch the packet RAM. The table
  suggests they do not, so DMA contention should not stretch BUSY. Either way, every `mput` is
  spaced well beyond its busy time, so a stall could only happen before OPEN, where it does not matter.
- isa.md §3, MOV: whether `mov crc, ~x` (op 1 with destination CRC) inverts the way it does for
  other destinations. Only op 3 is special-cased for CRC. I relied on it, and the K check confirms it.
- isa.md §2.3: using CRC V as plain storage relies on "CRC steps only when CRC_IN/CRC_OUT is set".
  I took that to mean that `mov crc` and reads are otherwise inert.
- The RTL rerun uses SPI host timing (about 220 clocks per access). The message timing does not depend on the
  host: all of a message's words are in RAM before DMA starts, and DMA refills the FIFO within
  clocks, long before each `pull`. Only the length of the gaps between messages changes, and they only
  get longer.
- The reference to example programs (`sw/programs/`) is to files that are not here. I didn't need them.
