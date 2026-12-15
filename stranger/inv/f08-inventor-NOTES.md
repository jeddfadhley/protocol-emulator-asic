# f08 (parallel with strobe): inventor's notes

Two protocols, both on four sender-driven wires, all idle 0, RATE_TOL 5 %,
jitter +-2 samples per edge. They differ in substance:

| | f08a OTQ-4 | f08b SWL-4 |
|---|---|---|
| strobe | none; the XOR of all four wires flips once per symbol | dedicated STB wire, one RZ pulse per symbol |
| data coding | transitions (which wires toggle) | levels latched at the STB rise |
| bits / symbol | 3 (odd-weight toggle mask of 4 wires) | 4 (3 data levels + STB pulse width) |
| cross-wire rule | edges of one symbol coincide (12-sample window) | data must keep out of [rise-12, fall+12] |
| end of message | closing event returns bus to 0 (column parity) | gap only; data then returned to 0 |
| unit / check | 12-bit words, mod-509 digit hash | bytes, rotate-left-XOR seeded 0xA5 |

## f08a OTQ-4 (Odd-Toggle Quad)

Nearest known:
- IEEE 1355 / SpaceWire Data-Strobe (DS) encoding: two wires, exactly one
  toggles per bit, so D XOR S is a recovered clock. OTQ-4 shares the idea
  "the XOR of the wires is the clock" but toggles 1 OR 3 of 4 wires per
  symbol, and the WHICH-WIRES set is the value (3 bits/symbol). In DS the
  data wire carries the bit level and the strobe is complementary; OTQ-4
  has no data/strobe roles at all.
- Delay-insensitive 1-of-4 transition codes / LEDR: one wire toggles per
  symbol (2 bits). OTQ-4 uses the odd-weight masks (weights 1 and 3, eight
  of them) and is NOT delay-insensitive: simultaneous edges are grouped by a
  fixed 12-sample window and symbols come on a 50-sample cadence.
- m-of-n return-to-zero codes (2-of-4 etc.): fixed weight with a spacer
  between symbols; OTQ-4 has no spacer and variable (odd) weight.
- NRZI per lane with a toggle strobe (DDR-like): would be the special case
  where one wire always toggles; in OTQ-4 the "parity" wire P toggles only
  for even-weight digits, so no wire is a clock.
- The closing event (bus back to all-zero, which makes every message an
  even number of symbols and gives a free 4-bit column parity) and the
  4W+3 structure that guarantees the closing mask is odd are, as far as I
  know, specific to this design.

## f08b SWL-4 (Strobe-Width Latch)

Nearest known:
- Centronics / IEEE 1284 compatibility mode: data levels + a strobe pulse
  latching them. Differences: only 3 data wires; the strobe's WIDTH carries
  a fourth data bit (short 40 / long 80 samples); no BUSY/ACK handshake
  (one direction only); explicit timing windows; gap-framed messages with
  a check byte.
- IEEE 1284 nibble mode: 4 status lines + handshake; SWL-4 has no handshake
  and the nibble is split between levels and a pulse width.
- Pulse-width coded single-wire protocols (e.g. LED-strip style): width
  carries the bit; here width carries only the MSB and the strobe edge also
  latches a parallel 3-bit field, which none of those do.

## Design decisions

- Exact integer windows in samples are stated in each SPEC and are the law;
  they cover 5 % rate + 2x2 samples jitter + 1 sample rounding (nominal
  +-5 %, +-5 samples). So two receivers cannot disagree on a borderline
  measurement: both compare integers to the same inclusive bounds.
- "Margin >= 200 ns across wires": f08a accepts up to 12 samples (240 ns)
  skew inside one event while the sender keeps <= 4; f08b's keep-out is 12
  samples (240 ns) while the sender places data 30 samples from STB edges.
- Gap threshold 250 samples, far above the longest in-message interval
  (58 in f08a, 68 in f08b) and below the shortest sender gap (300 x 0.95).
  Intervals between those are errors, not ambiguity.
- Cut-off is decided by one number in both: the capture must continue for
  >= 250 samples after the last event (f08a) / last STB fall (f08b).
- f08b: data-wire edges outside keep-out windows (also in gaps) are
  explicitly allowed and ignored. I chose permissive-but-explicit over a
  stricter "data must be 0 between messages" rule because the stricter rule
  needs more definitions (when exactly a gap starts) and so more room for
  two readers to differ. Consequence: some damaged copies (a data pulse
  dropped or cut in a gap) are ACCEPTED, correctly, by both decoders.
- f08a: every edge belongs to an event; nothing is ignored, so almost every
  mechanical damage is rejected (dropped pulse -> even-weight mask).
- Checks are simple arithmetic (mod 509 hash; rotate-XOR) rather than CRCs,
  so a reader can implement them from two lines and a worked example.
- Words of 12 bits in f08a because 3-bit digits divide 12; bytes in f08b
  because 4-bit nibbles divide 8.

## Verification done

- kit/selftest.py: SELFTEST OK for both folders.
- I wrote a second decoder for each from SPEC.md only, in a different style
  (per-wire edge lists, sample scanning), ran the kit's agreement check
  (AGREE 0 failed of 76 for each) and a fuzz of 1500 captures per protocol
  with 1-3 stacked perturbations of every kind: 0 disagreements.

## Unsure

- Whether a reviewer sees OTQ-4 as "DS encoding widened". I believe the
  value-in-toggle-set coding, odd-weight restriction, closing event and
  fixed-cadence grouping make it a different protocol, not a constant change.
- Scale_out damage (12.5 %) is rejected mostly by 1-sample margins (e.g.
  intervals of 59 or 41 in f08a). That is deterministic but the windows'
  edges are where a careless second decoder (using < instead of <=) would
  differ; the SPECs say "inclusive" explicitly for that reason.
