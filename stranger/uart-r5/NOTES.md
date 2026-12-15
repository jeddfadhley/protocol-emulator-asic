# UART 8N1 transmitter (115200 bit/s, pin 8) on Chronium — notes

## Claimed grade: **pass**

The firmware makes every bit and all the timing: start element, 8 data bits
LSB first, stop element. The host does no protocol work. In `send()` it pushes
each message byte as one TX FIFO word (n writes for an n-byte message; the
limit is n + 4). It reads STATUS, which is free, to wait when the 4-word FIFO
is full. `finish()` makes no writes: it polls STATUS until the FIFO is empty
and the engine is stalled on its `pull` again.

## Programs

| File | Instructions | Engine | Config |
|---|---|---|---|
| `uart_tx.pasm` | 6 | 0 | CLKDIV 61 (62 clocks/tick), out_base = set_base = 8, set_count 1, out_count 1, OUT_RIGHT (LSB first), X = 7 at start |

One bit is 7 ticks × 62 clocks = **434 clocks exactly**, which is 115,207 bit/s
(+0.006 % of nominal). Every unit is an exact multiple of 434: the start
element is `set pins,0 [6]` (7 ticks); each data bit is `out pins,1` (1 tick)
plus `jmp x--,bitloop [5]` (6 ticks); the stop element is `set pins,1 [4]`
(5 ticks) plus `set x,7` (1 tick) plus at least 1 tick of `pull`, so at
least 7 ticks. Characters go back to back while the FIFO has data. When it
is empty the line rests at mark, stalled on `pull`. In `setup()` the host
writes PIN_SET to raise pin 8 (it may be low out of reset), loads the program
and configures the engine, enables it, and then idles 1000 clocks, so at
least 1136 clocks of mark come before the first start element.

## How I checked the waveform

- `check.py` is my own decoder and limit checker, written from TASK.md. It
  finds each falling edge from mark and searches for a Tb in
  [429.7, 445.2] such that every change up to 9 Tb (+2) lies within 2 clocks
  of k·Tb and the line is mark at 9 Tb. It then samples the bits at mid-unit,
  LSB first. It also checks that the stop element lasts at least
  429.7 − 2 clocks before the next start or the end, that there is at least
  that much idle mark before the first start, and that the recording ends at
  mark. Finally it compares the decoded bytes with the messages' bytes.
- I ran it on `run_handin.py` traces (`--tail 10000`, as the judge does) for
  three random sets of 13 messages (`mkmsgs.py`, seeds 1–3; 200–212 bytes
  each, with 1-byte and 32-byte messages, 0x00, 0xFF and 0xAA runs) and on a
  single `[0]` message. Result: all OK; the host rule was OK every time
  (n writes for n bytes, 0 in finish); about 0.93 M clocks for 212 bytes.
  Every pin run after setup is an exact multiple of 434 clocks.
- I checked the checker itself: it fails a trace with one edge moved by 5
  clocks, and a trace with a character missing.
- I have not run it on the RTL (there is no RTL here). The manual says the
  model matches the RTL clock for clock. Nothing in the design depends on
  host timing, apart from the FIFO not running dry inside a message. If it
  did run dry, that would only add idle mark between characters, which the
  task allows.

## What was hard, missing or unclear

- **TASK.md, timing limits:** the rule does not say how a checker should
  pick Tb when few edges constrain it. With bit 7 = 0, the smallest fitting
  Tb (429.7) put "9 Tb" before the real stop edge, and my first checker
  flagged a false error. I decided that the stop edge at 9 Tb belongs in the
  fit. With an exact 434-clock bit, any reasonable reading passes.
- **programming.md, "Worked example":** it says the host configures
  `out_right`, but not that `pull` loads a full 16-bit word, of which only the
  low 8 bits are sent. That follows from isa.md 2.4. I push one byte per
  word, zero-extended.
- **isa.md, register map, STATUS:** the PC is split ([4:0] and [15]). To
  detect "stalled at word 0" I test `s & 0x801F == 0` together with STALLED
  (bit 11).
- **Environment, not the manual:** shell heredocs could not be used here
  (no temp file), so I wrote the files directly.
- **Decided, unsure:** reset leaves pin 8 at the reset-strap level. I
  raise it with PIN_SET in `setup()`, which TASK.md allows ("may be low out
  of reset and then raised in setup").
