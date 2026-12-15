# Examiner notes: sae_j1850_vpw (receive round)

## Sources
- SAE J1850 (Class B Data Communications Network Interface; I worked from
  memory of the 1994/2006/2015 editions): frame format (SOF, header, data,
  CRC, EOD/EOF, IFS), header byte bits (priority PPP, H, K, Y, ZZ), CRC-8,
  VPW symbol definitions and the VPW 1X symbol timing table (Tv1..Tv6,
  transmitter and receiver limits).
- SAE J1979 (OBD-II) for the common use of the three-byte header and to
  check the CRC against a known request (68 6A F1 01 00 -> CRC 0x17).
- I have no network, so the section and table numbers are not given; TASK.md
  names the parts by title (frame format, header byte, VPW symbol timing
  table, symbols Tv1..Tv6).

## Settings
- VPW **1X** (10.4 kbit/s average): the standard speed in J1850 and the one
  every OBD-II VPW vehicle uses. 4X is a GM-specific diagnostic speed-up, not
  the default.
- Bus polarity: active = high, idle passive = low. That is how the J1850
  VPW bus looks (passive pulled low, active ~7 V) and what the decoder
  assumes (it has no polarity option).
- Three-byte consolidated header (H = 0), as used by OBD-II and most VPW
  traffic. Single-byte headers exist in J1850 but would be parsed as three
  header bytes by the decoder, and the byte stream would still be fine;
  I fixed H = 0 so the message format is one shape.
- K = 1 (no IFR) in every header. The chip only listens; with K = 1 the
  protocol forbids an in-frame response, so the bus monitor sees just the
  sender's frame. That is the "no reply" case the task allows. With IFR the
  decoder (no IFR support) would flag EOD as unknown anyway.
- Pin: ui_in[0] (bit 16). One line.
- Clock 50 MHz: the longest signal (slow corner) is about 5.5 M clocks.

## Annotation class
`byte`: one annotation per frame byte, header, data and CRC. That is
all the message content (and the CRC). The field classes split the same
bytes over several classes and drop nothing extra; `byte` carries the most.
Texts are lower-case two-digit hex; expected() computes the CRC.

## Messages (12)
- `{"header": [h0, h1, h2], "data": [1..8 bytes]}`. CRC left out (a check
  field the host may drop).
- Data length 1..8: J1850 caps a frame at 12 bytes from header to CRC
  (3 + 8 + 1). At least one data byte, so the frame has the 4+ bytes the
  decoder needs before the CRC without a warning. Each run has two 1-byte
  and two 8-byte messages; the rest are drawn at random.
- h0: priority 0..7 (one message has 0, one has 7), H=0, K=1, Y and ZZ random.
- h1/h2 random; one message has target/source 0x00/0xFF (or the reverse).
- One message has all-0x00 data (passive short / active long alternating)
  and one has all-0xFF data (passive long / active short); the others are
  random.
- Payload bits = 8 x (3 + len(data)).

## Timing (J1850 VPW 1X symbol timing table, transmitter limits, us)
| Parameter | min | nom | max |
|---|---|---|---|
| Tv1 short symbol | 49 | 64 | 79 |
| Tv2 long symbol | 112 | 128 | 145 |
| Tv3 SOF | 182 | 200 | 218 |
| Tv6 IFS (passive end of frame to next SOF) | 300 | - | (none; 600 here) |
Each symbol width is drawn uniformly and independently in its transmitter
window, in whole clocks. That stays within the spec (every symbol may fall
anywhere in its window) without being tighter than it.
The receiver limits (short 34..96, long 96..163, SOF 163..239, EOF > 239)
are wider, which is what makes a receiver built to the spec safe.
The gap after each frame (and the idle before the first) is 300..600 us. The
spec gives no maximum idle time; 600 us is my bound for a busy bus (do not
pad) and I say so in TASK.md. TAIL_CLOCKS = 20,000 (400 us) gives the
decoder more than its 240 us EOF wait after the last gap.

## Corners
- `fast`: every symbol at its minimum, gaps 300 us.
- `slow`: every symbol at its maximum, gaps 600 us.
- `narrow`: short symbols at max (79), long at min (112), SOF min, gaps min:
  the closest short and long can be.
- `skew`: active symbols (and SOF) at max, passive at min, gaps min:
  asymmetric wave shaping (rise vs fall delay), the realistic way a
  transmitter's widths go wrong.

## Unsure
- The exact transmitter limits are from memory (49/64/79, 112/128/145,
  182/200/218, IFS >= 300). They are inside the receiver limits I am more
  sure of (34/96, 96/163, 163/239, 239, 280), which the sigrok decoder also
  uses, so a spec-built receiver is safe either way.
- The 12-byte frame limit: I read it as header + data + CRC <= 12 bytes
  with no IFR. J1979 limits OBD frames to 7 data bytes; I allow 8 per J1850.
- Independent uniform per-symbol jitter is harsher than a real crystal-timed
  node (which mostly has a fixed offset plus wave-shaping asymmetry), but
  the spec gives only per-symbol windows, so I use the whole window.
