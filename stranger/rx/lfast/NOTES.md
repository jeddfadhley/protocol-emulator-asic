# lfast receive round: examiner's notes

## Sources
- NXP AN5134, "Introduction to the Zipwire Interface": LFAST frame (sync,
  header, payload, stop/sleep bit), low-speed and high-speed modes, shared
  reference clock.
- Infineon TC27x D-step User's Manual v2.2, chapter 20 (HSCT, Infineon's
  name for LFAST): frame format Fig. 20-47, payload size codes Table 20-10,
  logical channel types Table 20-11, interface-control payloads Table 20-12.
  These figure/table numbers are the ones the decoder's comments cite; I had
  no network to recheck section numbers of AN5134, so TASK.md names its
  topics, not numbers.

## Settings
- **Bit rate 5 Mbit/s (low-speed mode).** LFAST's standard operating rate is
  320 Mbit/s (high-speed), which is 6x the 50 MHz chip clock and cannot be
  sampled at all. Low speed (5 MBaud, SysClk 20 MHz / 4) is the mode every
  LFAST link starts in (and may stay in); the HSCT control payloads switch
  between 5 and 320 MBaud. The 20 MBaud slave->master option would be 2.5
  clocks per bit, which the reference decoder (integer bit length measured
  from the first bit) cannot follow. So 5 Mbit/s, 10 clocks per bit.
- **Clock 50 MHz.** Longest signal seen over 60 seeds x 5 timings: ~41,000
  clocks, far below 40 M.
- **Pin:** TXP on ui_in[0] (bit 16), logic 1 = TXP high. One line; REFCLK
  is not needed by the decoder and a monitor of one link direction needs
  only the data pair.
- **Idle low, stop/sleep bit 0.** The decoder takes the first edge as the
  start of the sync's first bit and calls the bits before a rising edge 0,
  so the line must idle low and the sync's leading 1 starts with a rising
  edge. The sleep bit is fixed at 0: a 1 asks the LVDS pads to sleep, after
  which a real link would not continue sending frames. It is therefore not
  part of the message (constant), and TASK.md says it is always 0.

## Messages and annotation
- Only data-channel frames (types 4..11, data A..H). ANNOTATION = "payload",
  one hex text per payload byte: the class carrying the most message
  content. That class is emitted only for data channels; control/ping
  frames (types 0..3) would be invisible to the proof, and reserved types
  (12..15) are not sent by real senders. Channel and CTS are not shown by
  this class but are proven indirectly: a wrong header would change the
  payload length the decoder reads and break every later text.
- 10..14 frames. All 8 size codes (1, 4, 8, 12, 16, 32, 36, 64 bytes), all 8
  data channels, both CTS values appear in every draw. Payload patterns:
  random, 0x00 run, 0xFF run, 0x55/0xAA, walking bits, extreme bytes
  (00, FF, 01, 80, 7F, FE). Runs up to ~500 equal bits occur.
- Message = {"channel", "cts", "payload"}; the size code is implied by the
  payload length. payload_bits = 8 x bytes + 4 + 1.
- **Decoder limitation (not a protocol rule).** Between the end of the sync
  and the first payload bit the decoder uses a 9.4-bit-time timeout and
  resets when it fires. So a frame whose bits 14..24 start a run of more
  than 9 equal bits cannot be decoded by it (an all-zero header+payload PING
  frame is such a frame). messages() redraws the first payload byte of any
  such frame (`_decodable`). The rest of the payload is unrestricted. The
  programmer is not told of this; a spec-built receiver is unaffected.

## Timing parameters (random mode / corners)
| parameter | range | basis |
|---|---|---|
| bit rate | 5 Mbit/s +-100 ppm, one value per signal | spec ties the rate to the reference clock and gives no tolerance; +-100 ppm is the usual crystal envelope (tolerance + temperature + aging). One crystal per sender, so drawn once. |
| edge jitter | +-1 ns per edge, uniform | LVDS transmitters are specified for 320 Mbit/s (3.1 ns bit); +-1 ns is a generous fraction of that. Sub-clock: shows as +-1 clock on some sampled edges. |
| inter-frame idle | 16..40 bit times per frame | the spec sets no minimum gap. 16 is about the least the decoder needs to close a frame ending in 0 bits (its frame-end timeout can run up to 8 bit times past the payload); 40 is a short, unpadded gap. |
| frame phase vs chip clock | 0.15..0.85 clock | **decoder accommodation**: the decoder measures the bit length once from the first bit in whole samples; if the first edge lies within a jitter of a clock boundary it measures 9 or 11 and loses long runs. TASK.md tells the receiver any phase may occur, which covers this. |

Corners (every parameter at an end):
- fast: +100 ppm, 16-bit gaps, 1-pulses widened (rise -1 ns, fall +1 ns), phase 0.15
- slow: -100 ppm, 40-bit gaps, 1-pulses narrowed, phase 0.85
- fast_narrow: as fast but 1-pulses narrowed, phase 0.85
- slow_wide: as slow but 1-pulses widened, phase 0.15

## Uncertain
- Idle level between frames: the spec documents frame content, not what the
  TX drives between frames; low is what the decoder requires and what I
  stated in TASK.md.
- Exact jitter/tolerance figures of the LFAST datasheets were not
  available offline; the ranges above are my stated choices.
- Verified: selftest plus 300 extra signals (60 message seeds, random and
  every corner) all decode exactly with the pinned decoder.
