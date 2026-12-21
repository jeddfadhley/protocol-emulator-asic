# Decoder decisions

I found no conflicting rules in either spec. The examples agree with the
framing rules. These were the points where interpretation or an implementation
choice mattered.

## Both protocols

- The kit specifies integer samples. I reject non-integers, including floats
  equal to an allowed level, and accept Python booleans as integer 0 and 1.
- The initial idle requirement applies only if there is activity. Both specs
  explicitly allow empty and all-zero captures. A single zero before activity
  suffices, even when the first edge occurs partway into a nominal cell.
- The 1000-tick threshold separates bursts. At capture end I check the actual
  remaining idle even if it is shorter than that threshold, counting the first
  low sample and using the sample count as the exclusive end. I never infer a
  falling edge just beyond the capture.
- The timing sections give the only gap tests, so I use their rate-dependent
  inequalities with the four-tick allowance, including at capture end. I apply
  no additional fixed 2000-tick minimum. A single feasible rate suffices,
  including when the intersection is just one point.
- Neither spec prescribes error strings or how to diagnose overlapping faults.
  I report observable violations in plain language, with zero-based tick
  positions where useful. I continue across burst boundaries and discard all
  messages on any problem. When damage prevents interpretation, I report the
  structural error and skip checks that would require guessing the signal.
  For example, an out-of-range sample spoils its burst and diagnostics resume
  at the next split. Damage leaving a fully valid waveform is indistinguishable
  from a sender choosing that waveform.

## g01 — Pocket Argument

- A first opcode bit of zero has no DATA edge. I compare changes from idle and
  use differences of edge times, so the free origin does not require 50 visible
  leading ticks. For a gap, a CLK fall into idle and the next CLK rise out of
  idle each contribute 50 nominal ticks. There is no next rise at capture end.
- A DATA transition on a CLK rise would make sampling ambiguous. I reject
  every simultaneous change as required, regardless of the resulting bits.
- I count only opcode ones when scheduling insertions. A one in the last
  opcode position still consumes its insertion before parity. Replays
  contribute to parity because it covers the transmitted cells.

## g02 — Change Portrait

- The fourth start half may share a low run with the first Manchester half.
  I expand the whole run before removing the four start halves. The first
  Manchester pair can therefore begin inside a run.
- The stop has the same levels as a Manchester one. I reserve the last two
  expanded halves for the stop and verify the total length against the map.
  This keeps the stop out of parity and leaves the final fall in the timing
  checks. The low run following that fall is entirely idle.
- A run outside the specified windows has no defined half count. I reject it
  without rounding to a nearby count. Runs within the windows still have to
  satisfy every edge-pair constraint at the shared rate.
