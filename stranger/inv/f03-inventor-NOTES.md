# f03 (pulse width alphabet): inventor notes

Two protocols, both on one wire, both decoded only from run lengths in 20 ns samples.
Every acceptance window is written in the specs as an exact inclusive integer range of
samples, so two strict decoders cannot disagree on borderline durations: the
windows *are* the tolerance. I made that choice on purpose, because the agreement
check uses damaged copies (stretched runs, scaled rates), and a rule such as "within 3 %
plus jitter" would leave rounding at the edges up to each implementer.

## f03a RUNTRIT

What it is: idle low. A 4 us high START, then **every following run, high and low alike,
is one trit**: 1.0 / 1.6 / 2.2 us. The bit stream (bytes MSB first + CRC-8) is cut into
3-bit groups, and each group v (0..7) is sent as the trit pair (v div 3, v mod 3). The
ninth pair (2,2) is unused and counts as an error. The frame ends when a low run lasts
>= 8 us (the gap), so the trit count is always even and no END symbol is needed.

Nearest known protocols and how RUNTRIT differs:
- MFM / RLL(1,3) disk and tape codes: they also have three run lengths (2T/3T/4T). But
  in those codes the run lengths follow from a constrained bit-to-cell mapping with clock
  cells. In RUNTRIT each run is a free, independent trit, and a 3-bit -> 2-trit block
  code is used. There is no clock or cell grid, and runs are not quantised to a cell.
- Pulse-distance IR codes (NEC, Lego Power Functions, etc.): those carry 1 bit, or a few
  marker symbols, in the gap after a fixed mark. RUNTRIT puts information in the marks
  and the spaces equally, with three data widths on both.
- PT2262-style tri-state remotes: those form trits from fixed pulse *pairs* (4 edges
  per trit). RUNTRIT carries one trit per edge-to-edge run.
- SENT (SAE J2716): nibbles in falling-edge-to-falling-edge periods (12-27 ticks), a
  calibration pulse, CRC-4. RUNTRIT has no calibration pulse and absolute windows, uses
  ternary on both levels, and uses CRC-8 over bytes.
The CRC-8 (poly 0x07, init 0) is a common check. Only the check is shared; the protocol is not.

## f03b TESSERA

What it is: idle high. START = 8 us low + 2 us high. Then **fixed-period symbols**: each
4 us period starts with a falling edge, and the low width (0.8/1.6/2.4/3.2 us) is a
base-4 digit. The high fill completes the period, and the receiver checks the period
(low + high, 186..214 samples). The structured message is {"ch", "vals"}: a channel and
1..9 12-bit values. The check is a weighted sum mod 16, with odd weights (2i+1) so that
any single-symbol change is always detected, sent as two digits. The frame ends when a
high run reaches >= 12 us.

Substantive differences from RUNTRIT: constant symbol rate rather than run-length
coding; information on one level only, with the other level as fill that is checked
for period; 4-ary rather than 3-ary; opposite idle; a structured message rather than
bytes; an arithmetic check rather than a CRC.

Nearest known protocols and how TESSERA differs:
- WS2812-style LED data and DShot: fixed bit period, 2 duty values (1 bit per period),
  latch by idle, no start pulse. TESSERA uses 4 widths per period, a START pulse, a
  period check and a weighted mod-16 check.
- SENT: variable period (the nibble value sets the period length, and the low part is
  fixed at 5 ticks). TESSERA is the reverse: fixed period, variable low part, no
  calibration/sync-period ratio, different check.
- RC servo PWM / PPM: 1 analog value per frame from a continuous width. TESSERA has a
  discrete 4-width alphabet with framing.
- 4-PPM (IrDA 4 Mb/s): 2 bits by pulse *position* in a 4-slot symbol. TESSERA uses pulse
  *width* from a common leading edge, and every symbol starts with a falling edge.

## Decisions (made alone, no one to ask)

- Both protocols use 1 wire: a swap_wires damage then becomes a drop_pulse (see kit).
  I kept them simple, so a second implementer has fewer ways to disagree.
- RATE_TOL = 3 %, jitter +-2 samples per edge. The windows are nominal x (1 +- 3 %)
  +- 5 samples (4 for two edges of jitter, 1 for sampling), rounded outward, with
  clear dead bands between symbols.
- Errors: the first error invalidates the whole capture, and a receiver may stop there.
  The messages returned with an error are not specified, because the agreement check
  compares only accept/reject on invalid captures.
- Cut off: a capture that ends high (RUNTRIT) or low (TESSERA), or ends inside a frame
  before the gap length is reached, is an error.
- Leading idle may be any length. There is no maximum on the gap.
- Corners: "fast" = all durations x0.97 with edge jitter alternating +2/-2 and minimum
  gaps; "slow" = x1.03 with alternating jitter and 3000-sample gaps.
- Broken senders: (a) CRC init 0xFF, trit pair order swapped, 5 us gap, clock 12 %
  slow, 3 us START; (b) check weights 2i, constant 2 us high fill, values LSB-digit
  first, 6 us START low, clock 8 % fast.

## Unsure / observations

- RUNTRIT's windows are wide enough that a capture scaled by 0.925 (2.5 x RATE_TOL, the
  organiser's scale_out) is still **accepted**: every run stays inside its window. That
  is consistent with the spec, which defines tolerance by the windows, but it means
  RUNTRIT does not detect an overall rate error of about 7.5 %. TESSERA usually rejects
  scale_out, because its period window is tighter in relative terms.
- A truncation that falls exactly after a frame's final falling edge (RUNTRIT) or rising
  edge (TESSERA) leaves a valid, shorter capture. Both decoders then accept the
  remaining messages. This is intended.
- I wrote an independent second decoder for each protocol from SPEC.md alone (style:
  edge list rather than run iterator). They agreed with ref.py on the kit's agreement
  check (79/79 each) and on 600 extra cases each of stacked random damage.
