# ir_sirc receive test: examiner's notes

## Spec relied on
SB-Projects, "Sony SIRC Protocol", https://www.sbprojects.net/knowledge/ir/sirc.php
(from memory; I had no network):
- *Modulation*: 40 kHz carrier; pulse-width coding; a 1 is a 1.2 ms burst, a 0 a 0.6 ms
  burst; every burst is followed by a 0.6 ms space. So the unit is T = 600 us.
- *Protocol*: a 2.4 ms start burst and a 0.6 ms space, then a 7-bit command and a 5-bit
  address, both LSB first.
- *15-bit and 20-bit versions*: 15 = 7-bit command + 8-bit address; 20 = 7-bit command +
  5-bit address + 8-bit extended field, all LSB first.
- Repeat: while a key is held the frame is sent every 45 ms, start to start.
No stop bit and no check field exist: the frame length is known only by counting bits.

## Settings
- Channel `ir` on ui_in[0] (bit 16). The line is the output of an IR receiver module
  (TSOP-style demodulator), as any microcontroller receiving SIRC actually sees it:
  idle high, low during a burst. That is the decoder's active-low setting.
  I did not model the 40 kHz carrier itself: real receivers never see it at the MCU pin.
- Annotation class: **command**. Only one class can be judged. `command` appears once for
  every frame and holds 7 bits of every message; `address` holds 5 or 8, `extended` exists
  only in 20-bit frames, and the "remote" class is a lookup of names that collapses most
  values to "Unknown". The address, extended field and frame length are still proven: the
  decoder only emits a command for a frame whose bit count is exactly 12, 15 or 20, and
  the selftest forbids warnings. I also checked by hand (a scratch script, deleted
  afterwards) that the decoder's address and extended texts and the bit count match every
  message, for random timing and the fast and slow corners, on two seeds.
- Clock 50 MHz. 10 messages: at most 9 x 47.25 ms + a 20-bit frame (about 41 ms) + lead and
  tail, about 23 M clocks, under 40 M. I used 10 rather than 12-16 to keep the RTL run short.

## Messages (messages(rng))
Ten frames, all three versions: 12-bit all zeros (shortest frame), 12-bit all ones, 20-bit
all ones (longest frame), a 15-bit frame with address 255 and command 0 or 127, a 15-bit
frame with address 0/0x55/0xAA, a 20-bit alternating-bit frame, one random frame of each
version (each field 0 or max with 15 % chance each, else uniform), shuffled, and one frame
sent twice back to back (a held key, the protocol's normal repeat). Each frame is one
message; the receiver must report repeats too. Message = {"bits", "command", "address"}
plus "extended" only for 20-bit frames (a receiver cannot know a field that is not sent).
Payload bits = the frame's data bits (12, 15, 20); the start burst is framing.

## Timing (stimulus) and why
The spec gives nominal times and no tolerances. I used what real senders and receivers do:
| parameter | random range | spec basis |
|---|---|---|
| unit T, per frame | 570-630 us (+-5 %) | Modulation (600 us); tolerance: remotes run on ceramic resonators / RC clocks and firmware loops; universal and learning remotes add more. +-5 % is my choice of a realistic band. |
| mark skew, per frame | +-36 us | demodulator output stretches or shortens bursts by a few carrier cycles (module datasheets allow several cycles); the following space changes oppositely, so the bit period stays nT |
| edge jitter, per edge | +-12 us | about half a 40 kHz carrier cycle (burst start/stop granularity, demodulator delay) |
| frame period, start to start | 75 T = 42.75-47.25 ms | 45 ms repeat period, scaled by the same sender clock |
| lead idle | 0.1-2.1 ms after 1,000 idle samples | not a protocol parameter |
| idle after last frame | 3 ms | enough for any receiver to see the frame has ended (> 1 T) |
Total mark error is at most +-60 us (36 + 2 x 12). Worst-case widths: 0 mark 510-690 us,
1 mark 1080-1320 us, space 510-690 us, start 2220-2580 us: the 0/1 decision threshold
(around 1.5 T) and the end-of-frame detection (space > about 1.2 T) both keep clear
margins, and so does the reference decoder's +-30 % window.
I used the 45 ms repeat period as the gap between all frames, also between different
keys: it is the shortest spacing a real remote produces, so it does not pad the signal.

## Corners (jitter 0 at every corner, skew at its +-60 us end)
- `fast`: T = 570 us, marks 60 us short (spaces long), period 42.75 ms, lead 0.1 ms.
- `slow`: T = 630 us, marks 60 us long (spaces short), period 47.25 ms, lead 2.1 ms.
- `fast_wide`: T = 570 us, marks 60 us long (shortest spaces: 510 us).
- `slow_narrow`: T = 630 us, marks 60 us short (longest spaces: 690 us, the hardest case
  for telling an in-frame space from the frame's end; still only 1.15 T).

## Unsure about
- The +-5 % T tolerance and the +-60 us mark distortion are my judgement, not spec figures.
- Real Sony remotes send each key at least about three times; I send each message once
  (plus one held-key repeat), because one message = one frame on the wire.
- Gaps between different key presses are in reality longer and arbitrary; I used the
  shortest real spacing (45 ms) so as not to pad the signal.
