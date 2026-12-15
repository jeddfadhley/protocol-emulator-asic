# Examiner notes: tdm_audio (receive round)

## Sources
- Philips Semiconductors, "I2S bus specification", Feb 1986, revised 5 June 1996; republished by
  NXP as UM11732 (https://www.nxp.com/docs/en/user-manual/UM11732.pdf). Sections used: "Serial
  data" (MSB first, transmitter changes data on the clock's falling edge, receiver latches on the
  rising edge), "Word select" (changes one clock before the MSB), "Timing" (high and low each at
  least 0.35 T; data delay at most 0.8 T, hold at least 0; receiver setup 0.2 T).
  I quoted these from memory with no network. I am confident of the 0.35 T / 0.8 T / 0.2 T / 0
  figures but less sure of the exact section titles and figure numbers in the NXP re-issue.
- TDM itself has no published standard. The framing (one frame sync pulse per frame, seen one bit
  clock before slot 0's MSB, N slots of M bits back to back) is the "TDM" / "DSP mode A" format
  of codec, ADC/DAC and smart-amplifier datasheets (TI, Analog Devices, Cirrus, NXP families).
  TASK.md states it as such and does not cite one vendor's section numbers, which I could not check.

## Settings
- **TDM8, 32-bit slots, 48 kHz, BCLK = 256 fs = 12.288 MHz.** This is the most common TDM
  configuration: 8 channels at 48 kHz with 32-bit slots, and an MCLK/BCLK of 12.288 MHz is the
  standard audio clock. I considered the decoder's default (16-bit slots, 6.144 MHz). I chose not
  to use it, because 32-bit slots are the usual TDM slot width and a 16-bit choice would have been
  made to suit the chip. The result is ~4.07 chip clocks per bit, which is hard but real. Both
  corners and random timing keep at least one 20 ns sample of high, low, hold and (quantised)
  setup. stimulus() asserts this.
- Capture on the rising edge, data launched after the falling edge (I2S "Serial data"). Frame sync
  is active high with a 1-bit delay. The decoder needs this delay: at the edge where it sees the
  sync rise it discards that edge's bit, and slot 0's MSB is the next edge.
- Decoder options: bps = 32, channels = 8, edge = rising. Note: at the pinned commit the decoder
  never reads its "channels" option (reset() sets 8, start() does not read it). So the 1-based
  slot n goes to class "ch<n>" for n < 8 and to "ch0" for n >= 8.
- Pins: BCLK ui_in[0] (bit 16), FS ui_in[1] (bit 17), DATA ui_in[2] (bit 18). All idle low.
- Clock: 50 MHz. One signal is ~13.5k-14.3k clocks, so there is no reason to lower it.

## Annotation class
Every class carries exactly one slot per frame, so no class carries more of the message than
another. I chose **ch0**. It holds slot 8 (the last slot) of every frame, plus any slot the
decoder counts past the 8th. A missed frame sync or a frame that ran long therefore shows up as
extra or different texts in ch0. A mis-framed first slot also shifts every later bit, so the last
slot catches it. expected() returns "Channel 8: %08x" of the last slot of each frame. To prove
the other 7/8 of the signal, `check_all.py` (scratch, not used by the judge) decodes all classes
in time order and compares them with every slot's text. It passes for 40 seeds x (random, fast,
slow).

## Messages
12 frames (8-16 asked; a frame is only ~1,042 clocks). A message is a list of the 8 slot words,
each an unsigned 32-bit integer read MSB first, and payload is 8 x 32 = 256 bits. Each slot is
drawn: 30 % from special values (0, 0xFFFFFFFF, 0x80000000, 0x7FFFFFFF, 1, 0xFFFFFFFE, 0xAAAAAAAA,
0x55555555, 0x00800000, 0xFF800000), 20 % signed 24-bit audio left-justified in 32 bits (low byte
0), and 50 % fully random 32 bits. One whole frame is all zeros and one is all ones, at random
positions. Unless those frames sit there, the first wire bit (frame 1 slot 0 MSB) and the last
wire bit (last frame slot 7 LSB) are forced to 1. Frames cannot vary in length: a TDM frame has a
fixed slot count, so "varied lengths" does not apply.

## Timing parameters (drawn once per signal unless noted; corner values in brackets)
| Parameter | Range | Source | fast | slow |
|---|---|---|---|---|
| BCLK frequency | 12.288 MHz +/-100 ppm | none in spec; real audio crystals/PLLs are <= +/-100 ppm | +100 | -100 |
| BCLK high time | 0.35 T - 0.65 T | I2S "Timing" (high, low >= 0.35 T) | 0.35 | 0.65 |
| Rising-edge jitter, per edge | +/-0.5 ns | none in spec; above typical audio PLL period jitter | 0 | 0 |
| Data/FS change after falling edge | 0 - 20 ns, capped at 0.8 T after rise | I2S "Timing" (delay <= 0.8 T, hold >= 0); 20 ns is a typical datasheet "BCLK to DOUT" max | 0 (28 ns after rise: least hold) | 20 ns -> capped 0.8 T (least setup) |
| FS high width | 1 - 128 BCLK | datasheets: 1 BCLK up to ~50 % of frame | 1 | 128 |
| BCLK cycles before the first frame start | 0 - 63 | sender start-up; no spec | 0 | 63 |
| BCLK cycles after the last frame | 0 - 8 | sender shut-down; no spec (fewer than one slot) | 0 | 8 |
| Idle before BCLK starts | 1,000 - 1,500 samples | kit rule (>= 1,000) | 1,000 | 1,500 |
| Sub-sample phase | 0 - 20 ns | physical | 0 | 0 |

There are no gaps between frames. TDM frames are continuous at the frame rate, so the "gap" is
always zero, as on a real bus. Jitter is zero in the corners. Per-edge jitter has no "end"
direction: a constant sign would be a frequency shift, which the ppm already covers. The random
runs exercise it.

## Decisions on things that were unclear
- Lead-in/trailing data: low. A real sender with nothing to send holds DATA low, and those bits
  are not part of any frame. The trailing cycles (at most 8) are fewer than one slot, so the
  decoder never shows them. A receiver must still not count them as a frame.
- Ending the signal: BCLK stops low after the last cycle; FS and DATA return low one delay after
  the last falling edge.
- With one bit clock of lead-in (the fast corner), the frame sync rises during the idle-low clock
  before the first rising edge, which is where the "previous falling edge" would have been.
- TDM has no acknowledge. The signal is the complete bus, as a monitor would see it.
- The chip's 2-flop input synchroniser delays all three pins equally, so the quantised relation
  between edges in this signal is what the engines see.
