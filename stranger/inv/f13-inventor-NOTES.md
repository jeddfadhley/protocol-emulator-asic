# f13 notes (error-correcting on the wire)

Two protocols, both carrying a list of 1..16 bytes, both with an FEC code
that the receiver applies on every block and corrects silently:

| | f13a QUINTRUN | f13b WEAVE-8 |
|---|---|---|
| wires | 1 (LINE, idle high) | 2 (CLK, DAT, idle low) |
| modulation | self-timed: every run, either level, is a 5-ary symbol by its length | clocked: DAT sampled at every CLK edge (both polarities) |
| alphabet | GF(5) symbols | bits |
| code | [6,4,3] over GF(5) per byte (4 base-5 digits + 2 mod-5 checks): corrects 1 symbol | [8,4,4] binary per nibble, bit-interleaved over the frame: corrects 1 bit per codeword (so any DAT burst of <= 2N bits), rejects 2 |
| what the code repairs in practice | a run stretched/shrunk into a neighbouring symbol window (pulse stretch, a run measured wrong) | DAT glitches and dropped/added DAT pulses, which flip one or several consecutive sampled bits |
| framing | 5 us low START, header block = byte count, end = high >= 6 us | frame = CLK edges separated by <= 62 samples; header codeword = count-1; frame ends at >= 150 samples of CLK silence |

They differ in substance: wire count, self-timed multi-level runs vs clocked
binary, prime-field symbol code vs binary interleaved burst-tolerant code,
and the kind of damage each code repairs.

## f13a QUINTRUN: nearest known protocols and differences

- SAE J2716 SENT: nibbles as 12..27-tick intervals between falling edges,
  with a calibration pulse and a CRC-4. QUINTRUN: every run of both levels
  is a symbol (not edge-to-edge periods of one polarity), the alphabet is
  base 5 with 5 fixed absolute windows (no calibration pulse, no rate
  estimate), and the check *corrects* (SENT's CRC only detects). Bytes map to
  4 base-5 digits, values above 255 are an error after correction.
- IR remote codes (pulse-distance/pulse-width, NEC, SIRC) and 1-Wire: binary
  width coding, no FEC.
- Multi-level PWM / pulse-interval modulation in general: none I know of
  uses a GF(5) correcting code with one symbol per run.
- The code itself is the length-6 member of the q-ary Hamming family over
  GF(5) (parity-check columns (1,1),(1,2),(1,3),(1,4),(1,0),(0,1)). The
  family is textbook; the check equations, digit layout, header block and
  range rule are my choice. I expect a reviewer to judge the protocol, not
  the code family.

## f13b WEAVE-8: nearest known protocols and differences

- SPI / generic synchronous serial (clock + data): single-edge sampling,
  chip-select framing, no FEC. WEAVE-8 samples on both CLK edges, has no
  select line (a frame is a burst of CLK edges, ended by >= 3 us silence),
  a self-describing length header, and an FEC layer.
- IEEE 1355 / SpaceWire data-strobe: strobe toggles only when data does not,
  so exactly one wire changes per bit; parity per character, detects only.
  WEAVE-8's CLK toggles every bit and DAT changes only mid-bit.
- I2S, DDR memory buses: both-edge or word-clocked, no FEC.
- Teletext Hamming 8/4: also an [8,4,4] code per nibble, used for header
  bytes. WEAVE-8 uses a different bit order (data nibble first, then checks
  with syndrome labels 1110/1101/1011/0111) and, the main difference,
  interleaves all 2N data codewords bit by bit across the frame so that a
  burst of wrong DAT samples (a dropped or added DAT pulse) is spread over
  different codewords and corrected, while any codeword with two errors
  rejects the capture. Interleaving itself is a standard idea (CD CIRC etc.);
  its use here, with the frame length from an FEC-protected header, is mine.

## Design decisions

- No rate estimation in either receiver: every timing rule is a fixed
  integer window in samples, so two independent decoders cannot round
  differently. Windows are wide enough for RATE_TOL 3 % + 2-sample edge
  jitter + rounding with margin (f13a: >= 4 samples; f13b: CLK 43..57 inside
  38..62, DAT >= 19 samples from CLK against a limit of 11).
- Timing errors are never repaired by the code. An out-of-window run (f13a)
  or a setup/hold violation (f13b) rejects the capture. Only symbols/bits
  that are well-formed in time but wrong in value get corrected. Simplest
  rule a second implementer can follow exactly. (In f13a, treating
  out-of-window runs as erasures would have been possible. I decided against
  it to keep the spec deterministic and short.)
- A length header, itself FEC-protected, in both protocols, so a capture cut
  off at a block/codeword boundary is still detected as cut off.
- Validity is all-or-nothing. On any error the capture is invalid and the
  messages returned don't matter (the agreement check compares messages
  only for accepted captures), so error order and recovery are left out of
  the specs.
- f13b: DAT is only constrained by the setup/hold rule (also between
  frames) and by being idle at the very end of the capture. A DAT glitch
  that meets no CLK edge is harmless and accepted. That's deliberate.

## Unsure / accepted risks

- f13a's distance-3 code miscorrects some patterns of >= 2 wrong symbols in
  one block (the result may still pass the 0..255 range rule and be
  accepted with a wrong byte). That is in the spec, so decoders agree, but
  it is a real-world weakness I accepted for a simple, exact rule.
- Whether "a code of your design" is satisfied by choosing and
  parameterising known code families ([6,4,3]_5 Hamming, [8,4,4] extended
  Hamming) plus my own block layout, header and interleaving. I think the
  family asks for the wire to carry FEC, and both do.
- A three-error pattern in an f13b codeword can be miscorrected (distance 4).

## Checks done

- `python3 kit/selftest.py stranger/f13/f13a` and `.../f13b`: SELFTEST OK.
- `.scratch/dec2a.py` and `.scratch/dec2b.py` are second decoders I wrote
  from the SPEC.md text alone, structured differently from ref.py. The
  agreement check (`.scratch/agree.py`, using kit/invcommon.agreement)
  found 0 disagreements for both. `.scratch/fuzz.py` ran 1000 extra single-
  and double-damage captures per protocol: 0 disagreements. About 20-27 %
  were accepted, many of them because the code corrected a stretched
  symbol (f13a) or a dropped DAT pulse (f13b).
