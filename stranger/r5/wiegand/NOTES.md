# Examiner notes: wiegand (Round 5)

## Sources
- SIA AC-01-1996.10, "Access Control Standard Protocol for the 26-Bit
  Wiegand Reader Interface" (Security Industry Association): the 26-bit data
  format (even parity over bits 2-13, 8-bit facility code, 16-bit card
  number, odd parity over bits 14-25, MSB first, bit 1 sent first), the
  signalling (DATA0/DATA1 open-collector, pulled up at the panel, a low pulse
  on D0 = 0, on D1 = 1) and the timing table (pulse width Tpw 20-100 us,
  pulse interval Tpi 200 us-20 ms). Quoted from memory (no network); I cite
  sections by subject ("data format", "timing") because I am not sure of
  the section numbers.
- HID Global, "Understanding Card Data Formats" (technical note), format
  H10306 (34 bits): even parity over bits 2-17, 16-bit facility, 16-bit
  card, odd parity over bits 18-33. Also from memory.
- Wikipedia, "Wiegand interface" (an overview; the decoder's docstring links it).

## Choices
- **Decoder / options.** `wiegand`, channels d0 = pin 8 (uo_out[0]), d1 =
  pin 9 (uo_out[1]); output-only pins, since only the reader drives the
  lines. `active = low` (the spec's open-collector, pulled-up lines).
  `bitwidth_ms = 32`: the decoder closes a frame when no new pulse starts
  within this window after the previous pulse's start, and flags a pulse
  longer than it. It must exceed the spec's Tpi max (20 ms) or the decoder
  would reject spec-legal intervals; 32 is the only allowed value above 20.
- **Annotation.** `state`: one text per frame with the bit count and every
  bit, i.e. the whole message including both parity bits. (`bit` carries one
  bit per text.) A frame that has both lines low gives an "invalid" state
  text, which also fails the comparison.
- **Clock.** 50 MHz. The shortest frame (26 bits at 2 ms) is ~2.6 M clocks.
- **Bit timing setting.** 50 us pulses every 2 ms (leading edge to leading
  edge): typical reader values, inside the SIA ranges. The setting is given
  in TASK.md, but limits() checks only the SIA ranges (Tpw 20-100 us,
  Tpi 200 us-20 ms), so any compliant timing passes as long as the trace
  fits MAX_CLOCKS.
- **Gap between frames.** SIA defines no frame delimiter or inter-frame
  time (as far as I remember); panels end a frame by a silence timeout. The
  test fixes >= 50 ms idle (end of last pulse to start of next pulse): longer
  than the 20 ms Tpi max, so a frame boundary can't be mistaken for an
  in-frame interval, and longer than the decoder's 32 ms window. limits()
  splits frames where pulse starts are more than 20 ms apart and checks the
  50 ms there. This is a test setting, not a spec limit; TASK.md says so.
- **Messages.** 10 per test: 5 drawn from a list of extremes (all-zero,
  all-ones, single high bit, alternating patterns, max facility with zero
  card, and so on, in both formats; both formats always present) and 5
  random with format 26 or 34. Fields: 26 -> facility 0-255, card 0-65535;
  34 -> both 0-65535. Payload bits = facility + card bits (24 / 32); the host
  may write 7 / 8 words. Parity is never computed on the host.
- **MAX_CLOCKS** 150 M: 10 x 34-bit frames at 2 ms (680 ms) + 10 x 50 ms
  gaps + 50 ms tail = ~1.25 s = 62.5 M clocks, x2.4. A transmitter that uses
  the full 20 ms Tpi would be legal per spec but would not fit. That is why
  TASK.md gives the 2 ms setting and the cap. **TAIL_CLOCKS** 2.5 M (50 ms) >
  the decoder's 32 ms window after the last pulse start.
- **limits()** also reports both lines low at once (SIA: one line pulses per
  bit) and a line left low at the end of the trace.

## Broken waveforms
- `lsb_first`: facility and card sent LSB first (parity correct): texts differ.
- `parity_swapped`: odd/even parity sense swapped: both parity bits wrong.
- `short_pulse`: 10 us pulses, below Tpw min 20 us: decodes but limits fail.
- `fast_bits`: 150 us interval, below Tpi min 200 us: limits fail.

## Unsure
- Exact SIA section numbers. Also whether Tpi is measured leading edge to
  leading edge (assumed, stated in TASK.md) or trailing to leading. With
  Tpw <= 100 us the difference is at most 100 us at the 200 us minimum.
- Whether 34-bit belongs to "the protocol": SIA covers 26 bits only. I
  included H10306 because the decoder takes any length and real systems use
  both formats. Its parity layout is the same rule (halves of the data).
- Whether to include the 37-bit H10304: left out. Its parity ranges overlap
  (bit 19 is in both), which goes beyond the same simple rule.
