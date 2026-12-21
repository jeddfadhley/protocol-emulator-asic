# f04b TURNSTILE sender: notes

**Claimed grade: pass.** The host pushes only values: `len(data)`, `addr`, then
one word per data byte (n + 2 words; the limit is n + 5). The firmware builds
H, the check byte, bit order, stuffing, F/R steps, opening and closing turns,
parking, the gap and all timing.

## Programs

| File | Engine | Instructions |
|---|---|---|
| `tx.pasm` | 0 | 122 words: 78 instructions + 44 `nop` padding (never executed) that put the bit loop on page 1 |
| `tick.pasm` | 1 | 2 (sets event flag 0 every 50 clocks) |

## How it works

- Pins 0-3 hold the ring A, B, ~A, ~B. F rotates it left, R rotates it right.
  The firmware reads the pins, rotates in the ISR, waits for flag 0, writes
  back. Pins 2 and 3 are driven only as this state; the task does not judge them.
- Every edge is the instruction after `wait 1 flag 0`, so all edges sit on
  engine 1's 50-clock grid as long as each path between waits is under 50 ticks.
- `out pc, 1` on page 1 branches on the data bit without a scratch register.
- Flags 1 and 2 count zeros for stuffing, flag 3 marks the check byte.
- Check: `in x,8; in x,8; in null,7` gives rotl8(c) in the low 8 bits, then add.
- Gap: at least 32 us of ticks before each opening turn. The FIFO fills in this
  time, so the frame does not depend on host speed.

## How I checked

`check.sh` (at most 4 parallel jobs) uses `check.py`, a strict decoder I wrote
from TASK.md, on `run_tx.py --trace` output:
- the example in TASK.md: all 36 wire states match its list;
- 14 random sets of 16 messages (0 to 15 bytes, data biased to 0x00/0xFF in some),
  and 8 messages of 15 x 0xFF (least stuffing, so fastest use of host words);
- each set again with every host access costing 220 clocks (0xFF set also 260),
  my model of the RTL run's SPI host. I could not run the RTL itself.

Edge spacing is always exactly 50 samples, the smallest gap is over 1,590
samples, all four parking lengths occur, and the host rule and ablation rule
are OK. The decoder and firmware share one author, so a common misreading of the
spec is only excluded by the worked example.

## Unavailable features

- CRC register, as a spare scratch register: I would have kept the check or a
  bit there. Instead `out pc, 1`, the event flags and pins 2-3 hold state.
  (The CRC unit itself cannot compute this add-and-rotate check.)
- Packet RAM + DMA, to buffer a whole frame against a slow host. Instead
  the 4-word FIFO, prefilled during the gap.
- Timeouts, line decoder and late pin writes: no use here.

## Manual: hard, missing or unclear

- isa.md 3 / programming.md "Syntax": `out pc, n` as a branch table is only
  implied, and there is no alignment directive, so it costs `nop` padding.
- isa.md section 1: reading back one's own GPIO outputs without loopback takes
  the 2-clock synchronizer; I inferred this and left 5 ticks or more.
- isa.md 2.4: whether bits above the 8th matter in an 8-bit OSR word with
  `pull_thresh` 8 follows from the count rule, but is not said.

## Decided unsure

- Driving pins 2 and 3 as state: allowed, as I read "No other pin is judged".
- Sending `len(data)` as a host word: it is a value of the message, not framing;
  the firmware packs it into H.
