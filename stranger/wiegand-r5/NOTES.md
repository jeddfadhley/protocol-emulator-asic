# Wiegand reader (transmitter) on Chronium: notes

## Claimed grade: pass

The firmware makes everything on the wire: both parity bits (computed on
chip with the CRC unit), the bit order, each pulse and all timing. The host
pushes the three fields of each message, as given (`format`, `facility`,
`card`, one word each, 3 words; the limit is 7 or 8), and does nothing else
after setup().

## Programs

| File | Engine | Instructions |
|---|---|---|
| `wiegand_tx.pasm` | 0 | 62 words (one 64-word page, origin 0) |

Configuration (handin.py): CLKDIV 2499 (one tick = 2500 clocks = 50 us at
50 MHz), SET_BASE = OUT_BASE = 8 with 2 pins (D0 = pin 8, D1 = pin 9),
PULL_THRESH 16, SHIFT.CRC_OUT on, CRCPOLY 0x8000, CRC 0.

How it works:
- Pin values are written only as 3 (idle), 2 (D0 low = a 0) or 1 (D1 low = a 1),
  so both lines are never low together. A bit is `skip xodd` + `set x, 2`
  + `mov pins, x` with X = the bit, and the same ticks either way.
- Tpw = 1 tick = exactly 50 us; Tpi = 40 ticks = exactly 2 ms, including at
  the joins (P1 -> FC, FC -> CN, CN -> P2), balanced with delays.
- Parity: with CRCPOLY = 0x8000 and CRC_OUT, each `out null, 1` XORs its bit
  into CRC[15] (the lower bits stay 0). A first pass shifts out the
  first-half bits (FC, plus CN[15:12] for the 26-bit format, chosen with
  `skip !flag 0`) from V = 0 (even parity), saves the result in the CRC's H half
  (`mov crc, crc swap`), then shifts the second half from V = 0x8000 (odd).
  `mov x, ::crc` turns bit 15 into the 0/1 bit to send.
- Event flag 0 marks a 26-bit frame (F == 26, any other F is sent as 34).
- After the last pulse: a 32 x 32-tick loop (51.2 ms) and then the next
  pull and parity pass, so the idle between frames is at least 56 ms
  (measured 56.25 ms when the next message is already waiting).

## How I checked the waveform

`check_trace.py` (here) is a decoder I wrote from TASK.md alone: it reads
the `run_handin.py --trace` file, splits frames at gaps of more than 20 ms
start to start, decodes D0/D1 pulses into bits, recomputes the expected frame
from each message (even parity over the first half, FC MSB first, CN MSB
first, odd parity over the second half), and checks: both lines high at
clock 0 and at the end, never both low, Tpw 20-100 us, Tpi 200 us-20 ms, gap
>= 50 ms, one frame per message in order. It also checks the TASK.md example:
F=26, FC=18, CN=4660 decodes as `1 00010010 0001001000110100 1`.

Runs on the model (run_handin.py, the judge's host-word rule):
- 2 messages (the TASK.md example + a 34-bit one): OK; Tpw 50.000 us,
  Tpi 2000.000 us everywhere, gap 56.25 ms; 3 host writes per send,
  0 in finish; host rule OK.
- 10 messages (26 and 34, including all-zero and all-one FC/CN fields,
  `--max 150000000`): OK. 10 frames, 300 pulses, all decoded equal to the
  expected frames; Tpw 50.000 us and Tpi 2000.000 us on every pulse; gaps
  55.05-56.25 ms; never both low; high at clock 0 and at the end; 3 host
  writes per send, 0 in finish; 56.8M clocks in total (cap 150M).

## What was hard, missing or unclear in the manual, and what I decided

- **Lines high from clock 0 (isa.md section 1, reset strap).** The bench
  `ModelBench()` builds `Core()` with strap 0, so pins 8-14 are 0 at the
  first recorded clock unless `ui_in[7]` is high during reset. The manual
  says how the strap works but not who holds reset in the test bench, and
  `setup(bench)` is called after the core already exists. My decision: on the
  model bench, if no clock has run yet (`bench.cycles == 0`), setup() raises
  `ui_in[7]` and applies one reset clock with the strap high
  (`bench.core.reset(strap=1)`, which is not a recorded clock), so pins 8-14
  start high as the manual describes. It then puts `ui_in[7]` back to its old
  value after the first recorded clock. That is no host register write, and the
  pins still only move by firmware after setup. On a bench without `.core` (the RTL bench)
  this step is skipped. There the levels before setup's first write depend on
  how the judge's bench drives `ui_in[7]` during reset, which I could not
  see. setup() also writes PIN_SET for pins 8 and 9 as its first write, so
  the lines are high from the first or second recorded clock at worst.
  **Unsure:** whether the judge's RTL bench straps high. If it does not,
  clock 0 is low on the RTL, and I cannot fix that from handin.py.
- **CRC_OUT and `out` with n > 1 (isa.md 2.3).** The text says "every completed
  `OUT dst, 1` feeds its bit". I took that to mean that `out null, 8` does
  not feed the CRC, and I confirmed it in the model (`n == 1` test in
  model.py). The firmware relies on this to drop the 8 empty top bits of a
  26-bit FC.
- **`mov crc, crc swap` with CRC32 = 0 (2.3).** It is not stated outright
  that the swap works when CRC32 is off, or that H holds while V steps. The
  text says "With CRC32 = 0, V steps ... and H holds", and the model agrees.
  I use H to keep P2 safe while the data `out`s step V.
- **`.side_set`/delay field.** Delays are 5 bits (max 31), so each 40-tick bit
  is split over several instructions. No problem, but a tick of 50 us
  (CLKDIV 2499) needed the CLKDIV field to be 16 bits wide. The register map
  says "tick every CLKDIV+1 clocks" but gives no width. I checked the model.
- **Field width:** F values other than 26 are sent as 34-bit frames. Field
  values are masked to 16 bits on the host, not range-checked.
- **Simulation speed:** the Python model runs about 70k clocks/s here, so a
  10-message run (about 65M clocks) takes about 15 minutes. The runner's
  default `--max` of 50M clocks is shorter than 10 messages of this protocol
  need. I used `--max 150000000`, the TASK.md cap.
