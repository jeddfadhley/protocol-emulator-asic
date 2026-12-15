# x00 (dry run): inventor notes

Two one-wire protocols. Both are run-length coded (the only practical
choice on one push-pull wire with no clock), but they differ in substance:
what the runs mean, which levels carry data, how a frame ends, how its
length is known, and how errors are caught.

| | x00a TRIRUN | x00b TICKTOCK |
|---|---|---|
| idle | low | high |
| symbol | every run (both levels) is a trit, 3 lengths | high run = 1 bit (2 lengths); low run = sequence counter, not data |
| grouping | 2 runs = 9 values: 8 octal digits + END | 1 bit per high/low pair |
| frame length | self-delimited by the END value (no length field) | length field in the header |
| check | position-weighted octal sum (two mod-8 digits) | CRC-8, poly 0x9B, init 0xFF |
| message | `[bytes]`, 1..16 bytes | `{"tag": 0..15, "data": 0..15 bytes}` |

## x00a TRIRUN

Nearest known protocols and how it differs:
- SAE J2716 SENT: one data nibble per falling-to-falling interval (12..27
  ticks) with a fixed low pulse, a calibration/sync pulse, a status nibble,
  fixed frame length and CRC-4. TRIRUN uses *every* run of either level as
  a separate ternary symbol (no fixed pulse), only three lengths, pairs of
  runs as a 3B2T block code whose spare ninth value terminates the frame,
  variable frame length with no length field, and a mod-8 sum check.
- Pulse-distance/pulse-width IR codes (NEC, RC-5 style, Sony SIRC): binary,
  only one level varies. TRIRUN is ternary on both levels.
- Ternary line codes (4B3T, MMS43, 3B2T in ISDN/Ethernet PHYs): ternary in
  amplitude (three voltage levels). TRIRUN's ternary is in time, on a
  two-level wire, and uses the unused code point as a frame delimiter.
- Fletcher checksum: the check is Fletcher-like (running sum and sum of
  sums), but over 3-bit digits mod 8, as two digits sent in the same code.
Design decisions:
- Pair = (low run, high run) so that every frame, which starts with a high
  SYNC leaving low idle, ends on a high run whose fall to idle is the
  natural end; the END value (2,2) is unambiguous because data uses 0..7.
- Bytes are packed into octal digits with zero padding; m = ceil(8n/3) is
  injective for n = 1..16, so the receiver recovers n from the digit count
  and must reject any other count and nonzero padding.
- Unit 1 us (trits 50/75/100 samples). Worst case at 5 % and +-2 samples
  jitter (+-1 rounding): 50 -> 42..58, 75 -> 66..84, 100 -> 90..110, 200
  -> 185..215. Windows 40..60, 65..85, 90..110, 180..220 contain these
  with gaps between windows, so the receiver is strict (anything between
  windows is an error). The 90..110 window is tight at the slow/fast
  corners by design; the selftest corners exercise exactly those ends.

## x00b TICKTOCK

Nearest known protocols and how it differs:
- WS2812-style single-wire LED data and Dallas/Maxim 1-Wire: fixed bit
  period with the duty cycle carrying the bit; 1-Wire is open-drain and
  bidirectional. TICKTOCK has no fixed bit period: the high run carries the
  bit and the following low run carries no data at all but a mandatory
  mod-3 cycling length (1, 2, 3 units), restarted per frame. That counter
  is the distinctive part: a dropped or inserted run changes the expected
  phase and is caught at the next low run, without waiting for the CRC.
- NEC/SIRC IR pulse-distance/pulse-width codes: binary in one level, but
  the other level is a constant space; no sequence information.
- SENT: see above (multi-level nibbles, fixed length).
- The CRC-8 itself is the known CRC-8/WCDMA polynomial with a 0xFF seed and
  no reflection; only a component, not the protocol.
Design decisions:
- Idle high, START is a 4.8 us low; each bit is TICK then TOCK so every
  frame ends on a low run and the rise to idle closes it.
- Length in the header's low nibble (0..15 data bytes), tag in the high
  nibble; frame bit count = 8 x (len + 2) is known after bit 7.
- Unit 0.8 us (40 samples). Worst cases: 40 -> 33..47, 80 -> 71..89,
  120 -> 109..131, 240 -> 223..257; windows 30..50, 68..92, 108..132,
  220..260. A TOCK in the right window set but with the wrong count is a
  sequence error; outside all TOCK windows a timing error (both reject).

## Shared decisions (both protocols)

- All durations are given in samples with inclusive integer windows, and
  run length is defined as a count of samples, so two decoders cannot
  differ by rounding. The decoding procedure is written as numbered steps
  with "first error invalidates the capture", because only accept/reject
  and the accepted messages have to agree.
- RATE_TOL = 5 % (above the 2 % minimum) and +-2 samples jitter per edge.
- Inter-frame idle: nominal >= 1000 samples, receiver requires >= 900, no
  upper limit (so a stretched gap is still valid; both decoders agreed on
  that case in the damage set). The first run of a capture may have any
  length; the capture must end at idle level, otherwise "cut off".
- Only bit 0 of each sample is read (one wire).
- Corners: nominal; fast (rate -5 %, edge jitter alternating +2/-2 so
  half the runs are 4 samples shorter); slow (mirror image).
- Broken senders are realistic mistakes: A: swapped check digits, clock
  15 % fast, short inter-frame gap, missing END, trits of a pair swapped;
  B: counter restarted per byte, CRC seeded 0x00, CRC omitted, clock 12 %
  slow, short gap.

## Checking done

`python3 kit/selftest.py` prints SELFTEST OK for both folders. I also wrote
a second decoder for each protocol from its SPEC.md only, structured
differently (scratch/dec2a.py, scratch/dec2b.py), and ran the organiser's
agreement function (scratch/agree.py): AGREE, 0 failures of 79 cases for
each protocol, including all damaged copies.

## Unsure of

- Whether a reviewer will consider TRIRUN too close to SENT. I believe the
  per-run ternary alphabet on both levels and the delimiter code point
  make it a different protocol, not SENT with constants changed.
- Whether "one-wire" in the family means exactly one wire; I took it
  literally (both protocols use one wire), so the swap_wires damage falls
  back to drop_pulse.
- The tight trit-2 window (90..110 for worst case 90..110) leaves no
  margin beyond the declared tolerance; this is intentional (strict), but
  a hardware sender at exactly the tolerance limits has no slack.
