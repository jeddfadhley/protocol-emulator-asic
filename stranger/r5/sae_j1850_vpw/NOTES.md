# NOTES: hidden test for sae_j1850_vpw

## Sources
- SAE J1850 "Class B Data Communications Network Interface" (VPW part), from
  memory (no network): VPW symbol definitions; the VPW symbol timing table
  (Tv1 short, Tv2 long, Tv3 SOF, Tv4 EOD, Tv5 EOF, Tv6 IFS, transmitter and
  receiver columns, 1x mode); frame format and the 12-byte maximum frame
  length; consolidated 3-byte header (first byte PPP H K Y ZZ, H = 0 for a
  3-byte header); the CRC definition. I cite these by title, not by section
  number, because I am not sure of the section numbering across revisions
  (the decoder itself cites "1995 rev section 23.406", which is the SAE
  handbook page, not a J1850 clause).
- The decoder's receive windows (SHORT 35..96 "by the spec", LONG 96..164,
  SOF 164..240, IFS 240/280) agree with the receiver column I remember, which
  supports the transmitter column I use.

## Settings
- 1x, 10.4 kbit/s: the normal speed of every VPW node (GM Class 2, OBD-II);
  4x is a diagnostic/reflash mode only. The decoder detects speed from SOF,
  so there are no options.
- Pin: uo_out[0] = trace bit 8, push-pull. The decoder's `active = 0` means
  an SOF is a high interval, i.e. active = high, passive = low, as on the
  real bus (passive ~0 V, active ~7 V). A uio pin (pulled up, open-drain
  low) would have the wrong idle level, and there is no other node in this
  test, so a chip-only output is right.
- Clock 50 MHz: a frame is at most ~13 ms = 650 k clocks, far under 40 M.

## Messages
- One message = list of 4..11 bytes: 3 header bytes + 1..8 data bytes;
  with the CRC that is 5..12 bytes, the spec's full range. The first byte has
  H (bit 4) = 0 so it really is a 3-byte header. Each byte is random with a
  25 % chance of an extreme (0x00/0xFF; 0x00/0xEF for byte 0). Every draw has
  two frames of 1 data byte and two of 8, one all-zero frame (all short
  passive/long active symbols) and one all-ones frame.
- The first data byte (the decoder's "mode") is never 0x01: the pinned
  decoder's mode-1 branch raises (TypeError, formatting a tuple; it also
  uses undefined ss/es). Verified by running it. 0x01 is replaced by 0x41.
  This is a decoder bug, not a protocol constraint; I say nothing about it in
  TASK.md (any byte value is fine for the programmer's firmware).
- Payload bits = 8 x message length (header + data). The CRC is not payload:
  the chip computes it.
- 12 messages per run.

## Annotation
- "byte": one text per byte of every frame, header, data and CRC, as
  two-digit lower-case hex. This carries the whole message plus the CRC (so a
  wrong CRC fails on texts). The field classes split the same bytes up; the
  data class joins data bytes but drops the header.

## Limits (limits())
Transmitter column of the VPW symbol timing table, 1x, edge to edge on pin 8:
- Tv1 short symbol 62..66 µs; Tv2 long 126..130 µs; Tv3 SOF 198..202 µs.
  The decoder accepts 24..97 / 97..170 / 164..245 µs, so it would not catch
  a few-percent timing error.
- Tv5 EOF: passive >= 278 µs after the last frame (trace must end passive).
- Tv6 IFS: passive >= 298 µs between frames, and from reset to the first
  SOF (a node may transmit only after the bus has been idle for IFS). No
  upper limit on gaps (the spec has none for a transmitter).
- Frames are split at passive > 239 µs (receiver EOF threshold). Every
  symbol inside a frame must be a valid short or long; glitches fail (the
  decoder silently skips intervals <= 2 µs). Frame count = message count;
  symbols per frame = 8 x (bytes + 1).
- Unsure: I recall the transmitter tolerance as +-2 µs (62/66, 126/130,
  198/202, EOF min 278, IFS min 298). Some secondary sources quote wider
  transmit windows; I chose the table values I remember best, and they are
  easy to meet at 50 MHz (+-100 clocks).
- EOD (Tv4) and Break are not used: no in-frame response, no break.

## CRC
CRC-8, poly 0x1D, preset 0xFF, MSB first, sent inverted; check value of
"123456789" = 0x4B (verified in code).

## MAX_CLOCKS / TAIL_CLOCKS
- Worst case 12 frames of 12 bytes all-long symbols at max tolerance plus
  IFS: ~7.8 M clocks; MAX_CLOCKS = 20 M (> 2.5x, leaves room for setup and
  host time between messages). Synth traces are ~4.5 M clocks.
- TAIL_CLOCKS = 25,000 (500 µs) > EOF 280 µs and the decoder's 240 µs.

## Broken waveforms
- crc_not_inverted: CRC sent without the final ones' complement -> wrong
  last byte text.
- lsb_first: bytes shifted LSB first -> texts differ.
- clock_5pct_slow: every time 5 % long (timer computed for the wrong
  clock): the decoder still decodes it, the Tx limits reject it.
- short_ifs: 250 µs between frames (decoder closes frames at 240 µs, so it
  decodes fine) -> IFS limit rejects it.
