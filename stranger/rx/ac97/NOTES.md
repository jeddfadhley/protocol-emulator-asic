# Examiner notes: ac97 (receive round)

## Source of the facts

Intel, *Audio Codec '97 Component Specification*, Revision 2.3 (2002), from memory (no
network). I cite sections by title. In r2.2/r2.3 the AC-link chapter is numbered roughly
§5.1 (AC-link), §5.2 (Audio Output Frame), §5.2.1–5.2.12 (Slot 0 Tag, Slot 1 Command Address
Port, Slot 2 Command Data Port, Slots 3–12). I am not sure of the numbers, so TASK.md uses the
titles only. The parts used:

- AC-link overview: BIT_CLK is 12.288 MHz and comes from the primary codec. SYNC is 48 kHz.
  A frame is 256 bits: a 16-bit tag (slot 0) and twelve 20-bit slots, sent MSB first. The
  controller drives SYNC and SDATA_OUT on the rising edge of BIT_CLK, and the codec samples
  them on the falling edge. SYNC goes high one bit time before the frame and stays high for
  the 16-bit tag phase.
- Slot 0, output: bit 15 is Valid Frame; bits 14:3 are the valid bits for slots 1–12; bit 2
  is reserved (0); bits 1:0 are the Codec ID (r2.2+). Invalid slots are stuffed with 0s.
- Slot 1: bit 19 is R/W (1 = read); bits 18:12 are the register index (even, 00h–7Eh);
  bits 11:0 are reserved (0).
- Slot 2: bits 19:4 hold the write data, and bits 3:0 are 0. For a read the whole slot is
  stuffed with zeros.
- Secondary Codec Register Access: Codec ID ≠ 0 and the tag's slot 1/2 valid bits are 0. The
  command is still in slots 1/2. I recalled this rule from the spec. It is also the only
  secondary-access encoding that the decoder accepts without errors.
- Slot 12 (output): GPIO control, with 16 GPIO outputs in bits 19:4 and bits 3:0 reserved.
  I am fairly but not fully sure about this, so I kept bits 3:0 at 0 to be safe.
- AC Timing Characteristics, Clocks: BIT_CLK period is 81.4 ns typical. High and low pulse
  widths are each 32.56 / 40.7 / 48.84 ns (min / typ / max), which is a 40/60 duty limit.
  BIT_CLK jitter is at most 750 ps. SYNC is high for 1.3 µs (16 BIT_CLKs) and has a period
  of 20.8 µs.
- Data Setup and Hold: setup to the falling edge of BIT_CLK is at least 10 ns, and hold from
  the falling edge is at least 10 ns.
- AC-link Low Power Mode: BIT_CLK stops low, and the controller holds SYNC and SDATA_OUT low.
  I use this as the idle state at the start and end of the signal.

## Choices

- **Direction and lines:** controller → codec (SDATA_OUT). Commands and playback samples flow
  this way, and SYNC comes from the same sender. The decoder needs BIT_CLK, which the codec
  drives, so the signal includes it as a monitor would see it from a normally running codec.
  SDATA_IN is not in the signal. The decoder needs only one of out/in, and the codec's
  replies (status, Codec Ready) are not something the sender waits for. RESET# is not in the
  signal either. Pins: sync=ui_in[0], clk=ui_in[1], out=ui_in[2]. I avoided ui_in[7]
  because the manual suggests tying it high at power-up.
- **Annotation class:** `slot-out-raw`. It gives one hex text for every slot of every output
  frame (tag plus 12 slots), so it carries all the bits on the wire. The per-field classes
  are split across 13 slot classes, and each one carries only part of a frame.
- **Message:** one frame with Valid Frame = 1, as `{"codec", "valid", "slots"[12]}` with raw
  20-bit slot values. The text the decoder shows is fully determined by the message
  (tag = 0x8000 | valid<<3 | codec).
- **No empty frames.** A real controller may send frames with Valid Frame = 0 when it has
  nothing to say. They would show up in the raw annotation, and their number would have to
  come from the timing rng, which `expected(msgs)` cannot see. So frames carrying messages
  run back to back, which is also realistic for a streaming controller. As a result, the
  receiver is never tested on skipping empty frames.
- **Message range:** 10–14 drawn messages, plus up to two forced ones, so 10–16 in total. The
  kinds are: one frame with all 12 slots valid (the longest), primary write, primary read,
  secondary write and read (Codec IDs 1–3, where V may be 0), and audio-only frames (single
  slot, stereo 3+4, random masks). Slot-3-only and slot-12-only frames are always present.
  Addresses include 0x00 and 0x7E. Data includes 0x0000, 0xFFFF and 0x8000. Samples include
  0x00000, 0xFFFFF, 0x80000, 0x7FFFF, 16-bit and 18-bit left-justified values, and full
  20-bit random values.
- **Payload bits:** 12 valid + 2 codec ID bits, then 8 per command (R/W + 7-bit address),
  16 per write, 20 per valid slot 3–11, and 16 for slot 12 (GPIO). Reserved and zero-stuffed
  bits are framing and are not counted.
- **Clock:** 50 MHz. The signal is about 15–17 k clocks, far under 40 M. BIT_CLK is about
  4.07 chip clocks per period, so a phase is only 1–3 samples long. That is what the spec's
  only rate gives at this chip clock. I did not lower the chip clock: the rules allow that
  only when the signal does not fit, and lowering it would make the line unsampleable anyway.

## Timing parameters (drawn per signal or per edge; corners)

| parameter | range | spec | fast | slow |
|---|---|---|---|---|
| BIT_CLK frequency | 12.288 MHz ± 100 ppm, per signal | Clocks (no ppm given: crystal tolerance, my choice) | +100 ppm | −100 ppm |
| high time | 32.56 ns … min(48.84, period − 32.56); per-signal base + per-cycle ±0.375 ns | Clocks | 32.56 ns | max (low = 32.56) |
| edge jitter | rising edges ±375 ps (750 ps p-p) | Clocks | alternating ±375 ps | alternating ±375 ps |
| SYNC/SDATA_OUT delay after rising edge | 0 … high − 10 ns, per transition | Data Setup and Hold, and "driven on rising edge" | high − 10 ns (setup exactly 10 ns) | 0 ns (changes at the rising edge, low phase minimal) |
| lead cycles before first SYNC | 4–64 | not specified; my choice | 4 | 64 |
| tail cycles after last frame | 1–16 | not specified; my choice | 1 | 16 |
| sample phase | uniform 0–20 ns | — (not a sender parameter) | 0 | 0 |

- **"fast" corner:** the shortest period and the shortest high phase, with data arriving at
  the latest legal moment (10 ns setup). This often puts the data change in the same 20 ns
  sample as the falling edge.
- **"slow" corner:** the longest period, the longest high phase (so the shortest low phase,
  32.56 ns), and data changing right at the rising edge. Data is then stable only through
  the short low phase after the falling edge.

I am unsure about the following:

- The spec does not give a ppm tolerance. ±100 ppm is a generous crystal tolerance. It has
  no practical effect, because the receiver is clocked by BIT_CLK.
- Holding jitter "at an end" makes no sense for a symmetric jitter range, so the corners
  alternate ±375 ps. That produces both the shortest and the longest legal periods.
- Hold: the spec's hold is 10 ns, but the controller drives data on the rising edge. I
  therefore never change data before the rising edge, even though the setup/hold numbers
  alone would allow a change during the low phase (10 ns after the fall). I chose this
  because the spec text says the data transitions on the rising edge.
- Exact section numbers (see above).

Selftest: `python3 stranger/kit/selftest.py stranger/ac97/hidden.py` → SELFTEST OK.
