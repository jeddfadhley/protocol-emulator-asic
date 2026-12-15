# NOTES: where the specs were unclear, and what I decided

## Both protocols

- **What happens after an error.** Both specs say "decode strictly in order" and
  "messages decoded before it may be returned". I stop at the first error and
  report exactly that one problem. I return the messages that were fully
  decoded and passed their check before the error. Once a capture is
  invalid, trying to resync could only give guesses.
- **A message's CRC and its last run.** I only check the check byte after the
  whole message has been read: in f11a after the end pulse falls, in f11b
  after the lag of cell K-1. So a message with a bad end pulse and a bad CRC
  is reported as a timing error. Either way the capture is invalid.
- **The gap rule.** An edge after a message always starts a new message. It is
  an error if it comes less than 1000 samples after the previous message's
  last edge. Exactly 1000 is allowed (the spec says ">= 1000"). Before the
  first message there is no minimum gap.
- **Cut-off captures.** If the capture ends with no edges between two
  messages, it is valid and contains the messages so far. If the edges run
  out at any point inside a message (staircase/announce, digits/cells, end
  pulse), I report "message cut off".
- **Bad input** (for example a non-integer sample) is caught and reported as a
  problem, so `decode` never raises. An empty list is valid and holds no
  messages, like an all-idle capture.
- **Unit test.** I use only the integer formulas given in the specs. A
  duration "is k units" only when the inequality holds. A run that falls
  between two windows matches no k and is an error.

## f11a (STAIRCASE-RUNS)

- **Sample 0 high.** This is an error, and decoding stops there.
- **Order of the staircase checks.** I need all 5 staircase edges to compute
  S, so S is checked first (600..2700), then the runs 8, 4, 2, 2. If there
  are fewer than 5 edges, the message is cut off.
- **Digit runs.** A digit run must be 2..5 units. A run of 1 or 6+ units, or
  one between windows, is an error. N comes from the first two digits
  (always 1..16, so it can never be out of range). The decoder then reads
  exactly 4N+6 digits and expects the end pulse next.
- **The end pulse** is the run from the next edge to the one after it, and it
  must be 6 units. Its falling edge is the message's last edge for the gap
  rule.
- **Levels.** I never check levels separately: on one wire with sample 0 low,
  the levels always alternate, so the high/low pattern of the spec follows
  from counting edges.

## f11b (SKEW-PAIR)

- **Sample 0** must be A=1 and B=1. Anything else is an error, and decoding
  stops there.
- **Edge order.** Edges are ordered by time, with A first when both change in
  the same sample. Each edge carries its direction. For the announce I check
  wire *and* direction (A falling, B falling, A rising, B rising) before S
  and the intervals. If there are fewer than 4 edges, the message is cut off.
- **Lead timing.** Each lead edge must be 6 units after the previous lead
  (for cell 0: after the announce's B rising edge). Each duration is checked
  with the formula on its own; errors do not add up across cells.
- **Lag edge.** The lag edge is simply the next edge. It is an error if it is
  on the same wire as the lead. Two edges in the same sample (A then B) give
  a lag distance of 0, which is not 1..4 units, so that is an error.
- **Lag direction.** I do not check the direction of the lag edge separately:
  each edge is a toggle.
- **How many cells.** K is worked out once the first two cells are known
  (they hold the 4 bits of N): K = ceil((12+8N)/3), rounded up to even. A
  wire swap or a stray edge shows up as an announce, lead, lag or CRC error.
- **Padding bits** are the bits after the check byte, up to 3K. Any 1 among
  them is an error. I check the padding before the CRC (both are errors
  anyway).
- **Bit 2 and above** of each sample are ignored. The spec says only bits 0
  and 1 are used.
