# NOTES: decisions where the specs were unclear

These apply to both decoders:

- **Which messages are reported.** A message is reported only if it has no error of its own. If a message
  has any error (bad HEADER/slot length, bad LOW run, ratio or window
  error, wrong MARK count, count error, CHECK mismatch), it is left out of
  `messages`. Valid messages elsewhere in the same capture are still
  reported. The capture is still invalid, because `problems` is not empty.
- **Errors that stop decoding.** The spec says "stop" for two errors: a wire
  high at sample 0, and "cut off". For these the decoder returns at once.
  Messages already decoded are kept, and nothing after that point is
  checked. For every other error the decoder carries on, so that it can
  list every error it finds.
- **Error counts.** Each separate fault becomes its own problem string, and
  one cell or slot can give more than one (for example a run out of range
  *and* a ratio in no class). Only "problems is empty" matters for validity.
- **Count errors.** If the cell or slot count is wrong, the CHECK is not
  examined. There are no bytes to check it against.
- **Input that is not usable** (values that are not ints, for example) gives
  the problem "undecodable input". The decoder never raises.
- **Edges and runs** follow the spec's definition exactly: an edge at i means
  sample i differs from sample i-1. A run "reaches the last sample" when it
  includes sample len-1.

## f17a (SEESAW)

- **Order of the checks in a cell.** A LOW run under 1000 that reaches the
  end is "cut off" (stop). The LOW >= 40 check comes after this. If the HIGH
  run reaches the end, that is also cut off; its own range and ratio are not
  checked.
- **Out-of-range cells still get a ratio.** If a cell's HIGH run is outside
  40..999 or its LOW run is under 40, the ratio class is still computed, and
  "ratio in no class" is reported as well if it applies. Either way the
  message is rejected.
- **HEADER that reaches the end.** This is reported as "cut off" only, with
  no range check.
- **Leading LOW.** The LOW run before the first rising edge can have any
  length. A message starts at the first rising edge, and at the first
  rising edge after each GAP (LOW >= 1000). The receiver uses the
  1000-sample limit, not the sender's 25 us.
- **Byte limit.** 68 cells (16 data bytes + CHECK) is the maximum, and
  8 cells (1 byte + CHECK) the minimum. Both come straight from step 5. Zero
  data bytes cannot happen, because 4 cells is below 8.
- **Unnamed conditions.** Nothing else is checked: there is no limit on the
  HEADER-to-cell u ratio, and no check of u drift between cells (the spec
  says there are no other rules).

## f17b (NOTCH)

- **The HEADER slot** is the first FRAME HIGH run. The 240..1040 limit applies
  to it, like any HIGH slot.
- **A FRAME LOW run > 1040** is always the GAP, even straight after the HEADER
  or in the middle of a message. That message then fails the slot-count
  rules.
- **A MARK edge at exactly the final FRAME fall** (m == e of the last slot)
  falls in the GAP, so it is reported as "outside every message". It is the
  same for MARK edges before the first message, in a GAP, or after the last
  message.
- **A stray MARK edge outside every message** makes the capture invalid, but
  it does not cancel a message that is valid in itself. That message is
  still listed in `messages`. If the capture is cut off, MARK edges after
  the cut are not looked at.
- **Data slots with 0 or 2+ MARK edges, or a MARK edge in no window**, are
  reported. The slot then takes a placeholder symbol of 0 so that counting
  can go on. The count and N checks still run; the message is rejected in
  any case.
- **N comes from symbols 3-4** even when earlier slots had errors. If the
  count does not match, that is reported too.
- **MARK left high at the end** of the capture is not checked separately. The
  spec names no such error, and a valid message always toggles MARK an even
  number of times (4N + 8).
- **Wires** are FRAME = bit 0 and MARK = bit 1. Other bits are ignored.

## Testing

`f17a/test_dec2.py` and `f17b/test_dec2.py` are senders written from the
specs. They test:

- the spec examples, sample-exact;
- 400 random valid captures each, with random u or T per cell/slot across
  the full 1-4 us / 5-20 us range, +-2 samples of edge jitter, and for f17b
  a MARK offset of up to +-0.05 T;
- the extreme values of u or T;
- each named error on its own;
- 500 damaged captures (cut, glitched, rate-scaled, inverted or wires
  swapped), checking that none decode silently to a wrong message.

`kit/dec_check.py` passes for both protocols.
