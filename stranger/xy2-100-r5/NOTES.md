# XY2-100 transmitter (channel X) — notes

## Claimed grade: **pass**

The host writes one word per message, the 16-bit position word as given, to
engine 0's TX FIFO. That is 1 write, and the limit is 6. Reads are free: send()
polls STATUS for room in the FIFO, and finish() polls STATUS and PC0. The
firmware does all the protocol work: CLOCK, SYNC, the control bits 001, the
data bits sent MSB first, and the even-parity bit, which the firmware computes
on chip.

## Programs

- `xy2.pasm`: **24 instructions** (one page, origin 0, wrap 0..23,
  `.side_set 2`), engine 0, CLKDIV 0 (1 tick = 20 ns).

## How it works

- Each bit is 25 ticks (500 ns): CLOCK high for 13 ticks (260 ns), then low
  for 12 ticks (240 ns). CLOCK (pin 8) and SYNC (pin 9) are side-set pins.
  DATA (pin 10) is `set pins` for the control bits and `out pins, 1` for
  D15..D0 (shift left, MSB first).
- DATA and SYNC change on the same tick as the rising CLOCK edge. The parity
  bit's DATA changes 1 tick later, still inside the high phase. Every bit's
  DATA is stable for at least 12 ticks (240 ns) before the falling edge.
- Parity: SHIFT.CRC_OUT with CRCPOLY = 0x8000 turns the CRC unit into a
  1-bit running XOR. Each `out pins, 1` feeds it, so CRC[15] is the parity
  of D15..D0. The firmware runs `mov crc, null` at the start of each frame.
  The control bits 001 contain a single 1, so the even-parity bit is
  ~CRC[15], which `mov osr, ~crc` followed by `out pins, 1` sends.
- Between frames, the `pull` at the wrap target carries `side 3`, so CLOCK
  and SYNC rise there and stay high while the engine waits for a word. That
  rising edge ends the parity bit. If a word is already in the FIFO, the next
  frame starts on that same edge and the frames run back-to-back at an exact
  25-tick period. If not, CLOCK waits high. Bit 1's DATA (C2) is set 3 ticks
  after the pull completes, and CLOCK falls 10 ticks later.
- In setup(), the host clears pins 8-10 with PIN_CLR before it enables the
  engine. That way the first `pull side 3` makes a real rising edge even if
  the reset strap left uo_out high. The pins are not touched after setup().

## How I checked the waveform

`check.py` is my own decoder and limit checker, written from TASK.md. It reads
a `run_handin.py --trace` file and checks the following:
- the number of falling edges is exactly 20 × messages;
- every frame's control bits are 001, its parity is even, and SYNC is
  1×19 then 0;
- the decoded words equal the messages sent;
- fall-to-fall and rise-to-rise within a frame are 24–26 samples;
- low phases and the high phases of bits 2–20 are 9–16 samples (limits
  widened by one sample), and bit 1's high phase is at least 9 samples;
- DATA and SYNC never change while CLOCK is low, and are stable at least 5
  samples (100 ns) before each fall;
- CLOCK is high at the end.

Runs:
- `run_handin.py` with 47 messages: 40961, 0, 0xFFFF, 0x8000, 0x7FFF, 1, 2
  and 40 random words. 0 errors. Every in-frame period is exactly 25 clocks
  (939 rise-to-rise, 939 fall-to-fall). The host rule is OK (1 write per
  message).
- `run_handin.py` with the single message 0xA001: 0 errors.
- `edge_test.py`: uo pins forced high at start (as with the strap high), and
  gaps of 0, 3, 300, 497, 12 and 1000 clocks between messages. 0 errors.
- As a sanity check of the checker itself, I flipped one DATA sample while
  CLOCK was low. The checker reported it.

I did not run the RTL; there is none here. The manual says the model matches
the RTL on every clock.

## Hard, missing or unclear in the manual / decisions

- Bit 1's high phase: TASK.md allows the "high phase before bit 1" to be
  long, and it allows DATA and SYNC to change during the high wait. So I put
  C2 on DATA 3 ticks after the pull completes, 200 ns before the fall, instead
  of at the rising edge itself. Rise-to-rise across a frame boundary is
  25 clocks when frames run back-to-back.
- isa.md 2.3 (CRC unit) describes CRC_OUT for `OUT dst, 1` and says nothing
  about using it for parity. I took it that a 1-bit polynomial (0x8000) gives
  parity, and confirmed it in the model's `crc_feed` path: `out` with
  n = 1 feeds any destination.
- isa.md 2.1 / register map: whether PC reads as the next instruction during
  a delay. I assumed it may, which would make PC0 read 0 during the last
  nop's delay. So finish() runs 40 more clocks after it sees FIFO empty and
  PC0 = 0, to let the frame-ending rising edge land.
- Section 1, reset strap: the bench's strap level is unknown, so setup()
  clears pins 8-10 itself before starting (see above).
- programming.md says "`.side_set n` ... delay field shrinks to 5 - n bits";
  with 2 side-set bits the maximum delay is 7. That is why each high and low
  phase takes two instructions.
