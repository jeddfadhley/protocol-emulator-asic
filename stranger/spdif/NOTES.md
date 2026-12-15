# S/PDIF transmitter on PEMU: notes

## Grade claimed: **pass**

Judge's last output line (`python3 stranger/judge.py spdif`):

    spdif: PASS  (34928 clocks, decoder spdif)

The real sigrok-cli is not installed in this sandbox (`sigrok-cli not
found`), so the second judge (`--export` + `pemu.sigrok_cli compare`) could
not be run here. The export step itself succeeds.

## Programs

| File | Instructions | Engine |
|------|--------------|--------|
| `spdif_tx.pasm` | 40 (one page, wrap 0-39) | engine 0, CLKDIV 0 |

One cell (half a bit) is 16 clocks, so a bit is 32 clocks (1.5625 Mbit/s at
50 MHz, about 24.4 kHz stereo). A subframe is exactly 1024 clocks. Every path
is constant-time, and every pulse on the wire is exactly 16, 32 or 48 clocks
(checked on the trace for 30 seeds).

What the firmware does:
- **Biphase-mark coding:** a toggle at the start of every bit, and a second
  toggle mid-bit for a 1 (`skip !xodd` cancels it for a 0, so the timing
  stays the same). The line level is kept in ISR.
- **Preambles B/M/W:** a fixed toggle in cell 0, then a 5-bit toggle mask for
  cells 3-7 (B=7, W=13, M=25). The mask is bit-reversed into X and walked with
  `skip !xneg` / `mov x, x + x`.
- **192-frame block structure:** a subframe counter (383 down to 0) lives in
  the CRC's hidden half H, reached with `mov crc, crc swap`. 0 gives B, odd
  gives W, and other even values give M. The reload value 384 is built with
  `set x, 24` and four doublings.
- **Even parity:** the CRC unit as a 1-bit CRC (`CRCPOLY = 0x8000`,
  `CRC_OUT`). Every `out x, 1` folds into V[15], the parity cell sends it,
  and V is cleared on each preamble.

## What the host does besides feeding data

Nothing protocol-related. It packs each subframe's 27 payload bits (24 audio
bits with the aux nibble first, then V, U and C) LSB first and back to back
into 16-bit words. It writes them to packet RAM and starts DMA channel 0
(autopull, threshold 16). Before starting the engine, it sets CRC_X to 0 (the
block counter, so the first preamble is B) and leaves CRC at 0. The host does
not compute any parity, preamble choice or coding.

The scenario sends one lead-in subframe of digital silence (sample 0, V=U=C=0)
and then 31 rng samples (random 24 bits, V=0, random U and C). The decoder
uses its first pulses to recover the clock and has no pulse-width reference
until it has seen widths of 1, 2 and 3 cells, so it never decodes the
lead-in. The expected list is exactly the 31 rng samples, as
`Audio 0x<sample>` (the decoder's `sample` class prints the 24 bits sent
LSB first as one number, without zero padding). The stream ends cleanly:
32 records × 27 bits = 54 whole words. The engine then sends the next
preamble and stalls on the first `out`. The edge at the start of that
preamble ends the last parity bit, and a preamble alone produces no
`sample` annotation.

## Hard, missing or unclear in the manual

- **isa.md 2.3 (v5 32-bit CRC):** I wasn't sure whether H holds when CRC32 =
  0 and whether `mov crc, crc swap` still works then. "With CRC32 = 0 ... H
  holds" answers the first point. For the swap, nothing says it depends on
  CRC32. I confirmed both in `model.py` (`crc_step32`, MOV CRC op 3) before
  using H as a spare 16-bit register. The manual could say outright that the
  swap is unconditional.
- **programming.md "Instructions" table:** it doesn't show `mov crc, crc
  swap` or `mov x, ::y` with a destination other than `pins`. I took both
  from isa.md section 3 (MOV ops) and the assembler accepted them.
- **isa.md 2.4 / host.py:** the manual doesn't say that `config_writes` only
  writes CRC_X when a CRC32 field is non-zero. I write it myself with
  `ext_writes` rather than rely on the reset value of 0.
- **There is no shift or immediate wider than 5 bits for X/Y.** Constants
  like 384 have to be built (`set` plus `mov x, x + x`). This was easy here,
  but the manual could mention the idiom.
- **Decisions I was unsure of:**
  1. Leaving the lead-in subframe out of the expected list. The decoder
     can't decode it by design (clock recovery), and I sent it as silence
     for that reason.
  2. V is always 0 (valid audio). U and C are random bits. They are not a
     meaningful channel-status block, and the decoder doesn't show them in
     the judged class.
  3. The bit rate isn't a standard 48 kHz one. 3.072 Mbit/s isn't a whole
     number of 50 MHz clocks per cell (8.14). The decoder is
     rate-independent, and CLKDIV/delays can scale the cell if needed.
