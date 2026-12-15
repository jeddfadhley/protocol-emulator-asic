# Examiner notes: xy2-100

## Spec relied on
No network, so this is the public XY2-100 description as I know it: the GSI
Lumonics / General Scanning "XY2-100" standard, republished at
http://www.newson.be/doc.php?id=XY2-100 (the URL the decoder's docstring
names) and in many galvo-controller manuals. TASK.md and hidden.py cite these parts:
- [sig] Signals: CLOCK, SYNC, CHANNEL1/2/3 (X, Y, Z), STATUS, all RS-422.
- [clk] CLOCK is 2 MHz, 20 bits per frame, so frames run at 100 kHz (10 us).
- [edge] The controller changes DATA and SYNC on the rising CLOCK edge. The
  servo latches them on the falling edge.
- [sync] SYNC is high for bits 1-19 and low for bit 20 (the parity bit).
- [frame] 16-bit frame: C2 C1 C0 = 0 0 1, D15..D0 MSB first, then even parity
  over all 20 bits.

## Settings
- Standard 16-bit XY2-100 position frames at 2 MHz. This is what nearly every
  XY2-100 device uses. I left out the 18-bit "E" variant: the decoder at the
  pinned commit decodes it wrongly (it shifts only bits[3:19], 16 bits, into an
  18-bit value), so the texts would not show the real value. I also left out
  the 111 "command" frames: they are a vendor extension, and I do not know a
  public spec for them.
- One axis only (DATA = channel X), because the decoder reads a single data
  line. STATUS (the servo's reply) is optional in the decoder and not used,
  so there is no peers().
- Pins: CLOCK 8 = uo_out[0], SYNC 9 = uo_out[1], DATA 10 = uo_out[2]. All three
  are driven only by the controller, so they go on uo pins. The lines are
  single-ended (the true side of each RS-422 pair).
- Clock: 50 MHz. A frame is 500 clocks, far below the 40 M limit. 500 ns is 25
  clocks, so the phases are 12/13 or 13/12 (or 12.5 with `late` edges).

## Annotation class
`position`. It shows the 16 position bits, so it carries the whole message.
The decoder prints the word as two's complement (`pos - 65536` when >= 32768).
expected() does the same. The message is the raw wire word 0..65535 (the spec
treats it as an unsigned scale with 0x8000 at the centre). TASK.md describes the
message only as the raw wire word, not how it is displayed.

## Messages
12 messages. Five are drawn without repeats from {0x0000, 0xFFFF, 0x8000,
0x7FFF, 0x0001, 0xAAAA, 0x5555}: both ends, the sign boundary, the LSB, and
alternating bits. The other seven are random 16-bit values, then the whole list
is shuffled. Payload is 16 bits per message, so the host may write 6 words.

## Idle between messages (decision)
In a running system XY2-100 frames go back-to-back and the clock never stops.
Here, a frame is sent only when a message arrives, so I had to define the idle
state. I chose: CLOCK waits HIGH between frames, and back-to-back frames are
also allowed. Reasons:
- Each bit runs from rising edge to rising edge. The rising edge that ends the
  parity bit is the same edge that would start the next frame's bit 1. If CLOCK
  pauses high after it, nothing else changes: no extra pulses, and the decoder
  closes the last frame.
- An idle-low clock would need an extra rising edge after each frame. The
  falling edge after it would then be latched as a stray bit.
- Repeating the last position (what real controllers do) would make the number
  of frames depend on timing, so the expected texts could not be fixed in advance.
A rising edge must also come before the first frame. Without it the decoder has
no start for bit 1 and would see only 19 bits. The uo pins leave reset at the
`ui_in[7]` strap level, which may be high. So limits() ignores everything before
the first rising edge of CLOCK, including a falling edge from a high reset level.

## Limits (all in limits(); the decoder checks no timing)
- [frame]/[sync] Exactly 20 falling edges per message, and SYNC latched as
  1 x19 then 0 in every frame. Without this check, extra pulses could slip past
  the decoder.
- [clk] Within a frame, every period (falling-to-falling and rising-to-rising)
  is 490-510 ns. The low phase of every bit, and the high phase of bits 2-20,
  is 200-300 ns. The high phase before bit 1 must be >= 200 ns and has no upper
  limit (that is the idle wait).
  **Unsure:** the spec gives 2 MHz and a 50 % clock but, as far as I know, no
  tolerance. I chose +-2 % on the period (a loose crystal/divider tolerance;
  the servo's 100 kHz control loop relies on the frame rate) and 40-60 % duty.
  Each measured interval also gets one 20 ns sample of quantization, so the
  limits in clocks are periods 24-26 and phases 9-16. An exact 25-clock clock
  with any 12/13 split passes. A wrong divider (24 or 26 clocks is +-4 %, still
  inside after quantization) fails only from 27/23 clocks onwards.
- [edge] DATA and SYNC must not change while CLOCK is low, and must be stable
  >= 100 ns before each falling edge. The spec says they change at the rising
  edge. I accept any time in the high phase up to 100 ns before the fall, which
  leaves the receiver about 100 ns of setup.
  **Unsure:** the spec states no numeric setup time; 100 ns is my choice.

## MAX_CLOCKS / TAIL_CLOCKS
- MAX_CLOCKS = 2,000,000. Frames take 12 x 500 = 6,000 clocks. Host writes
  take at least 128 clocks each (isa.md), so 6 per message is under about
  1,000 clocks. A correct hand-in needs well under 100,000 clocks, so this is
  more than 20x margin.
- TAIL_CLOCKS = 10,000. The last frame is closed by the rising edge 250 ns after
  its last falling edge. 10,000 clocks also covers a finish() that returns up to
  a whole frame early.

## Broken waveforms (each FAILs in the selftest)
- `lsb_first`: D0..D15 sent LSB first (parity still correct). Wrong texts.
- `odd_parity`: odd parity instead of even. The decoder warns of a parity error.
- `clock_2m5`: divider of 20 clocks (2.5 MHz). Fails the period limit.
- `data_on_falling`: DATA/SYNC updated at the falling (latch) edge. The decoder
  still reads the right values, because it samples at that same clock. Only the
  [edge] limit catches it.
- `sync_first_bit`: the SYNC pulse sits on bit 1 instead of bit 20. Frames are
  misframed and no positions are decoded.

## Other checks done
A scratch script (.tmp/variants.py) confirmed that these also pass: a trace
whose CLOCK starts high at sample 0 (strap high) and drops before its first
rising edge, and 13/12 phases.
