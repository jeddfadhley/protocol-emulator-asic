# I2C controller (write transfers) on Chronium: notes

## Claimed grade: pass

All protocol signalling comes from the firmware. The host passes only the
message's fields, as plain values: `len(data)`, `addr`, then each data byte,
one 16-bit FIFO word each. That is len(data) + 2 writes, against a limit of
len(data) + 5. The firmware builds the address byte (`addr << 1 | 0`, R/W =
0), inverts bits for open-drain drive, and makes START, the bits, ACK
release, STOP and every timing.

**One caveat, from the task's arithmetic, not from the chip.** At the
fastest legal rate (exactly 100 kHz, which the firmware runs at), one byte
takes 90 µs. Fourteen messages of 64 data bytes are 14 × 65 × 9 = 8,190
bits, or 81.9 ms, before any START, STOP or tBUF time. That is more than the
80 ms (4,000,000-clock) run limit. No Standard-mode controller can send that
case in time. My run of it takes 4,113,500 clocks; it is cut off at the
limit, and the 13 transfers sent before that decode correctly. A run fits
when the 14 messages average about 61 data bytes or fewer. Each message
costs 4,500 × (len + 1) + about 1,320 clocks, plus the 20,000-clock tail. A
random draw from 0 to 64 bytes (mean 32) fits easily. Two seeds that each
had several 64-byte messages took 2.05 M and 1.96 M clocks.

## Programs

| File | Instructions | Engine |
|---|---|---|
| `i2c_write.pasm` | 24 | engine 0, CLKDIV 19 (1 tick = 20 clocks = 400 ns) |

Setup:
- SCL is pin 0, driven by 1-bit side-set with `pindirs`.
- SDA is pin 1, driven by `out pindirs, 1` and `set pindirs`. OUT_BASE = SET_BASE = 1, count 1.
- PIN_OUT[1:0] = 0, so a line is only ever pulled low (OE = 1) or released (OE = 0). Nothing drives high.

Timing (all from tick counts):
- Each bit: SCL low for 13 ticks (5.2 µs) and high for 12 ticks (4.8 µs), a 10.0 µs period. Bytes and the ACK clock follow each other with no gap, so the period is the same at byte boundaries.
- tHD;STA = 12 ticks (4.8 µs).
- tSU;STO = 12 ticks (4.8 µs).
- tBUF is at least 16 ticks (6.4 µs), plus the next message's set-up instructions.
- SDA changes on the same clock as SCL falls (tHD;DAT = 0, which TASK.md allows). That gives tVD;DAT = 0 and tSU;DAT = 5.2 µs.
- In the ACK clock, SDA is released on the SCL fall. The next byte is pulled during the ACK clock's low phase, after SDA is released. If the host is late, the stall only makes SCL low longer and moves no SDA edge.
- STOP is standard: after the last ACK clock falls, SDA is pulled low on that fall, SCL rises, and 4.8 µs later SDA rises.

`finish()` polls engine 0's STATUS and PC0 (reads are free; no writes). It
returns when the TX FIFO is empty and the engine is stalled on its first
`pull` (PC 0), which the engine reaches only after the last STOP and 6.4 µs
of tBUF.

## How I checked the waveform

1. `stranger/kit/run_handin.py i2c … --trace` on the reference model. Host
   rule OK: every send used len + 2 writes, finish used 0. I read the edge
   list for `{addr 0x50, data [00 FF 80]}` by hand:
   - START, then the first SCL fall 240 clocks later;
   - SCL low for 260 clocks, high for 240;
   - address byte 0xA0, then the bytes 00, FF, 80;
   - STOP.

   The kit runner attaches no target, so SDA stays high in its ACK slots.
2. `stranger/i2c/check.py` is my own checker, written from TASK.md. It
   runs the hand-in through the kit's `r5common.run`, the same path and
   host-word rule as the judge. It adds a target model that does what
   TASK.md describes: it pulls SDA 300 ns after the fall that ends bit 8 and
   releases it 300 ns after the fall that ends bit 9. It records SCL and
   SDA on every clock. Then it decodes and checks:
   - START and STOP; the bytes against the messages; the ACKs;
   - one transfer per message, with no repeated START and no SCL pulse outside START..STOP;
   - no SDA change while SCL is high or on an SCL rising clock;
   - rise-to-rise and fall-to-fall periods of at least 500 clocks, tLOW, tHIGH, tHD;STA, tSU;DAT, tVD;DAT, tSU;STO and tBUF;
   - idle lines at the start and end, and in the last 20,000 clocks;
   - the 4 M clock cap.

   Results: 11 random 14-message sets (seeds 1–11), plus an edge set
   (addresses 0x08 and 0x77, an empty message, data 00/FF/80/01, a 64-byte
   message), all pass with a mean SCL period of 10.000 µs. A mutant with SCL
   high one tick shorter was caught (period 480 clocks). The all-64-byte
   case fails only on the clock cap, as described above.

I could not run the RTL. The design does not read any input pin and has no
data-dependent timing, so per the manual it should match the model clock
for clock.

## What was hard, missing or unclear in the manual

- **programming.md, "Assembler":** `python3 -m pemu.asm --timing` fails with
  `ModuleNotFoundError: pemu.timing` in this copy. I counted ticks by hand
  and checked them on the trace instead.
- **programming.md, "Example programs":** it names `i2c_master.pasm`, which
  is not here. It wasn't needed; the "Open-drain" tip and isa.md §1 were
  enough.
- **isa.md §3, "MOV destinations":** `mov osr, …` sets the OSR count to 0
  (full). That is stated, but only in one terse line. I relied on it, so
  that `out null, 8` after `mov osr, ~osr` leaves the byte in OSR[15:8].
- **isa.md §2.1 and "Pin writes":** the manual doesn't say directly that a
  side-set and the instruction's own `out pindirs` on another pin land on
  the same clock edge. The trace shows they do (SCL fall and SDA change on
  the same clock).
- **Side-set with `pindirs`:** 1 means "drive", from PIN_OE's "1 = drive"
  (§1). So in my source, `side 1` means SCL low, which reads backwards.
- **Kit:** `run_handin.py` attaches no target model, so ACKs never show
  locally. I wrote my own target in `check.py`.

## Decisions I was unsure of

- **SDA changes on the same clock as SCL falls, rather than a tick later.**
  TASK.md explicitly allows it. It also avoids a 100 ns SDA glitch after
  each ACK: the target releases SDA 300 ns after the fall, and a later
  change of ours would follow that release.
- **Exactly 100 kHz (period 500 clocks, at the limit, not over it).** The
  clock budget leaves no room to run slower. The margins are in tLOW
  (5.2 µs against 4.7 µs) and tHIGH (4.8 µs against 4.0 µs).
- **The host sends `len(data)` as a word.** It is a field of the message,
  not protocol work. The address goes as the plain 7-bit value; the
  firmware shifts it and adds R/W.
- **NACK is not handled** (TASK.md says it need not be). The firmware
  releases SDA for the 9th clock and does not sample it.
