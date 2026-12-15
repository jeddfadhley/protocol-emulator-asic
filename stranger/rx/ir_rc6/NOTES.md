# Examiner notes: ir_rc6 (receive round)

## Sources
- SB-Projects, "Philips RC-6 Protocol", https://www.sbprojects.net/knowledge/ir/rc6.php:
  modulation (36 kHz carrier, t = 16 carrier periods = 444.44 us), the frame (leader
  6t mark + 2t space, start bit, 3 mode bits, double-length trailer/toggle bit,
  mode 0 with 8-bit control/address and 8-bit information/command, MSB first),
  the Manchester convention (1 = mark then space), signal-free time 6t
  (2.666 ms) and the 106.7 ms (240t) repetition time for a held key. This page
  sums up the Philips RC-6 specification, which Philips did not publish in full.
- Wikipedia, "RC-6" (same facts).
- Vishay TSOP3xxxx/TSOP4xxxx IR receiver module datasheets: output pulse width vs.
  burst length (tpi - 5/f0 < tpo < tpi + 6/f0), for the mark stretch (from memory).
- I had no network, so all of these are from memory.

## Settings
- Mode 0 (RC6-0-16), 36 kHz. This is the standard consumer RC-6 mode (Philips TVs
  and most RC-6 devices). I left out mode 6 (RC6A/MCE, 32-bit). It is a different
  setting, and the sigrok decoder splits its fields differently.
- One line: the demodulated output of an IR receiver module, active low (idle
  high). The decoder's `polarity` option is set to `active-low` so that no option
  is left on auto. Pin: ui_in[0] (bit 16).
- 50 MHz clock. The longest signal (12 frames at the slow corner with 14 ms gaps)
  is about 23 M clocks, under the 40 M limit, so no lower clock is needed.

## Message, payload, annotation
- Message: `{"toggle", "address", "command"}`. The mode bits (always 000), the
  start bit and the leader are framing or fixed settings, so they are not in
  the message. Payload = 17 bits (1 + 8 + 8), which gives ceil = 3 bytes, so 7
  words per message.
- Messages: 10-12 per seed. The first two use 0x00/0xFF extremes (address 00,
  command FF, then address FF, command 00). About 30 % of the rest use the
  values 00/FF/80/01/7F/AA/55 and the others are uniform. About 25 % of frames
  repeat the one before with the same toggle (a held key); otherwise the toggle
  flips (a new key press). Both toggle values always appear.
- Annotation class `command` (texts "Data: %02X"). Address and command both
  carry 8 bits, and neither class carries the toggle, so it is a tie. I picked
  the command because it changes more from frame to frame. The address and
  toggle are still in the signal and the judge checks them against the
  hand-in's returned list.

## Timing parameters (drawn from rng; corners hold them at the ends)
The spec gives nominal times and no tolerances. So I used what real senders and
receiver modules do:
1. Sender time base (carrier frequency, and so t), per frame: +-3 %. Remote ICs
   run from ceramic resonators (+-0.5 % at start, plus temperature and aging).
   Microcontroller remotes running from trimmed RC oscillators reach +-1-2 %.
   3 % covers both. Larger errors plus mark stretch would make the 6t leader
   round to 7 units in the judge decoder.
2. Mark stretch from the receiver module, per frame: 0 to +3 carrier periods,
   added to every mark's end. The TSOP datasheet allows -5..+6 periods, but
   that full range plus 3 % clock error goes past the judge decoder's rounding
   (6t leader -> 7). So I used the typical, strong-signal part of it (marks
   come out longer, by a few periods). This is narrower than the datasheet's
   worst case, which I could not avoid.
3. Edge jitter: every edge +-0.5 carrier period (the module detects a burst
   only to within a carrier cycle).
4. Signal-free time between frames, from the end of the last mark: 7.0-14.0 ms.
   The spec's minimum is 6t = 2.67 ms, but the sigrok decoder can't decode a
   frame followed that soon by another. It closes a frame only after up to two
   6-halfbit idle timeouts (12 halfbits = 5.33 ms). It also loses a leader
   that starts 1-3 halfbits after its last timeout. So it needs about
   15.5 halfbits (6.9 ms) of quiet, which is why the minimum is 7.0 ms. The
   real minimum is narrower than the spec here (the decoder forces it). Real
   remotes repeat a held key every 106.7 ms (gap about 83 ms), so a gap of
   7 ms or more is still a real case. I did not use 83 ms gaps because they
   would only add idle time to the RTL simulation. The upper end of 14 ms is
   long enough that a receiver must still handle idle periods of more than
   700,000 clocks.
5. Idle before the first frame: 2,000 clocks plus 0-1 ms. There is a gap
   after the last frame too.

Corners: `fast` (t -3 %, no stretch, jitter that shortens marks, 7 ms gaps),
`slow` (t +3 %, +3 periods of stretch, jitter that lengthens marks, 14 ms
gaps), `fast_wide` (t -3 %, widest marks, 7 ms gaps: the shortest spaces), and
`slow_narrow` (t +3 %, narrowest marks, 14 ms gaps).

## Reply
RC-6 is one-way, so there is no reply and nothing to leave out.

## Unsure
- The sender tolerances (1-3) are engineering choices, because the public
  spec has none. A receiver that accepts +-25 % per interval (the usual
  approach) handles all of them.
- Gap minimum: see 4. A receiver built to the spec's 6t is not hurt by it.
