# S/PDIF transmitter on Chronium: notes

## Claimed grade: pass

The firmware produces all the signalling on pin 8: bits, biphase-mark coding, UI timing, preambles, parity, the channel-status bits and the 192-frame block. The host only splits
each message's fields into 16-bit words (audio LSB part, audio MSB part plus
V, and a "frame present" bit) and writes them into packet RAM. It computes no
parity, C bits, preambles, line coding or timing.

## Programs and instruction counts

| File | Engine | Words | Role |
|---|---|---|---|
| `spdif.pasm` | 0 | 147 (pages 0-2; `ljmp` counted as 2) | all pin writes: preambles, biphase-mark, V/U/C/P, block counter |
| `metronome.pasm` | 1 | 384 (one per UI, 3 frames) | sets flag 0 at each UI boundary: 331 UIs of 8 clocks and 53 of 9, boundary k at round(k·3125/384), exact rate |

`gen_metronome.py` regenerates `metronome.pasm`. The hand-in loads the .pasm files. It does not run the generator.

How it works:
- **Timing.** Every UI in engine 0 starts with `wait 1 flag 0`. Its pin write is
  always the second instruction after that wait, so each edge lands a fixed 3 clocks after the
  metronome's tick. At most 7 ticks of work follow each wait, so the next wait
  is always in place before its flag (UIs are at least 8 clocks).
- **Level and parity.** The line is low before every preamble. That makes the
  preambles absolute level patterns. Slot 31 forces the pin low at its middle. The
  slot-start transitions of slots 4-31 are even in number (28), so ending
  low is exactly even parity. No parity is computed.
- **Toggles.** `mov pins, ~pins` with `CTRL.LOOPBACK` (pin 8's input reads
  PIN_OUT). The middle transition is `skip !xodd` + `mov pins, ~pins`.
- **Channel status.** The CRC unit runs in 32-bit mode with zero polynomials, which makes it a 32-bit
  shift register stepped once per frame by `in null, 1`. V[15] is the C bit.
  At frame 0 (Y = 0, Z preamble) it loads bits 2 and 25. At frame 32 (Y = 160) it
  loads bits 32, 33 and 35. Y counts (192 − n) mod 192.
- **Data path.** Two words per subframe go through DMA channel 0, which runs forever over a 1024-word
  RAM ring. Each message is followed by an end-marker word (bit 0 = 0), and the next message
  overwrites it. When the firmware reads a marker at a frame start, it has just made the
  transition that starts the next slot. It then halts with the line held. The stream
  starts once 24 frames are in RAM (or in `finish()`), so the host is ahead.
- **Host words per message.** 4n data + 1 marker + 1 RAM_ADDR (+2 once to start the DMA). The
  limit is 6n + 5.

## How I checked the waveform

`check_spdif.py` is a decoder I wrote from TASK.md. It takes the `run_handin.py --trace` output and
checks:
- the stillness (≥1042 clocks, ≤1 change) before the stream
- every pulse is 1, 2 or 3 UI
- the Z/X/Y preambles, with Z on frames 0, 192, …
- a transition at every slot start
- even parity
- the audio words against the messages, plus V, U = 0, and C (bits 2, 25, 32, 33, 35)
- whole subframes and nothing after the final transition
- no other pin moving
- the average UI (ppm)
- a least-squares UI grid over 8192-UI windows (every 512 UI): the worst deviation from it

I tested it by planting errors: a flipped audio MSB and a flipped V were both reported.

Results on the model (`run_handin.py`, the judge's host-word rule):
- 12 × 1 frame
- 12 × 40 frames (480 frames, the ring wraps)
- 12 random (1-40 frames)
- 3 tiny messages
- 209 random frames

All decode with no errors: rate +0.0 ppm (−91 ppm on the 7-frame run, from rounding), worst
grid deviation 0.51 clock (limit 0.91). Host writes are within the limit every time.

`slow_run.py` repeats the run with slow host access, as a stand-in for SPI on the RTL:
- passes with 200-250 clocks per single write and 300-400 per read
- passes with burst writes (128 clocks a word)
- at 300 clocks per single write (1200 clocks a frame, against 1042 on the wire) the
  host cannot keep up. The stream then ends cleanly at the marker, but early.

## Hard, missing or unclear in the manual

- **Host speed on the RTL** (isa.md §4 gives SPI timing, but not what `bench.write` costs in the
  RTL bench). I assumed `write_burst` exists there (r5common.py says so)
  and is used for RAM_DATA at about 128 clocks a word. If the RTL bench had no burst and single
  writes cost over ~260 clocks, the stream would end early.
- **Constants**: SET takes only 0-31 (isa.md §3). I built 160, 192, 0x40, 0x2000 and 0xD000 by
  doubling (`mov x, x + x`) and bit-reversal (`mov crc, ::x`). This is not hard, just not
  mentioned in programming.md.
- **Flags** (isa.md "Event flags"): it does not say directly how many clocks pass between
  one engine's `set flag` and another's `wait 1 flag` completing. I relied on "reads the flags
  as they were before the clock" (next clock) and checked the edge spacing in the trace.
- **`mov pins, ~pins` with loopback**: I read §1 (Loopback) together with "Sources" (PINS rotated by
  IN_BASE) as meaning pin 8 reads its own PIN_OUT with no delay. The trace confirms it.
- **Decisions I was unsure of**:
  - Idle level low; the stream starts at least 3000 clocks after setup.
  - V is copied into each subframe's word, and a "frame present" bit marks valid words. I
    count both as packing the message's fields, not protocol work.
  - The jitter check uses a least-squares grid fit. The judge's fit method is not stated.
