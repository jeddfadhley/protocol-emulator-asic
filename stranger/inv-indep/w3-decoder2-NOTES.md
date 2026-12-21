# Decoder decisions

I found no conflicting waveform rules or examples. The following are the
interpretations I used where the interface or the treatment of damaged
captures could otherwise be read in different ways.

## Both protocols

- The kit describes a list of integers. I require each sample to be a plain
  Python `int` from 0 through 3 for g05 or 0 through 7 for g06. This excludes
  booleans and floats even when they compare equal to a legal level. I never
  mask away an out-of-range bit, since all unused bits must be zero.
- I infer damage only from observed samples. If a change happens to produce
  another complete legal waveform, I decode that waveform. The receiver has
  no independent record of the intended message.
- I take "free common time origin" and "any leading idle" to allow the first
  observed edge at tick zero. I impose no extra constraint on an unobserved
  frame start. The fixed 1000-sample split counts the first low sample,
  whose entering edge stays with the preceding group. Trailing low samples
  count toward the final gap through the exclusive endpoint N.
- I use the explicit pair and gap inequalities as the complete timing tests.
  A gap adds an upper bound on the rate. Checking each such bound against
  the largest lower bound from the whole capture allows a later frame to
  invalidate an earlier gap. I use exact integer comparisons and fractions
  because equality is legal.
- The specs require a problem on any violation and do not define a problem
  schema. I use readable strings with one-based frame numbers and zero-based
  sample indices where relevant. I report independently detectable errors,
  including errors in later groups. For invalid samples, simultaneous
  transitions, an overflowing edge list or an ending-high group, I report
  each such fault type once per group. I avoid inferring payload errors from
  those unreliable edges. Any problem clears the whole message list.

## g05 — Last Standing

- When a cell is missing it may be impossible to tell a truncated round
  from a lost parity cell. I consume visits until the last retirement, then
  require exactly one parity cell. This follows the only length indication
  on the wire. A one on a round 7 visit is illegal even if treating it as
  parity would make the XOR zero.
- A frame can begin with a D rise or with C rising for a zero. It can end
  with a D reset or with the last C fall. I match all of those edges, but
  measure idle from the last C fall to the next C rise or N because the
  specified gap constants already include the partial cells.

## g06 — Common Read

- I read D separately on both shared rises so a disagreement is visible.
  For checking transitions I schedule the shared bit only at 59.6 us.
  The hold rule also excludes excursions that return to the correct value
  before the next read. This is why both parity checks and the full D
  waveform check are needed.
- I include a reset edge at 115 us only if D was high. The final gap still
  starts at the A fall at 114 us, since the 46 us test includes the rest of
  the frame.

## Reproducing the tests

From the workspace root, run

```sh
python3 stranger/w3/test_decoders.py
python3 kit/dec_check.py stranger/w3/g05
python3 kit/dec_check.py stranger/w3/g06
```

Each protocol has its own test sender in `sender.py`. The shared test script
checks the examples and round-trips every payload once in jittered batches
at rates ranging from 0.98 to 1.02. Separate cases exercise exact rate and
gap boundaries, conflicting frame rates, malformed payloads, dropped pulses,
extra transitions, shifted edges, swapped wires and truncated captures.
