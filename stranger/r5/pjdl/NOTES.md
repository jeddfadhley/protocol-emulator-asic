# Examiner notes: pjdl (Round 5)

## Sources
- PJDL specification v4.1, https://www.pjon.org/PJDL-specification-v4.1.php
  (also in the PJON repository as the SoftwareBitBang strategy's
  specification). From memory; no network in this session. Sections used:
  *Communication modes* (mode table: mode 1 = data bit 44 us, pad bit
  116 us), *Medium access control* (carrier sense: the medium must be low
  for a byte duration plus a small random time before transmitting),
  *Byte transmission* (each byte is preceded by a synchronization pad, a
  high pad bit then a low data bit; data bits LSB first), *Synchronization*
  (receiver syncs on the pad's falling edge and samples the data bits from
  there), *Frame transmission* (frame initializer = 3 sync pads, then the
  bytes), *Synchronous response* (optional; after the frame the transmitter
  emits short 1/4-bit pulses while waiting for a reply).
- The decoder (decoder/pjdl/pd.py) was read only to learn what it checks
  and what text it shows; nothing from it is in TASK.md.

## Settings
- Mode 1: the spec's first/standard mode and the reference implementation's
  default. Decoder options `mode=1`, `idle_add_us=4` (its default).
- Clock 50 MHz: the shortest frame (1 byte) is 3x160 + 512 us = 992 us =
  49,600 clocks, far below 40 M. 44 us = 2200 clocks, 116 us = 5800 exactly.
- Pin: trace bit 8 = uo_out[0]. PJDL's idle level is LOW (pull-down), and
  with no synchronous response nobody else drives the wire, so a uio pin
  (pulled up, idle high) would be wrong; an output-only pin is right.
  uo_out may start high from the reset strap: limits() ignores a high level
  present from sample 0 up to its first falling edge (setup bringing the
  line low), and TASK.md says setup() must drive it low.

## Messages
- One message = the bytes of one PJDL frame (list of 1..255 ints 0..255).
  PJDL is a link layer and frame content is opaque to it; I do not ask for
  a PJON packet (header/CRC) because that is another layer, and the
  decoder does not look at it. TASK.md says explicitly to add nothing.
  255 = the most a PJON 8-bit length field allows; PJDL itself has no limit.
- 12 frames per run: lengths 1, 2, 255, one of 100..200 and eight of
  3..64, shuffled. Every third frame draws from extreme byte patterns
  (00, FF, 55, AA, 01, 80, 7F, FE, 0F, F0), the rest uniform. Forced: the
  first frame starts with 0x01 (not a bit palindrome, so bit order shows),
  a frame ends with FF FF (pad directly after a high data bit: no rising
  edge, tests the back-to-back rule) and one ends with 00.
- Payload bits = 8 x bytes; host budget ceil(bits/8)+4 words per frame.
- No synchronous response: not requested, so no peer and no peers().

## Annotation
- `frame_bytes`: one text per frame, "INIT" followed by every byte in hex.
  It carries the whole message plus the frame initializer, and it shows
  "SYNC"/"SHORT"/"WAIT" for missing initializer pads or ack-wait pulses,
  so those mistakes change the text. (`byte` only carries single bytes.)
  The decoder closes a frame on the next frame initializer or after
  512 + 4 us of low line; TAIL_CLOCKS = 2 ms covers the last frame.

## Limits (limits())
1. Bit times, Communication modes + Byte/Frame transmission: every edge
   of a frame is timed from the latest sync-pad falling edge (the spec's
   receiver synchronization point; the first pad from its rising edge) and
   must be within +-5% of the nominal distance; each pad bit with a visible
   rising edge must be 116 us +-5%. Consequence: bytes and initializer pads
   must follow each other with no pause (the next pad fall is 160 us or
   512 us after the previous one).
   UNSURE: the spec gives exact durations and, as far as I remember, no
   tolerance (the decoder's own comment says so too, and it uses +-10% /
   1.5 us, its own choice). I chose +-5%: half the decoder's acceptance,
   wide enough for a jittery software transmitter ("Jittering" is in the
   name), and since it is measured from each sync point it also bounds the
   in-byte drift so that the receiver's mid-bit samples stay well inside
   their bits. At 50 MHz exact timing is easy, so this does not make the
   task harder; it rejects e.g. a 108 us pad, which the decoder accepts.
2. Medium access control: line low for at least one byte time (512 us)
   before every frame, measured from the end of the previous frame's last
   data bit (or the trace start / setup's falling edge). The spec's "plus a
   small random time" is >= 0, so 512 us is the floor; no upper limit
   except MAX_CLOCKS. UNSURE whether the spec means exactly a byte (pad +
   9 data bits = 512 us); I took the decoder-independent reading that a
   byte is its whole transmission time including its sync pad.
3. No extra edges between frames or after the last one (no ack-wait
   pulses, no glitches): follows from Frame transmission + not requesting
   a synchronous response.
- MAX_CLOCKS = 54 M (1.08 s): worst case of the draw (970 bytes, 12
  initializers, 12 minimum gaps, 20 ms setup) is 529 ms; more than 2x.

## Broken waveforms
- `msb_first`: bytes sent MSB first (decoder text differs).
- `slow_bits`: every data bit 6% long, as from a wrong clock assumption
  (bytes mis-sampled; the decoder loses sync).
- `short_pad`: pad bit 108 us instead of 116 (decoder accepts it; limit 1
  rejects it).
- `no_idle_gap`: frames only 100 us apart, no carrier-sense wait (decoder
  still decodes; limit 2 rejects it).
- `one_sync_pad`: frame initializer of 1 sync pad instead of 3 (decoder
  shows SYNC instead of INIT).
