# flexray: examiner's notes

Spec relied on (from memory, no network): FlexRay Communications System Protocol Specification
v3.0.1 (FlexRay Consortium, 2010; ISO 17458-2): ch. 3.2.1.1 (TSS, FSS, BSS, FES, DTS coding),
3.2.1.2 (channel idle delimiter), ch. 4.2 (header fields; 4.2.3 null frame, 4.2.5 startup implies
sync, 4.2.6 payload length in 2-byte words), 4.5.1 header CRC, 4.5.2 frame CRC, Appendix A
(cChannelIdleDelimiter 11, cClockDeviationMax 0.0015, cCrcInit A/B, cStaticSlotIDMax 1023,
cSlotIDMax 2047, cCycleCountMax 63), Appendix B (gdTSSTransmitter, gdMinislot, gdMacrotick ranges).

## Settings
- Channel A, 10 Mbit/s: the standard and by far the most common FlexRay rate. 50 MHz chip clock:
  exactly 5 clocks per bit. A longest frame (254 bytes, dynamic) is ~2,700 bits = 13,500 clocks,
  far under 40 M, so SAMPLERATE stays 50e6.
- Decoder options fixed: channel_type A, bitrate 10000000. One channel (pin 8 = uo_out[0], push-pull,
  HIGH idle), i.e. the TxD/RxD logic-level stream. TxEN is not judged (the decoder has no such input).
- ANNOTATION = frame-crc. Chosen over data-byte because data-byte texts exist only for payload bytes
  (null-frame/zero-length frames give none, and ID, cycle, indicators, length are not in them),
  while there is exactly one frame-CRC text per frame, its value is a 24-bit function of every header
  and payload bit, and its "(OK)" is the decoder's own CRC verification. Any content error (wrong ID,
  cycle, flag, length, data byte, bit order, CRC init) changes the text. In addition limits() checks
  every edge of every frame against the frame's expected bit sequence, so content and coding are
  both checked bit-exactly.

## Messages
10-14 frames per test, 4-6 of them dynamic. Each test contains: static IDs 1 and 1023, dynamic IDs
1024 and 2047; dynamic payloads of 0 and 254 bytes; one null frame (static, all-zero data, PPI 0); one
startup frame (sync=startup=1); one sync-only frame; cycle 0 and 63; one all-0x00 and one all-0xFF
payload (long runs: only BSS edges). Static frames share one length per test (gPayloadLengthStatic is
a cluster constant), drawn from {12, 254, random even 14..252}. PPI random when payload >= 12 bytes
(room for a network-management vector of up to 12 bytes or a 2-byte message ID), else 0. Sorted by
(cycle, static before dynamic, id) as a schedule would send them. Sync/startup flags are drawn per
frame (not "one sync slot per node") -- a simplification; the transmitter cannot tell.
Payload bits: 8 per data byte + 11 id + 6 cycle + 4 indicator bits + 1 static/dynamic flag (the
reserved bit and payload length are not information: 0 and len/2). Budget = len(data) + 3 + 4 words.

## Limits (limits())
- Bit time: cClockDeviationMax +-0.15 % (App. A). Every edge of a frame n bits after its TSS
  falling edge must be within 0.0015*n*5 + 0.5 clocks of n*5 clocks. At whole chip clocks this means
  5 clocks per bit with no jitter early in a frame (a lone 1-clock slip passes only after ~67 bits).
- TSS length 3..15 bits. UNSURE: v2.1A gives gdTSSTransmitter 3..15; I think v3.0.1 may allow 1..15.
  I used 3..15, valid under both; TASK.md says so, so a hand-in is never surprised.
- DTS: LOW part >= 1 bit (3.2.1.1), then a HIGH bit. The real end of the LOW part is the next minislot
  action point; there is no schedule here, so I fixed gdMinislot = 6 MT of gdMacrotick 1 us (typical,
  inside App. B ranges) and bound the LOW part to < 1 minislot = at most 60 bits. Invented setting;
  stated in TASK.md.
- Idle: >= cChannelIdleDelimiter (11) HIGH bits after the FES HIGH bit (static) or DTS HIGH bit
  (dynamic) before the next TSS, and >= 11 HIGH bits before the first TSS. No maximum gap; the static
  slot / cycle timing (gdStaticSlot, action point offset, cycle length) is not modelled -- that would
  need an invented cluster schedule and the decoder does not see it.
- Structure the decoder skips: FES values, DTS, CID length, TSS length -- all checked via the edges.
- Power-up: a LOW level from sample 0 until setup() first drives the pin HIGH is ignored (the decoder
  only shows a harmless CAS for it). Any other extra edge, or a missing frame, fails.

## Clocks
MAX_CLOCKS 5,000,000: synth traces are 40k-150k clocks; a hand-in that buffers each frame from the
host first needs at most ~2,100 host words per test (~4,000 bytes); even at ~200 clocks per host write
over SPI that is < 0.5 M, plus < 0.2 M of frames: > 5x margin. TAIL_CLOCKS 20,000 (> one longest frame
+ CID, so the decoder closes the last frame even if finish() returns a little early).

## Broken waveforms (all FAIL in the selftest)
- crc_channel_b: frame CRC seeded with channel B's init 0xABCDEF (wrong channel config).
- lsb_first: every byte sent LSB first.
- slow_bss: BSS HIGH bit one clock too long (per-byte loop overhead, 2 % slow); the decoder resyncs
  and decodes it, limits() rejects the bit time.
- short_idle: only 3 HIGH bits between frames (CID missing).
- no_fes: FES left out (decoder does not check it; limits() does).
- no_dts: dynamic frames without DTS.
