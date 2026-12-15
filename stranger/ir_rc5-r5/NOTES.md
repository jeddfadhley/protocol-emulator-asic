# RC-5 (extended) transmitter on Chronium: notes

## Claimed grade

**pass.** The firmware does all the protocol work: the idle gap before every
frame, S1, S2 = NOT command bit 6, the toggle, the frame order, the
Manchester coding and all timing. For each message the host pushes the
message's three fields exactly as given, as 3 words (command, toggle,
address). The limit is ceil(13/8) + 4 = 6. `finish()` writes nothing and
only polls (reads are free).

## Programs

| File | Instructions |
|---|---|
| `rc5_tx.pasm` (engine 0) | 28 words (wrap 1..27) |

Configuration: CLKDIV = 1388, so one tick is 1389 clocks = 27.78 us, one
period of 36 kHz. OUT_BASE = SET_BASE = 8 (uo_out[0]),
OUT_COUNT = SET_COUNT = 1, MSB-first shifts, no autopull or autopush.

- Half bit = 32 ticks = 44,448 clocks = 888.96 us (+0.007 %). Bit =
  1777.9 us. The `mov pins, ~x [31]` and `mov pins, x [29]` + `jmp` + `out`
  pair makes each half exactly 32 ticks, on every path.
- Gap: a nested delay loop of 3,251 ticks (about 90.3 ms, 50.8 bit times)
  runs before every frame, including the first. So the line is idle high
  ≥ 84.44 ms before the first S1, and S1 middles are ≥ 3,251 + 896 + build
  ticks apart, about 115.5 ms ≥ 108.09 ms. If the host is late the gap is
  longer, which TASK.md allows.
- Frame build: `pull` command → Y. Then S1 = 1 and S2 = ~C6 go into the
  ISR (`out null,9; out x,1; mov x,~x; in x,1`). Then `pull` toggle →
  `in osr,1`, `pull` address → `in osr,5`, then `in y,6` (C5..C0) and
  `in null,2`. Finally `mov osr, isr` and 14 bits are shifted out MSB first.
- After the last bit, `set pins, 1` comes 32 ticks after its mid-bit edge,
  which is the line's return to idle. If the last bit was a 1 this is a
  rising edge; if it was a 0 the pin is already high and nothing changes.

Host: `setup()` loads the program and config, sets PIN_SET bit 8 (idle
high), then enables and restarts engine 0. The firmware's first instruction
also sets the pin high. `send()` polls STATUS until the TX FIFO is empty,
which means the firmware has taken the previous message, then pushes 3
words. `finish()` polls until the TX FIFO is empty and PC0 is in the gap
loop (words 1-4). That is only true after the last frame's `set pins, 1`.

## How I checked the waveform

I wrote `check_rc5.py`, an RC-5 decoder and limit checker based only on
TASK.md. It reads pin 8 from a `run_handin.py --trace` file and does the
following:

- splits the edges into frames;
- checks that every interval inside a frame is 888.9 or 1777.8 us ± 5 %;
- decodes the Manchester bits (low after the mid-bit edge = 1);
- compares S1, S2, T, A4..A0 and C5..C0 with the message;
- checks the idle lead-in (from the pin first going high to the start of
  S1) against 84.44 ms;
- checks the S1-to-S1 spacing against 108.09 ms;
- checks that the last edge comes before finish() returns, or at most
  5 ms after.

Run: `run_handin.py ir_rc5 tmp/msgs.json` with 8 messages. Five are edge
cases: the TASK.md example (5/53/1), 0/0/0, 31/127/1, 31/64/0 (S2 = 0) and
0/63/1. Three are random.

- Host rule: OK, 3 writes per send (limit 6), 0 in finish. 46.3 M clocks
  in total.
- Checker: **OK**. All 8 frames decode exactly.
- Only two interval lengths occur inside frames: 44,448 clocks (888.96 us,
  147 times) and 88,896 clocks (1777.92 us, 33 times).
- Lead-in 90.87 ms (≥ 84.44). S1-to-S1 115.73 ms (≥ 108.09).
- The last edge is 0.9 ms before finish() returns.
- Only pin 8 ever changes.

The checker also caught a real bug in my first version: I had swapped the
halves, sending 0 as high-low. It decoded every frame wrong.

What I did not check: the RTL. TASK.md says the model matches it clock for
clock.

## Manual: hard, missing or unclear

- The width of `CLKDIV` is not stated in the engine block table
  (isa.md section 4, "Engine block offsets"). I relied on the model storing
  the 16-bit write as is (`model.py`: `e.clkdiv = wdata`). 1388 fits in 11
  bits, so any width of 11 or more is fine.
- The `PC0` register (0x76) is "the engine's 9-bit PC". It is not stated
  whether that value includes ORIGIN. I load at ORIGIN 0, so the two are
  the same.
- programming.md lists `sw/programs/*.pasm` examples and `timing-table.md`,
  which are not in this copy. The UART example and the ISA were enough.
- The reset strap: on this bench `ui_in[7]` is low during reset, so pin 8
  starts low. TASK.md says that low level is ignored until setup() drives
  it high. I count the 84.44 ms lead-in from the PIN_SET write in setup().

## Decisions I was unsure of

- Host words: I send command, toggle and address as three separate words,
  each its field's raw value. TASK.md says "split into bytes or words as you
  like". S2, the frame order and every bit position are computed on chip.
- The gap comes before every frame, not only between frames. So frame 1
  also starts ≥ 88.9 ms after setup, even though only the first frame needs
  the 84.44 ms lead-in. It costs time but keeps one code path. 8 messages
  take about 8 × 116 ms ≈ 0.93 s ≈ 47 M clocks, well within 120 M.
