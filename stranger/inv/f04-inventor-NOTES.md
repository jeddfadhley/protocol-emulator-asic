# f04 notes: QUARUN (f04a) and TURNSTILE (f04b)

Both protocols were designed in this session from ENVELOPE.md and kit/ only. Comparisons
with known protocols below are from memory; no outside material was consulted.

## f04a QUARUN: one-wire quaternary run-length code with a run-stuffed double-long flag

What it is: every run of one wire, high and low alike, is a symbol. Its length (1, 2, 3
or 4 units of 1 us) carries 2 bits. The frame flag is two 4-unit runs in a row. The
stuffing works at run level: after every 4-unit *data* run the sender inserts a 1-unit
run, so two long runs in a row never occur inside a body. A 1-unit high tail fixes the
level parity when the closing flag ends low. Check: CRC-8, poly 0x2F, init 0.

Nearest known protocols and how QUARUN differs:
- HDLC/SDLC bit stuffing (flag 01111110, a 0 after five 1s): HDLC stuffs bits in an NRZ(I)
  bit stream with a byte-long flag. QUARUN has no bit cells or clock. The stuffed item is
  a whole run of the line (a 1-unit pulse or space), and it is triggered by one maximal
  4-ary symbol, not by a count of equal bits. The flag is two maximal runs, not a bit
  pattern.
- Pulse-width / pulse-distance IR codes (NEC-style), PWM one-wire buses and 1-Wire: these
  carry 1 bit per high+low pair in fixed-period slots. They frame with a long leader or
  reset pulse that no data timing can reach (an out-of-band length), so they need no
  stuffing. QUARUN uses both levels for data with 4 lengths. Its delimiter is made only
  of in-band lengths and relies on stuffing to stay unique.
- Run-length-limited codes (MFM, (d,k) RLL, 8b/10b commas): these constrain runs through
  a block code. Their sync marks are code violations or comma words, not stuffed runs.
- IrDA 4-PPM (2 bits per symbol by pulse position in a fixed 4-chip frame, flags made of
  illegal chip patterns): fixed symbol slots. QUARUN symbols have variable length and its
  flag is legal-length runs made unique by stuffing.
- SLIP/PPP-async/COBS: byte-level escaping on a UART. They have nothing in common with
  QUARUN at the wire level.

Decisions: fixed acceptance windows in samples (43..57, 91..109, 139..161, 187..213) with
no rate tracking. Every decoder then classifies every run the same way, including on
scaled or stretched copies. The windows hold 3 % rate + 2-sample per-edge jitter + 1
sample of rounding with margin (worst case 11 of 13 samples on 4U). The gaps between
windows are timing errors. Idle is a low run >= 600 samples, and the sender gap is >= 20
us. The last run of the capture counts as idle if it is low, so the capture's own end
never needs a length. The frame length comes from the flags only (no length field),
2..17 bytes including the check. MSB-first symbol order.

Unsure / judgement calls: whether a tail pulse is elegant enough. The alternative, making
the closing flag's polarity fixed, would have needed a parity-padding symbol, and that
interferes with data. The reviewer might see "stuff after a maximal symbol" as a cousin
of HDLC. I believe the run-domain, 4-ary trigger and 2-run flag make it a different
mechanism, not changed constants.

## f04b TURNSTILE: two-wire quadrature-step code, framed by full turns

What it is: the two wires (A, B) move through the Gray cycle 11 -> 01 -> 00 -> 10 -> 11
like a quadrature encoder. Each edge is one step, and its direction (forward or reverse)
is one data bit. Four steps in one direction are a full turn and return to the same
state. The frame opens with a forward full turn (positional: the first 4 steps after a
gap). It closes with a reverse full turn. Stuffing: a forward step is inserted after
every three 0 bits (reverse steps), so a reverse full turn never occurs inside a body.
After the closing turn the sender adds 0-3 "parking" forward steps to return to the idle
state 11. Body: header (addr nibble + length nibble), data, rotate-and-add check byte,
LSB first. Steps 1 us apart, gap >= 10 us at the receiver.

Nearest known protocols and how TURNSTILE differs:
- Quadrature (incremental) encoder outputs: same physical step cycle, but they carry
  position, not framed data. They have no framing, stuffing or bit meaning per step.
- Dual-rail / transition-signalling links (IEEE 1355 / SpaceWire Data-Strobe, LEDR,
  "toggle A for 0, toggle B for 1"): in DS, one wire carries the data level and the
  strobe toggles when data does not. Here the bit is the *rotation direction*, so the
  same wire toggles for a 1 in one state and for a 0 in another. DS framing is by
  character codes and parity, not by full turns or stuffing.
- Wiegand (two wires, a pulse on D0 or D1 per bit): return-to-idle pulses, no framing
  symbols, frames ended by a timeout.
- HDLC bit stuffing / USB bit stuffing (after six 1s insert a 0 in NRZI): TURNSTILE also
  limits a run of equal bits by stuffing. But its delimiter is a *state-space* event (a
  complete reverse revolution of the 2-wire state). It merges with trailing body zeros
  under a "last four of the run" rule, and it is followed by state-dependent parking.
  None of these exists in HDLC or USB, whose flags/EOP are a bit pattern or a SE0 level.
- I2C start/stop (SDA changing while SCL is high): also a 2-wire "illegal-in-data" event,
  but I2C has a clock wire and no stuffing.

Decisions: direction-as-bit means swapping the wires inverts every bit, so swapped wires
always fail the opening. A forward opening is positional, so forward runs in data need no
limit and only zeros are stuffed. Closing-run rule: the first run of >= 4 R after the
opening; the last four are the turn, and earlier R of that run are body bits (the body
can end with 0, 1 or 2 zeros merging into the turn; 3 zeros always get a stuffed F
first). Parking is checked as "only F, at most 3, ends at 11". The edge spacing window is
43..57 samples, with no rate tracking. Spacings in 58..499 are errors, and >= 500 is a
frame boundary. Both wires changing in one sample is an error. The length nibble gives
redundancy against a dropped/added step that still forms whole bytes.

Unsure: the per-step timing window makes a 7.5 % rate change sit right at the window edge
(42/58 samples after resampling). That is deterministic but close, and a decoder that
measured spacing differently (e.g. from the previous edge *on the same wire*) would
disagree. SPEC.md therefore says "previous edge, on either wire" explicitly.

## Process

I wrote a second decoder for each protocol from SPEC.md alone, in a different style
(check/dec2a.py, check/dec2b.py). I ran the organiser's agreement function (0 failures
for both) and a wider fuzz with stacked damage, which found no disagreements.
Scratch scripts: damage.py, examples.py, check/. While listing the directory at the start
I also printed SOURCE.txt (one line naming the round); it plays no part in the designs.
