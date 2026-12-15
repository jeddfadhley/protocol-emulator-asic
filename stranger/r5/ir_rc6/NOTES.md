# ir_rc6 examiner notes

## Sources
- [SBP] San Bergmans, "Philips RC-6 Protocol", SB-Projects,
  https://www.sbprojects.net/knowledge/ir/rc6.php — sections Modulation (36 kHz
  carrier, t = 16 periods = 444 us), Protocol (leader 6t mark + 2t space, start bit 1,
  mode bits mb2..mb0, double-length trailer/toggle bit, bi-phase coding with 1 =
  mark-then-space, opposite to RC-5), Mode 0 (8-bit control + 8-bit information, MSB
  first, 6t = 2.666 ms signal-free time).
- [RC6] Frame repetition time 240t = 106.7 ms, from the Philips RC-6 spec as quoted
  in public summaries (e.g. Wikipedia "RC-6"). The Philips document itself is not
  public. I quote this from memory (no network here); see "Unsure" below.

## Settings
- Mode 0 (RC6-0-16): the standard consumer mode and the only one the public source
  describes in full. Other modes (6A/6B, MCE) are OEM-specific; the decoder's mode-6
  handling is not exercised. Fixed length frames, so "varied lengths" does not apply.
- The pin carries the modulation envelope (high = mark), not the 36 kHz carrier: the
  decoder reads baseband (demodulated) data and could not read a carrier. Active-high
  is the transmitter's natural sense (LED on = mark) and matches the chip's low
  power-up level as idle. Decoder option `polarity` fixed to active-high (not auto).
- Clock 50 MHz: one frame is 52t = 23.1 ms = 1.16 M clocks, far below 40 M.

## Annotation class
`bit`: one text per bit including leader, start, mode bits, toggle, 8 address and
8 command bits (22 per frame). It carries everything in the message (the address
and command classes each carry only 8 of 17 payload bits, and toggle is separate).

## Messages
10 key presses: always (00,00), (FF,FF), (00,FF), (FF,00), (01,80) (extremes and a
single bit at each end, so bit-order mistakes show), plus random address/command
pairs; one key is "held" (same message twice, same toggle); every new key flips the
toggle bit (both toggle values always occur). Payload bits = 17 -> 7 host words.

## Limits (limits())
- Each mark/space of each frame equals its nominal whole number of t ([SBP]
  Protocol/Modulation), +-10%. The source gives only nominal values; I chose 10% as
  the examiner's tolerance: generous for a crystal-clocked transmitter, tight enough to
  catch a wrong unit or a wrong trailer width. The decoder does not check the trailer
  width at all (it reads a normal-width toggle bit identically), which is why this
  check exists.
- Signal-free time >= 6t -10% after each frame ([SBP] Mode 0).
- Frame start to frame start >= 240t (106.7 ms) -10% ([RC6]). Later is allowed.
- Line idles low at start and end; one frame per message.

Why the repetition time is required: the pinned decoder loses or misreads frames when
the pause is short (it closes a frame on a 6-halfbit timeout, its halfbit 444.5 us is a
hair over t, and frames whose last bit is 1 need two timeouts). With gaps of exactly 6t
it decoded only the last frame; gaps of ~6-15t gave erratic results. A transmitter
that obeys only the 6t signal-free time could fail for decoder reasons, so TASK.md
states the RC-6 repetition time, which real remotes obey and which keeps the decoder
safe (it needs roughly 16t+).

## Clocks
- synth: 1 ms idle, frames every exactly 240t, 8 ms tail: ~53.4 M clocks.
- MAX_CLOCKS 120 M: 10 frames at 240t = 53.3 M, more than 2x margin.
- TAIL_CLOCKS 400 000 (8 ms = 18t): the decoder needs ~13t after the last edge.

## Broken waveforms
- trailer_single_width: toggle bit sent 1t+1t (decoder still reads it; limits fail).
- lsb_first: address and command LSB first (decoder texts differ).
- rc5_bit_phase: RC-5 Manchester phase (1 = space then mark) (texts differ).
- frames_too_close: frames every 72t (20t pause) instead of 240t (limits fail).

## Unsure
- The 106.7 ms (240t) repetition time is from memory of the Philips spec as quoted
  publicly; I am confident of the figure but could not re-check a source here.
- The +-10% tolerance is my decision; no public transmitter tolerance is known to me.
- Whether separate key presses (not repeats) must also keep 240t spacing: I require it
  for all frames (a remote cannot start a new frame before the current repeat period
  ends; and it keeps the decoder safe).
