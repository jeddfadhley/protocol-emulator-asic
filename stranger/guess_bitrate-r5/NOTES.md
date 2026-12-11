# guess_bitrate (MIDI-rate UART 8N1, 31250 baud) — notes

## Claimed grade: pass

The firmware makes every bit and all timing. The host only pushes each message
byte unchanged, one byte per TX FIFO word: n writes for an n-byte message (the
limit is n + 4). finish() makes no writes. It reads STATUS (reads are free).

## Programs

- `midi_tx.pasm`: **7 instructions** on engine 0. CLKDIV = 199, so one tick is
  200 clocks and one bit is 8 ticks = 1600 clocks exactly. The program is the
  manual's worked UART example ("Worked example: UART transmitter",
  programming.md) with one change: a `set x, 7` before the wrap, so X does not
  depend on the host's preset.
  - start bit: `set pins, 0 [7]` = 8 ticks
  - each data bit: `out pins, 1` + `jmp x--, bitloop [6]` = 8 ticks (LSB first, `OUT_RIGHT`)
  - stop bit: `set pins, 1 [5]` + `set x, 7` + the `pull` tick = 8 ticks. A
    stalled `pull` keeps the line high while the FIFO is empty.
- Pin: uio[0] (pin 0). setup() first writes PIN_SET bit 0 and then PIN_OE bit 0
  (value before drive, as section 1 advises for a glitch-free enable). The
  pull-up already holds the line high from clock 0. No pin registers are
  written after setup().

## How I checked the waveform

- I ran `stranger/kit/run_handin.py` with `--trace` on 24 messages (90 bytes).
  They included `[248,240,252]`, `[0]`, `[255]`, an 8-byte message (more than
  the 4-word FIFO) and 20 random messages of 1 to 8 bytes. The host rule was
  OK, with at most n writes per message.
- I wrote my own decoder from TASK.md, `check.py` (run it as
  `python3 check.py MSGS.json TRACE`). It checks:
  - the line is 1 at clock 0
  - every edge inside a character is exactly k × 1600 clocks after the start
    edge (it also reports the 1 % rule separately)
  - the start bit is 0 and bit cell 9 is 1
  - each start comes at least 10 bit times (−1 %) after the previous start
  - there are no stray low pulses
  - the last stop bit is finished before the recording ends
  - the decoded bytes equal the sent bytes, in order

  Result: all 90 characters decoded correctly, every edge exactly on the
  1600-clock grid, and no errors.

## Manual: what was hard, missing or unclear

- programming.md, "Assembler": `python3 -m pemu.asm --timing` fails here
  because the `pemu.timing` module is missing. I counted ticks by hand and
  then confirmed them with the trace.
- programming.md, worked example: it relies on X = 7 being preset by the host.
  It is clearer to set X in firmware. I added `set x, 7` at the start.
- isa.md 2.1 / STATUS: finish() waits until the TX level is 0, PC[4:0] = 1 (the
  `pull`) and STALLED is set. Then it runs 1600 more clocks. I took "stalled at
  the pull with an empty FIFO" to mean the last stop bit is on its last tick.
  The trace confirms it: the recording ends well after the last stop bit.
- Decision: push-pull drive (PIN_OE = 1), not open-drain. TASK.md allows either.
- Decision: one byte per FIFO word (not two bytes per word). This keeps the host
  trivial and stays within the n + 4 limit.
- Not checked here: the RTL rerun, which has no simulator in this kit. The
  firmware's timing depends only on ticks, and the host's slower SPI writes
  happen only while the line idles, so I expect the same waveform.
