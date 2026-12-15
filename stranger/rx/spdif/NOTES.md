# Examiner notes: spdif (receive round)

## Sources
- IEC 60958-1 (Digital audio interface, Part 1: General): interface
  format: time slots, subframe (32 slots), frame (2 subframes), block (192
  frames), biphase-mark channel coding, preambles X/Y/Z, even parity over
  slots 4-31, V/U/C bit positions. I am citing the clause *titles*. From
  memory the clause numbers are around 4.1 to 4.3 (format, coding,
  preambles), but I could not check them with no network, so TASK.md names
  titles, not numbers.
- IEC 60958-3 (Part 3: Consumer applications): consumer channel-status
  layout (bit 0 = 0 consumer, bit 1 audio/non-audio, bit 2 copyright, bits
  3-5 emphasis, 6-7 mode, 8-15 category, 16-19 source, 20-23 channel, 24-27
  sampling frequency (48 kHz = 0100, bit 25 set), 28-29 clock accuracy);
  sampling-frequency accuracy levels (I ±50 ppm, II ±1000 ppm, III
  variable pitch); transmitter intrinsic jitter.
- AES3 is the professional twin and uses the same format and coding.
- The sigrok decoder (decoder/spdif/pd.py) is used only in hidden.py to prove
  the signal. Nothing from it is in TASK.md.

## Settings
- 48 kHz frame rate. It is the standard rate for DAT, DVD, broadcast and
  most PC/TV S/PDIF outputs. 44.1 kHz (CD) would have been just as valid.
  At 50 MHz, 1 UI = 8.14 clocks. The decoder needs the short pulse to be
  over 3 samples, which it is.
- Clock 50 MHz. A 16-frame signal is about 18,000 clocks, far under the
  limit.
- One line on ui_in[0] (bit 16), idle low. Coax S/PDIF is AC-coupled and
  has no idle level. On a logic-level (sliced or TOSLINK) input, "off" is a
  steady level, and I chose low.
- The decoder has no options.

## Message and annotation
- Message = one frame: ch1/ch2, each {audio (24-bit, slots 4-27, LSB =
  slot 4), v, u, c}. That is everything a receiver can know from the wire
  apart from the framing (preamble type) and the check bit (parity).
  Payload = 54 bits, so W = 7 + 4 = 11 per message.
- Annotation class "sample" ("Audio 0x..."). It carries the 24-bit word
  (aux + sample, bit-reversed into the right order by the decoder), which is
  24 of the 27 bits in each subframe: the most of any class. A scratch check
  (stranger/spdif/.stress.py, 300 seeds, random timing plus corners) also
  confirmed that the validity, subcode, chan_stat and parity annotations
  match V, U and C for every decoded subframe, and that every preamble the
  decoder decodes is M or W.
- The decoder cannot show the first subframe. It drops two edges and then
  needs one pulse of each of the three widths to sync. expected() therefore
  omits message 0's ch1 audio. Sync is deterministic: the Z preamble gives
  1 UI and 3 UI, and the first 2-UI pulse (the first 0 bit in slots 4-30;
  slot 30 = channel-status bit 0 = 0 always exists) completes it. The
  decoder skips one pulse and then picks up at the next preamble, Y.
  Margin: the decoder accepts a 2-UI pulse as "different" when it is
  ≤ 0.75 × the 3-UI width. With the jitter below, the measured 3-UI width
  is ≥ 24 clocks (threshold 18) and the 2-UI width is ≤ 17 clocks, so there
  is no ambiguity. I checked this on 300 seeds.
- Message draw: 10-16 frames. Audio values are random 24-bit, with all of
  these placed at random slots: 0, 0xFFFFFF, 0x800000, 0x7FFFFF, 1,
  0xFFFFF0, 0xF, 0x555555, 0xAAAAAA, 0x80000F, plus three 20-bit samples
  with aux = 0. V = 1 with probability 0.25, and at least one V = 0 and one
  V = 1 (unless the two forced picks collide, which leaves only one of
  them). U is random. C = channel-status bits 0..n-1 of a realistic consumer
  status word (copyright, emphasis, category and source drawn), the same in
  both subframes, as real stereo senders do. Choosing C for realism means C
  is 0 in frame 0 and some later slots. I accepted that.

## Sender behaviour and timing (each drawn from the timing rng)
- Start: idle low for 1,000-1,500 clocks (random), then the first frame of a
  block (preamble Z). A real transmitter that has just been switched on
  starts a block. No pre-roll frames: anything before the first message
  would be indistinguishable from a message.
- Messages are back to back. S/PDIF has no gaps; that is a fixed part of
  the format, not a choice.
- End: after the last parity slot, the leading 3-UI pulse of the next
  preamble, then low (the sender switching off). Without the closing edge
  neither a receiver nor the decoder could time the last parity slot. The
  final level must equal the idle level, and even parity leaves the line
  low before each preamble.
- Rate: 48 kHz ± 1000 ppm, uniform, one value per signal (Level II, the
  normal consumer accuracy, which channel-status bits 28-29 = 00 declare).
  Level III (variable pitch, ±12.5%) is an optional mode that the status
  word would have to declare, so I did not use it.
- Edge jitter: each edge is displaced independently and uniformly within
  ±0.025 UI (0.05 UI peak-to-peak). UNSURE: I recall the transmitter
  intrinsic-jitter limit as 0.025 UI peak in AES3, and 0.05 UI
  peak-to-peak for IEC 60958-3 consumer. Both are the same envelope, which
  I used. Real transmitters are usually much cleaner. I did not model a
  separate duty or asymmetry error, because the spec bounds edge timing
  only through the jitter limit.
- Sub-clock phase of the stream: random in [0, 1) clock. Edges are sampled
  at the first clock at or after the true edge time.

## Corners
- "fast": +1000 ppm; edge displacement alternates +0.025/−0.025 UI, so
  consecutive pulses are alternately 0.05 UI long and short; idle lead
  1,000 clocks; phase 0.
- "slow": −1000 ppm; the alternation in opposite phase; idle lead 1,500
  clocks; phase 0.5.

## Selftest
`python3 stranger/kit/selftest.py stranger/spdif/hidden.py` → SELFTEST OK.
