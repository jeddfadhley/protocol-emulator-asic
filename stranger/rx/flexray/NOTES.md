# Examiner notes: flexray (receive round)

## Sources
- FlexRay Communications System Protocol Specification v3.0.1 (FlexRay Consortium, 2010;
  republished as ISO 17458-2). Used: ch. 3 "Coding and Decoding" (TSS, FSS, BSS, FES, DTS,
  channel idle delimiter, TSS truncation, bit synchronisation at the BSS falling edge); ch. 4
  "Frame Format" (4.2 header fields and their rules, 4.3 payload, 4.5 CRCs); ch. 5 (static
  and dynamic segments, minislot action points); App. A.1 (cClockDeviationMax = 0.15 %,
  cChannelIdleDelimiter = 11, CRC polynomials and init values, cPayloadLengthMax = 127,
  cSlotIDMax = 2047, cStaticSlotIDMax = 1023, cCycleCountMax = 63); App. B (gdTSSTransmitter
  3..15 gdBit, gNumberOfStaticSlots, gdActionPointOffset, gdMinislot).
- FlexRay Electrical Physical Layer Specification v3.0.1 (ISO 17458-4): asymmetric delay of
  the bus path (transmitter, receiver, star, cable) and TSS truncation.
- Everything is from memory of these documents (no network). Section numbers below chapter
  level may be off by one; the facts are what I am sure of.

## Settings
- 10 Mbit/s: the standard rate and the one every production FlexRay car uses (5 and 2.5
  are allowed but rare). Channel A (CRC init 0xFEDCBA). Decoder options fixed to these.
- Pin: the transceiver's RxD (idle high, 0 = low) on ui_in[0], bit 16. That is what the
  decoder reads and what a logic-level bus monitor sees. Single line; no reply lines.
- Clock 50 MHz. The longest signal is ~61,000 clocks, far under 40 M; no reason to lower it.
- Cluster: gNumberOfStaticSlots = 100. Static frames are IDs 1..100, dynamic IDs 101..2047.
  This fixes, from the message alone, which frames end with a DTS, and covers the full ID
  field range (1..2047) on the wire. Consequence: no static frame with ID > 100; I accepted
  that because a real cluster has one fixed static-slot count.

## Annotation class
`data-byte`: one text per payload byte. Payload is by far the largest part of a message (up
to 254 bytes vs 28 header bits). The header fields are not compared by the selftest, so I
check them separately with `_verify.py` (here, scratch): for 7 seeds x 5 timings, every frame
shows the right frame ID, cycle, payload length, PPI, null-frame, sync and startup bits,
reserved bit 0, header CRC OK, frame CRC OK, one CID per frame, one DTS per dynamic frame, no
CAS, no warning. Result: ALL OK.

## Messages (10..14 per test)
Dict `{ppi, nfi, sync, startup, id, cycle, data}`; `nfi` is the wire bit (0 = null frame).
Payload length field is implied by len(data)//2. Reserved bit (always 0) and CRCs are excluded:
not information. Payload bits = 4 + 11 + 6 + 7 + 8·bytes. Every test contains one of each:
ID 1/cycle 0/empty payload; ID 2047/cycle 63/127 words (254 bytes, dynamic); ID 100 with
100..127 words (static); startup+sync frame; sync-only frame; null frame (zero payload, PPI 0,
sync random); static PPI=1 (>= 12 bytes for the NM vector); dynamic PPI=1 (>= 2 bytes, message
ID); a frame of extreme byte values (00, FF, 80, 01, 55, AA); a plain dynamic frame. The rest
random. Header rules kept (ch. 4.2): startup implies sync; sync/startup/null only in static
segment. Not kept on purpose: a real cluster gives all static frames one payload length
(gPayloadLengthStatic) and a fixed schedule order; I vary lengths and order per frame to cover
the field's range. A monitor does not depend on either.

## Timing (drawn per frame unless noted; frames come from different nodes)
| parameter | range | source |
|---|---|---|
| bit time | 100 ns x (1 +-0.0015) | cClockDeviationMax, App. A |
| rising-edge asymmetry | -20..+20 ns, fixed per frame | EPL spec asymmetric delay (see below) |
| per-edge jitter | +-5 ns each edge | EPL spec (noise / ringing share) |
| TSS low | gdTSSTransmitter 3..15 bits (one per signal: cluster parameter) minus 0..1 bit truncation | App. B; ch. 3 / EPL TSS truncation |
| DTS low (dynamic frames) | 1..20 bits | ch. 3 DTS; ends at next minislot action point; 20 bits = 2 us, a small gdMinislot |
| idle after FES/DTS | 11 bits (CID) + 1..10 us | ch. 3 CID; App. B action point offset (>= 1 MT = 1 us) |
| lead idle | 1,000..2,000 clocks | selftest needs >= 1,000 |
| sub-clock phase | uniform per signal | real senders are not phase locked to the chip |

Where I was unsure: the EPL spec's exact asymmetry numbers. I remember a budget of a few ns
per component (transmitter, receiver, star) adding to a few tens of ns end to end at 10
Mbit/s, and the protocol's 8-sample voting/strobing tolerating that. I chose 20 ns (20 % of a
bit) fixed plus 5 ns random per edge: worst case a low run is 30 ns long and a high run 30 ns
short (or the reverse). The sigrok decoder (sample at mid-bit, resync on falling edges)
passes this at every corner and still passes at 25 ns asymmetry but fails at 30-35 ns, so the
signal is inside what a mid-bit sampler accepts, not at its edge. The upper idle bound (10 us)
is not a spec limit (idle may be longer); I cap it to keep the signal short, as the rules ask.

## Corners
Four, every parameter at an end: `fast_*` = bit time -0.15 %, TSS 3 bits fully truncated (2
bits seen), DTS 1 bit, idle CID + 1 us, lead 1,000 clocks; `slow_*` = bit time +0.15 %, TSS 15
bits untruncated, DTS 20 bits, idle CID + 10 us. `*_lowlong` = rising edges +20 ns, jitter
+5 ns on rising and -5 ns on falling edges (low runs 30 ns long, high runs 30 ns short);
`*_lowshort` = the reverse.

## Reply / receiver lines
FlexRay has no acknowledge or handshake; the signal is exactly what a monitor sees. Only RxD
is used; TxD/TxEN/BGE belong to transmitting nodes and the decoder does not need them.
