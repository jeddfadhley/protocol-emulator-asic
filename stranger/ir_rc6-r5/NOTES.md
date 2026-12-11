# ir_rc6 — Philips RC-6 mode 0 transmitter on Chronium

## Claimed grade: **pass**

The firmware does all of the protocol work: the leader, start bit, mode bits 000, the
double-length trailer (toggle), bi-phase coding of the 16 address and command bits, all
timing, and the gap between frames that keeps the frame repetition at least 240 t.
The host only pushes the fields: 2 TX-FIFO words per message (limit 7): `toggle` (0/1)
and `address << 8 | command`. `finish()` makes no writes; it only reads.

## Programs

| File | Instructions | Engine |
|---|---|---|
| `rc6_tx.pasm` | 26 words (one page, origin 0) | engine 0, CLKDIV 1388 |

- Pin 8 (`uo_out[0]`) through `SET_BASE = OUT_BASE = 8`, count 1. High = mark.
  `setup()` clears pin 8 with `PIN_CLR`, so the line is low before the engine starts.
- Tick = 1389 clocks; 16 ticks = 1 t = 22,224 clocks (nominal 22,222.2: +0.008 %).
  Every half bit is exactly 16 ticks, counted instruction by instruction in the source.
  The data loop is `out x,1` / `mov pins,x [15]` / `mov pins,~x [13]` / `jmp !osre`; the
  OSR count ends the loop after 16 bits (no autopull).
- Frame = 832 ticks = 52 t. After it the firmware idles low for 3,040 ticks, then
  pulls the next message: period = 3,875 ticks = 242.2 t = 107.65 ms, signal-free time
  190.2 t. If the host is late, the line just stays low longer (allowed).
- Engine timing does not depend on host traffic: the only stall is the `pull` before the
  leader (isa.md 2.1, "What can move an output edge": FIFO pushes and register reads
  move nothing).

## How I checked the waveform

1. `stranger/kit/run_handin.py ir_rc6 .tmp/m.json --trace .tmp/t.txt` with 8 messages
   (the example {0,12,1} twice as a held key, all ones 255/255/0, all zeros 0/0/0,
   0xAA/0x55/1 and 3 random). Host rule: OK, 2 writes per send, 0 in finish.
2. `check_rc6.py` (in this folder; written from TASK.md only, not from the firmware)
   cuts the pin-8 trace into frames, rounds every mark/space to whole t and checks each
   within ±10 %, decodes leader, start bit, mode bits, trailer and the 16 bits by
   bi-phase, compares with the messages, and checks signal-free time ≥ 6 t −10 % and
   repetition ≥ 240 t −10 %. Result: 8/8 frames correct, each 52.004 t, worst run error
   0.008 %, free time 190.2 t, repetition 242.207 t (107.647 ms), line low at both ends.
3. Checked the checker: moving one edge by 3,000 clocks and changing an expected toggle
   are both reported as errors.

Not checked here: the RTL (not available). The model is said to match it on every clock.

## Decisions (no one to ask)

- **Frame period**: aimed at 242 t, just above the nominal 240 t rather than near the
  −10 % limit, so no rounding can bring it under the nominal value.
- **Gap placement**: the gap comes after each frame, in firmware. `finish()` returns as
  soon as the last frame is complete (TX FIFO empty and PC in the post-frame gap
  code, PC 22–25), not after the gap, to keep the trace short.
- **Host words**: toggle in its own word, address and command packed in one 16-bit
  word (the fields as given, "split into bytes or words as you like").
  `send()` polls STATUS (free reads) so it never overfills the 4-word FIFO.
- **Toggle bit sent exactly as given**, no toggling by firmware or host.
- **Trailer**: 1 = mark 2t then space 2t, 0 = space 2t then mark 2t (same phase as the
  normal bits, as TASK.md says).
- **Run time**: each message takes ~5.38 M clocks (the 240 t repetition makes this
  unavoidable); the default 50 M-clock cap of the runner fits about 9 messages.

## What was hard, missing or unclear in the manual

- isa.md "Engine block offsets": the width of `CLKDIV` is not stated (it says only "tick
  every CLKDIV+1 clocks"). I assumed the full 16-bit register; the model accepts 1388.
- isa.md "MOV destinations": `mov pins, ~x` writes `OUT_COUNT` bits; I relied on that to
  drive only pin 8 with the inverted bit 0. It worked but an example would help.
- isa.md register map, `PC0`: it is not said whether the reported PC is relative to
  `ORIGIN` or the absolute fetch address. I used origin 0, so it does not matter here.
- isa.md "Sources": `PINS` as a MOV/IN source reads the inputs, not what the chip drives
  (pin 8 input is `ui_in[0]`), so an output cannot be toggled by reading it back; I kept
  the bit in X instead. Stated only indirectly.
- programming.md: the example programs and the `--timing` table it cites are not in this
  copy; the instruction table and the UART example were enough.
- `python3 -m pemu.asm` must be run from `sw/` (programming.md says so; easy to miss).
