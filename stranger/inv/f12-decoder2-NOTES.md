# NOTES: places where the specs were unclear, and what I decided

## Common to both

- **Empty capture (0 samples):** no messages and no error. I treat it like an
  all-idle capture, since there is no first or last sample to break a rule.
- **Messages from an invalid capture:** the spec says a receiver "may stop at
  the first" error. Only the messages decoded *before* the first error are
  returned. A frame that has an error is never returned.
- **Other sample bits:** bits above the protocol's wires are ignored. Values
  above 255 or below 0 are masked the same way.
- **Input that cannot be read** (e.g. something that is not an int) is caught
  and reported as a problem. decode() never raises.

## f12a (ABACUS)

- **Stops at the first error.** This is the spec's "exact" receiver
  procedure, so problems has one entry, plus "capture ends with LINE = 1"
  when that is also true.
- **First sample is 1:** reported, and decoding stops (the procedure has no
  run 0 to start from).
- **The last run, when it is needed as SYNC, a digit or CLOSE:** always
  reported as "cut off", even if its length is inside the window. The spec
  says "the last run ... is never a digit, SYNC or CLOSE".
- **The last run used as GAP:** valid if it is >= 500, with no upper limit. A
  last-run GAP < 500 is an error. A GAP < 500 that is not the last run is
  also an error (window violation).
- **Order of checks:** CLOSE and GAP are checked before the check value,
  following the order of the procedure. Either way the capture is invalid.
- **Count digit:** any digit 0..3 is a legal N - 1, so no separate N error
  is possible.
- **No GAP upper bound and no rate estimation:** windows are applied exactly
  as listed and inclusive.
- **Worked example:** the text "0 | 0 0 0 0 2 0 0 0 1" reads as count digit
  0, then 513 = 0 0 0 2 0 0 0 1. My sender reproduces the spec's digit
  sequence and C = 60.

## f12b (PLAID)

- **All problems are collected, not only the first.** They are sorted by
  sample index. Messages are the valid frames that start before the earliest
  problem.
- **The hold rule applies to every CLK fall,** including falls of high runs
  that are outside both pulse windows. A DAT edge at index 0 cannot exist (an
  edge needs sample i-1).
- **Pulse value:** DAT at index f, where f is the first sample with CLK = 0.
- **DAT activity outside bursts** (for example during a GAP) is not an
  error. The spec does not forbid it; only the hold rule and the first/last
  idle samples constrain DAT. DAT is otherwise never checked.
- **The capture ends with CLK high:** reported as cut off (the last sample
  is not idle). That last high run is not counted as a pulse.
- **A CLK low run between pulses that is 63..499:** an error. The frame
  breaks there, and the next pulse is treated as the start of a new burst
  for SYNC checking.
- **A pulse outside both windows:** an error. The current frame is dropped,
  and its following slots are not counted.
- **The final CLK low run** (it reaches the end of the capture) after a
  pulse must be >= 500, otherwise the capture is cut off. A final run
  >= 500 ends the burst normally.
- **The first CLK low run** before any pulse may have any length, including
  1 sample when the capture's first sample is already not idle.
- **A burst whose first pulse is a slot:** one error. Slot pulses up to the
  first SYNC in that burst belong to no frame, so they are not counted again
  as a K error.
- **K check:** K must be 13 x (C + 1) with C = 1..8, i.e. K in {26, 39, ...,
  117}. K = 0 (SYNC directly followed by SYNC or by the burst end) and
  K = 13 are errors.
- **Parity:** every row (odd) and every channel column (even, 13 values)
  are checked. The row-parity column C itself has no column check, since the
  spec says "every channel column".
