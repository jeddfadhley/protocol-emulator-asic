# em4100 receive round: examiner's notes

## Spec relied on
EM Microelectronic datasheet "EM4100 Read Only Contactless Identification
Device" (from memory; no network here, so I cannot check section numbers. I
cite sections by their titles):
- "Memory array": 64-bit frame. 9 header 1s, 10 rows of 4 data bits + even
  row parity, 4 even column parity bits, stop bit 0. The first 8 data bits are the
  version/customer number and the last 32 are the data bits. The frame is sent
  cyclically for as long as the chip is powered by the field.
- "Data rate / coding": Manchester. The standard part is RF/64 (64 carrier
  periods per bit); RF/32 and RF/16 are mask options.
- "Electrical characteristics": coil (carrier) frequency 100-150 kHz.

## Settings
- `datarate` 64, `coilfreq` 125000: the standard EM4100 / 125 kHz reader.
  With these options the decoder's bit width is 25,600 clocks and its
  long/short threshold is 0.75 of that (19,200).
- `polarity` active-high (the decoder default). Working through the decoder
  shows that it reports each bit as the inverse of its second-half level, which
  is the same as its first-half level. So "active-high" means "1 = high then low".
  The datasheet's polarity applies to the coil (modulator on or off), not to a
  reader's demodulated output, which can be either way depending on the front end. I
  fixed the convention in TASK.md explicitly as "first half = bit value".
- Idle high. The decoder treats the first edge after idle as a mid-bit edge,
  so the idle level has to equal the first-half level of a header 1. Otherwise it
  locks to the wrong phase and the first frame is lost. A real
  receiver should sync on the long pulse at the header start anyway.
- Annotation `tag`: the whole 40-bit ID (customer + data) in one text,
  "Tag: %010X". That is the most message content in one class.
- Message = {"customer": 0-255, "data": 0..2^32-1}: the two fields the
  datasheet names. Payload 40 bits. W = 12 x (5 + 4) = 108, so the host can read 496 words.
- Pin: ui_in[0] (bit 16). There is one line.

## Messages
12 per test (a fixed number; frames are a fixed length, so "varied lengths"
does not apply). 5 are drawn from edge cases: all 0 (only short pulses), all
F (every row parity 0), 7F7F7F7F7F (the longest legal runs of 1s, 8 in a row,
next to the header-like pattern), A55AA55AA5, single set bits at both field
ends, and EFEEEEEEEE (parity 1 in every row). The other 7 are uniformly random. All are shuffled.

## Timing (each drawn from rng; corners in brackets [fast / slow])
- Carrier f: uniform 100-150 kHz per frame [150 / 100], from "Electrical
  characteristics". In a real system the reader fixes f. Here the receiver
  does not generate it, so it must accept the whole range the tag accepts.
  Bit = 64/f = 427-640 us. Drawing f per frame (different tags/readers) is
  stricter than drawing it per signal, which I preferred.
- Duty distortion: per frame, high pulses longer by s (and lows shorter)
  with s uniform in +-2 carrier periods [-2 / +2]. Edge jitter: each edge
  uniform within +-1 carrier period [fast/slow: alternating -1/+1 and +1/-1,
  so successive intervals change by 2 periods]. The spec gives neither,
  because the tag switches synchronously to the carrier. Both come from the
  reader's envelope detector and comparator. I chose a few carrier periods
  as what real front ends show (an RC/comparator demodulator smears edges
  by a few periods). This is my judgment, not a cited figure.
  Decoder margin check: at 150 kHz a long pulse can be as short as 21,333 -
  667 - 667 = 20,000, which is more than 19,200. At 100 kHz a short pulse can
  be as long as 16,000 + 1,000 + 1,000 = 18,000, which is less than 19,200.
- Lead idle before the first frame: 1-4 ms [1 / 4].
- Between frames: with probability 1/2 no gap (back-to-back, as a tag
  repeats its frame) [fast: always back-to-back]. Otherwise the tag leaves.
  It has already sent 1-8 header 1s of its next repetition [fast 1 / slow
  8], then the line returns high for 1-4 ms [1 / 4] [slow: always leaves].
  The spec gives no gap figure, and a real tag swap takes far longer. I kept
  the gaps short so the signal is not padded.
  The last frame is always followed by such a cut repetition. This is needed:
  stop bit 0 ends at the idle level, so without a later edge the decoder
  would never report the last stop bit. It is also realistic, since a tag
  does not stop exactly at its stop bit. Cuts stay inside the header (no
  more than 8 1s), so a cut never looks like data and nine 1s in a row
  always mean a header.
- Signal length: fast about 16.5 M clocks, slow about 30.0 M. That is under 40 M, so the clock stays at 50 MHz.

## Corners
"fast": 150 kHz, skew -2, frames back-to-back, 1 cut bit at the end, 1 ms lead.
"slow": 100 kHz, skew +2, every frame followed by 8 cut bits + 4 ms gap, 4 ms lead.
In both, the jitter alternates at full size.

## Unsure
- The datasheet section titles and URL are from memory.
- The duty-distortion and jitter magnitudes are my choice; the spec has none.
- A tag removed mid-payload would leave a broken frame on the wire. I did
  not model that because the sigrok decoder flags such a frame with parity
  ERROR annotations, which the selftest forbids. Cuts are therefore limited to the header.
- Back-to-back frames from *different* IDs do not happen physically (one
  tag repeats one ID). The bit stream is still exactly what a
  continuously-transmitting tag produces at a frame boundary.
