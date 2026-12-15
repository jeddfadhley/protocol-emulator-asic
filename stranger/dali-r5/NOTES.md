# DALI forward-frame transmitter on Chronium — notes

## Claimed grade: pass

The host passes only the two fields, packed as one 16-bit word
`(address << 8) | data` (1 host write per message; the limit is 6). The
firmware makes everything else: the start bit, the bi-phase half-bits MSB
first, the stop condition and the settling time. setup() sets pin 8 high
with PIN_SET, loads and starts engine 0. send() polls STATUS (reads are free)
and pushes the word once the TX FIFO has room. finish() (0 writes) polls
until the TX FIFO is empty and engine 0's PC is back at `pull`. At that point
the last frame and the 16.7 ms of idle after it are on the wire.

## Programs

- `dali_tx.pasm`: **11 instructions** (engine 0, origin 0, wrap 0..10).

Timing: CLKDIV = 2603, so one tick is 2604 clocks (52.08 us). A half-bit is
8 ticks = 20832 clocks = **416.64 us** (spec 400.0–433.3) and a double
half-bit is 833.28 us (spec 800.0–866.7). Every path through the program
was counted to give exactly 8 ticks per half-bit (see the comments in the
.pasm). Settling/idle: `set pins,1` + `set x,31` + 32 × `jmp x-- [9]` gives
at least 322 ticks = 16.77 ms of high before every frame's start bit,
including the first one. That is more than 13.5 ms and 2.4 ms. A frame is
17 bits = 14.17 ms, so 12 messages take about 0.37 s of the 1.0 s budget.

## How I checked the waveform

- I ran `stranger/kit/run_handin.py dali .tmp/m.json --trace .tmp/t.txt` with 12
  messages, including the edge cases 0x00/0x00, 0xFF/0xFF, 0xAA/0x55,
  0x55/0xAA, (254,128), (1,0x80) and random ones.
- `stranger/dali/check.py` is my own decoder, written from TASK.md. It
  takes pin 8 (trace bit 8) and splits the trace into level runs. A high
  run longer than 1 ms ends a frame. Each run must be a half-bit or a
  double half-bit, and no low run may be longer than 866.7 us. It also
  checks the idle before each frame (2.4 ms before the first, 13.5 ms
  between frames). It then decodes the bi-phase pairs (01 = 1, 10 = 0),
  checks that there are 17 bits with start bit 1, and compares the address
  and data bytes with the messages.
- The idle after the last frame: finish() returns only after the 16.7 ms
  settle loop, so it is well past 2.4 ms before the runner's tail.

Results (12 messages, model):
- The runner sent 1 host write per message (limit 6) and 0 in finish().
  Host rule: OK. The run took 19,410,426 clocks (0.39 s, limit 1.0 s).
- check.py decoded 12 of 12 frames, all equal to the messages. PASS.
- Level lengths, measured from the trace: every low and every in-frame
  high is 20832 clocks (416.64 us) or 41664 clocks (833.28 us). The
  idle before the first falling edge is 16.87 ms. Between frames there
  is at least 16.82 ms of high. After the last edge the trace runs on
  for 16.3 ms (to the end of the 1000-clock tail).
- Pin 8 is low only on clock 0 (from reset). setup()'s PIN_SET makes it
  high from clock 1, long before the first frame, as TASK.md allows.

## Manual: what was hard, missing or unclear

- isa.md §4 (engine block table): the width of `CLKDIV` is not stated.
  The table says only "tick every CLKDIV+1 clocks". I needed 2603, more
  than 8 bits. I took it as a 16-bit register (every host register is 16
  bits wide, and the model stores the whole written value). If the RTL
  had only an 8-bit divider, the timing would be wrong. The firmware
  would then need CLKDIV ≤ 255 and delay loops, so this is my main
  uncertainty.
- isa.md §3 / programming.md: the delay field is at most 31 with no
  side-set. A DALI half-bit is 20833 clocks, so the timing has to come
  from a large divider (or from loops). The manual does not say which
  divider values are allowed.
- programming.md "Host side": `start_writes`, `PIN_SET` and `EngineConfig`
  are documented by example only. I read `sw/pemu/host.py` for the field
  names.
- isa.md §1: pin 8 = `uo_out[0]` is always driven and starts at the reset
  strap level. setup() writes PIN_SET bit 8 before the engine starts, and
  the firmware's first instruction drives it high too.
- My decision: the "first edge" of a frame (for settling) is the start
  bit's falling edge. After a frame ending in a 0 bit, the final low
  half lasts exactly one half-bit and then the firmware returns the line
  high. After a frame ending in a 1 bit, the line simply stays high.
