# f09 (run-length self-clocking): inventor's notes

Both protocols use one wire, and the bits come only from the lengths of runs
between transitions. Each run is sorted into a small set of length classes
using fixed sample windows. They differ in how the classes carry
information:

- **f09a NINEPAIR** is *absolute* and *pairwise*. Two consecutive runs
  (3 classes each) form one of 9 symbols. 8 of them carry a 3-bit group
  and the 9th, (L,L), is the start marker. A final odd "closing" run tells
  how many pad bits there are. The check is a Fletcher sum mod 8 over 3-bit
  groups. The message is a bit string of any length from 1 to 120.
- **f09b TRIWALK** is *differential*. One run carries one bit, given by the
  cyclic step between its class and the class of the run before it
  (+1 = 0, +2 = 1). A step of 0, where a run repeats the class before it,
  is never data, so it serves as the end-of-frame mark. A long start run
  sets the reference class. The message is an addressed, byte-oriented
  frame (node, count, data) checked by a bitwise CRC-8.

The run-length constraints differ too. NINEPAIR: every run is 2, 3 or 4
units of 500 ns, and the (L,L) pair occurs only at a frame start. TRIWALK:
every data run is 0.8, 1.2 or 1.6 us, and no two consecutive runs have the
same class except at the single end mark.

## f09a NINEPAIR: nearest known protocols and how it differs

- *Pulse-width / pulse-distance IR codes* (consumer IR remotes, LED-strip
  one-wire codes, PWM servo signals). These carry 1 bit per high+low period,
  using 2 lengths of one run. NINEPAIR uses 3 lengths on *both* levels and
  reads the two runs of a pair together as one symbol out of 9: log2(9) per
  pair, of which 3 bits are data. It also uses the spare 9th symbol as the
  frame marker. The marker is not a special-length preamble pulse.
- *MFM / RLL(1,3), RLL(2,7) disk codes*. Those are channel codes on a fixed
  bit-cell grid with an NRZI mapping and a code table. NINEPAIR has no
  cell grid or code table: classes map arithmetically to base-3 digits,
  and the frame shape is set by the run count.
- *4-PPM / multi-level PWM*. These put several bits in one pulse position or
  width. NINEPAIR splits one symbol across two runs of opposite levels.
- *The pad count in the closing run* is, as far as I know, original. It is
  what lets the message be any number of bits without a length field. The
  odd run that has to return the line to idle carries the 0/1/2 pad count.
- The check is Fletcher-style over 3-bit symbols mod 8, with A starting at
  1 and the pad count fed in at the end. That is a construction, not a
  named checksum, and it is not what makes the protocol new.

## f09b TRIWALK: nearest known protocols and how it differs

- *Differential Manchester / biphase-mark (FM)*. These are also
  differential: a bit is "transition or not" at the middle of the cell,
  with a fixed cell length. TRIWALK has no cells. Run lengths vary, and the
  bit is the *direction of the cyclic change in run length*.
- *Pulse-width codes*. In a PWM code the length of a run gives its bit.
  In TRIWALK the same run length can mean 0 or 1, depending on the run
  before it.
- *Rotating ternary codes*, as used in DNA-storage proposals, where each
  base is chosen from the 3 that differ from the previous base to avoid
  homopolymers. This is the closest idea I know of. TRIWALK applies it to
  run-length classes on a wire, with a binary alphabet: 1 bit picks one of
  the 2 classes that differ from the previous one. The forbidden "same
  class" step is then reused as the end mark. I know of no wire protocol
  that does this.
- The fields (7-bit node, 4-bit count) and a bitwise CRC-8 (poly 0x31,
  init 0x5A, over a bit stream that is not byte-aligned) are ordinary. The
  novelty is the line code, not the fields.

## Design decisions (both)

- **Fixed windows, no rate tracking.** Agreement between two independent
  decoders matters most, so each class is an inclusive integer sample range
  in the spec, and run lengths are compared only against those ranges. The
  windows cover nominal x (1 +- RATE_TOL) +- 4 samples of edge jitter +- 1
  sample of rounding. Over many seeds the measured worst cases are:
  - NINEPAIR, windows 38-62 / 63-87 / 88-112: runs measured 43-57,
    67-83, 90-110.
  - TRIWALK, windows 30-49 / 50-69 / 70-89: runs measured 34-46, 54-66,
    73-87; start run 194-208 against a window of 170-230.
- **RATE_TOL**: 5 % for NINEPAIR (classes 25 samples apart) and 3 % for
  TRIWALK (classes only 20 samples apart).
- **Segmenting first, then parsing.** A frame is every run from the first
  non-idle run up to an idle-level run of at least 500 samples. The
  capture's last run also ends a frame if it is at idle level, whatever its
  length. The frame is then checked as a whole. Any extra pulse, truncation
  or merged run therefore lands in exactly one frame, and both decoders see
  the same frame.
- **Gaps.** The sender leaves at least 20 us between frames, and the
  receiver needs only 10 us. There is no maximum gap. The idle before the
  first frame and after the last can be any length.
- **Any error invalidates the whole capture.** Only accept/reject and the
  message list on accept are compared, so the spec does not define
  recovery after an error.
- **Broken senders:**
  - NINEPAIR: pad count left out of the check; oscillator 15 % slow (the
    start marker (L,L) always has an L run, so this is always caught);
    pad zeros put at the front; 6 us gaps.
  - TRIWALK: no end mark; CRC register starting at 0; data bytes sent LSB
    first; start run too short.

## Things I was unsure of, and what I decided

- *Whether a bit-string message is acceptable as "values".* I decided yes:
  a bit string of length 1-120 is an exact JSON value. Bit-granular length
  is what the closing-run pad count is for.
- *Whether TRIWALK and NINEPAIR differ enough, since both use 3 run
  classes.* I judged that they do. One is absolute and pairwise with a
  marker symbol; the other is differential, one bit per run, with a
  forbidden-repeat terminator. The framing, check, message model and idle
  polarity also differ. A reader who knows one could not decode the other.
- *Strictness on run classes in the gap region.* An idle-level run of
  113-499 samples (NINEPAIR) or 90-499 samples (TRIWALK) inside a frame is a
  TIMING error, not a gap. This is stated explicitly.
- *Verification.* For each protocol I wrote a second decoder from SPEC.md
  alone and ran `invcommon.agreement` against it (0 disagreements). Over 40
  extra seeds, 1,120 damaged and broken signals per protocol, there were
  also 0 disagreements. Those scratch decoders are in `.tmp/` and are not
  part of the hand-in.
