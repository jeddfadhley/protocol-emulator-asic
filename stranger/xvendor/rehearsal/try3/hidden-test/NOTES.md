# Examiner notes: wiegand (receive round)

## Sources
- SIA AC-01-1996.10, "Access Control Standard Protocol for the 26-Bit Wiegand
  Reader Interface" (Security Industry Association). Used: the signal description
  (DATA0/DATA1, pulled-up open-collector lines, a 0 is a low pulse on DATA0, a 1 a
  low pulse on DATA1, never both), the timing table (pulse width Tpw 20-100 us,
  pulse interval Tpi 200 us-20 ms) and the 26-bit format (even parity over bits
  2-13, 8-bit facility code, 16-bit card number, odd parity over bits 14-25).
  Written from memory with no network: I cite the parts by name, not by section
  number, because I cannot check the numbering offline.
- HID's published card-format descriptions (H10301 26-bit, H10304 37-bit: parity +
  16-bit facility + 19-bit card + parity, halves sharing bit 19) and HID keypad
  output modes (4-bit key burst; 8-bit burst = complement nibble then key nibble).
  The 34-bit format (16-bit facility + 16-bit card, parity over 16-bit halves) is
  the common generic one. These only shape the bit strings; the receiver returns
  raw bits, so a mistake here would not change what the receiver must do.
- Wikipedia "Wiegand interface" as the overview link.

## Settings
- Decoder options: `active = low` (Wiegand lines are pulled up and pulsed low),
  `bitwidth_ms = 32`. The decoder ends a bit `bitwidth` after its leading edge and
  calls a frame finished if the lines are idle then; it calls a frame invalid if a
  pulse is still low then. So it needs Tpi max (20 ms) < bitwidth < shortest gap
  between frames. 32 is the only option value above 20 ms, and it forces the gap
  between frames above 32 ms (I use 40-60 ms).
- Annotation class `state`: its text is "<n> bits <all the bits>", the whole frame
  in one text. (`bit` carries one bit per text.)
- Pins: d0 = ui_in[0] (bit 16), d1 = ui_in[1] (bit 17); idle both high.
- Reply: Wiegand is one-way (reader to controller); there is no ack. Nothing to omit.

## Clock: 5 MHz
At the slow corner (Tpi = 20 ms, which the spec allows) a 26-bit frame lasts
0.5 s, so even four 26-bit frames (2 s) cannot fit 40,000,000 clocks at 50 MHz
(0.8 s); only four keypad bursts would, which would not test card frames at all.
So the clock is lowered. The ten messages take (258 - 10) x 20 ms + 10 x 60 ms +
5 ms = 5.565 s at the slow corner: 55.7 M clocks at 10 MHz (does not fit), 27.8 M at
5 MHz (fits). I read "lowest round clock that fits" as "lower the clock only as far
as needed", i.e. the highest round value (1-2-5 series) that fits: 5 MHz. Shortest
pulse = 20 us = 100 clocks; random signals are ~5-15 M clocks, fast corner ~2.3 M.

## Messages (10, fixed multiset, shuffled order)
A message is the frame's bit string ('0'/'1', in the order sent), parity included:
what a Wiegand interface delivers (bit count + bits); format interpretation is a
later software layer and varies by site, so it is not part of the receive task.
- 26-bit H10301: (FC 0, CN 0) -> all-zero data with parities 0/1; (255, 65535) ->
  24 ones; two random.
- 34-bit: one with each field 0 or 65535 (random choice), one random.
- 37-bit: one with FC in {0, 65535} and CN in {0, 524287}, one random.
- 4-bit keypad (key 0-11) and 8-bit keypad (complement nibble + key).
Lengths 4, 8, 26, 34, 37; long runs on either line; mixed patterns.
Payload bits = frame length (parity bits are counted because the message
returns them; 2 bits per frame, negligible for the budget).

## Timing (each drawn from rng; corners hold the end values)
| parameter | range | source | random draw |
|---|---|---|---|
| Tpw pulse width | 20-100 us | SIA AC-01 timing table | nominal per frame uniform; per pulse +-5 %, clamped |
| Tpi leading edge to leading edge | 200 us-20 ms | SIA AC-01 timing table | nominal per frame log-uniform (real readers cluster at 0.5-2 ms; log-uniform covers both decades evenly); per pulse +-5 %, clamped |
| gap between frames (last leading edge to next first leading edge; also after the last frame) | 40-60 ms | no spec value: see below | uniform per frame |
| idle before the first frame | 1-5 ms | none (bench lead-in) | uniform |

The +-5 % per-pulse variation models a microcontroller reader's interrupt and
RC-oscillator variation; it is always clamped inside the spec ranges, so no pulse
or interval is ever outside SIA AC-01.

Inter-frame gap: SIA AC-01 does not give one (as far as I recall). A receiver can
only tell a frame has ended by a silence longer than the longest legal Tpi (20 ms);
the decoder needs > 32 ms. Real readers send one frame per card presentation,
hundreds of ms apart; 40-60 ms is the shortest range that is unambiguous to any
receiver and the decoder, without padding. Its upper end is kept low because every
clock is simulated.

Tpi definition: I take the timing table's "pulse interval" as leading edge to
leading edge (the usual reading). With Tpw max 100 us and Tpi min 200 us the lines
are still idle >= 100 us between pulses, so the other reading (end to start) is
covered to within 100 us at the fast end.

## Corners
- `fast`: Tpi 200 us, Tpw 20 us, gap 40 ms, lead 1 ms.
- `slow`: Tpi 20 ms, Tpw 100 us, gap 60 ms, lead 5 ms (longest signal, 27.8 M clocks).
- `fast_wide`: Tpi 200 us, Tpw 100 us (50 % duty, shortest idle between pulses).
- `slow_narrow`: Tpi 20 ms, Tpw 20 us (shortest pulse in the longest silence).

## Unsure
- SIA AC-01 section numbers (cited by part name instead).
- Exact parity coverage of the 34-bit format (irrelevant to the receiver).
- Whether the spec states any inter-frame gap; none used beyond the reasoning above.
