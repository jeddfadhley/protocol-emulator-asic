# f12 (time-slotted channels): inventor's notes

Two protocols: f12a ABACUS (one wire, self-timed, base-4 run-length digits,
word-slotted channels, arithmetic check) and f12b PLAID (two wires, clocked,
binary, bit-interleaved channels, 2-D parity, channel count implied by the
frame length). Both pass `python3 kit/selftest.py`.

## f12a ABACUS

One wire, idle low. Frame = SYNC high (6 us) + T runs of alternating level,
each run a base-4 digit coded as its length (1.0/1.5/2.0/2.5 us) + CLOSE high
(3.5 us) + low GAP (>= 10 us). Digits: count (N-1), N channel slots of 8
digits (16-bit values), 4 check digits, s = (5s + d + 1) mod 256.

Nearest known protocols and differences:
- RC PPM (servo pulse trains): one analog value per interval between fixed
  marker pulses, sync = long gap. ABACUS quantises every run, high AND low,
  to a base-4 digit (no fixed marker pulses), a channel is a slot of 8 digits
  rather than one interval, the channel count is sent, there is a CLOSE run
  and a check. Sync is a long *high* run, not a long gap.
- DMX512 / serial slot protocols: break + UART slots; ABACUS has no UART
  bytes, no start/stop bits, no bit cells at all.
- Run-length / pulse-width codes (e.g. remote-control IR codes with
  mark/space widths, 1-Wire slot widths): those code one bit per mark or
  per mark+space pair with fixed-width partner runs; ABACUS gives every run
  equal standing as a 4-level symbol and has no clock or fixed slot time.
- The check (multiply-by-5 plus digit-plus-one, mod 256, over base-4 digits
  including the count) is not a CRC or Fletcher sum.

## f12b PLAID

Two wires, CLK and DAT, both idle low. Every CLK pulse is one slot, read at
its falling edge; a 3 us CLK pulse (normal 1 us) with DAT = 1 is the frame
sync. Channels are bit-interleaved: 13 rows of (C channel bits + odd row
parity), row 12 holds the column parities. C (1..8) is never sent: it
follows from the slot count 13(C+1). Frames may be back to back in a burst
(TDM stream) or separated by gaps.

Nearest known protocols and differences:
- I2S / TDM audio, ST-BUS, PCM highways: clock + data + separate frame-sync
  wire, word-interleaved fixed-width slots, fixed slot count. PLAID has no
  frame-sync wire (the sync is a stretched clock pulse), interleaves single
  bits not words, and has a variable slot count inferred from frame length.
- SSI (absolute encoders): clock + data, frame by clock idle timeout, one
  value. PLAID multiplexes channels and marks frames inside a running burst.
- T1/E1: framing bits in a serial stream, byte slots, line codes; PLAID is
  clocked binary with a clock-width sync and 2-D parity.
- 2-D (row/column) parity appears in old tape and memory codes, but not as a
  wire framing with interleaved channel columns and slot-count sizing.

## How they differ from each other

ABACUS: 1 wire, no clock, multilevel symbols in run lengths, channels as
contiguous digit slots, explicit count, arithmetic check, every frame
isolated by CLOSE + GAP. PLAID: 2 wires, explicit clock, binary, channels
interleaved bit by bit, implicit count, 2-D parity, frames streamable.

## Design decisions

- Agreement first: every timing rule is an inclusive window in whole
  samples on single run lengths (plus, in PLAID, one cross-wire hold rule
  with an exact index definition). No rate estimation, no averaging, so two
  decoders cannot round differently. Windows are wide enough for 3 % rate
  plus 2-sample jitter per edge with margin (ABACUS digits: worst case about
  +/-8 of a +/-12 window).
- RATE_TOL 3 % for both (a bit above the 2 % minimum, giving the scale_in
  test margin).
- Any error invalidates the whole capture and a receiver may stop at the
  first one; the spec says so, so the order of checks does not matter.
- Cut-off rules are expressed through the last run of the capture (ABACUS:
  never a digit/SYNC/CLOSE; must be a GAP >= 500; PLAID: last sample idle,
  final CLK low >= 500) so a truncated capture is decided the same way.
- ABACUS T = 5 + 8N is always odd, so the last digit is low and the high
  CLOSE run always terminates it (no conditional terminator).
- PLAID's odd row parity guarantees at least one 1 per row; the column row
  makes single-slot errors locatable, and an inserted/dropped CLK pulse
  almost always breaks 13(C+1).
- PLAID: DAT outside bursts is only examined by the hold rule (DAT run
  lengths are not checked); decided to keep the rule set small.

## Unsure / to note

- Scaling by 2.5 x RATE_TOL (scale_out) is often still accepted by both
  protocols, because the windows are absolute and wide; the envelope only
  requires accepting the tolerance, and agreement only needs the same
  answer, so I kept the wide windows.
- In PLAID a truncation exactly at a CLK fall also makes DAT fall at the
  same index, which the hold rule reports (rather than "cut off"); either
  way the capture is rejected.
- I wrote independent spec-only decoders (scratch/dec2_a.py, dec2_b.py)
  and ran kit/invcommon.agreement on them over 12 seeds x 60 damaged copies:
  no disagreements. They are scratch, not part of the hand-in.
- Process note: besides ENVELOPE.md and kit/, I looked at PROMPT.txt and
  SOURCE.txt in the working directory (the task text and a commit id) and
  listed (did not read) the hidden .access/.harness/.tmp folders' names.
