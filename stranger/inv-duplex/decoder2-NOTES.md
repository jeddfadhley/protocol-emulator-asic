# TALLYHOP decoder decisions

I used the numbered Errors procedure for both the exchange contents and the
order of problems. These are the places where I had to reconcile descriptions
or choose how to handle a boundary.

- **End of a session.** The text asks for at least 5001 high samples at the
  end of a whole session. Step 6 explicitly tests that limit only after an
  ASK, where the reply window is still open. I therefore accept 600 to 5000
  final high samples after a reply without adding a cut. After an ASK that
  same interval adds `cut` but preserves the decoded request. Fewer than 600
  high samples leave the burst itself cut. Empty and all-high inputs follow
  step 1 regardless of duration.
- **Beginning and cut marks.** An initial low run has no observed falling
  edge. Even an ASK-length run there goes to step 5. Any positive initial
  high is enough for the decoder to recognize the first ASK. I did not apply
  the devices' power-on waiting times. If the last low mark runs to the end,
  step 3 stops after `cut`. Even one subsequent high sample makes it a
  different case because that short high is part of the cut burst.
- **Try 3 and a bad C.** The malformed rule qualifies try 3 with “C is
  right”. After checking the count, lengths and hops, I check C first. A
  mismatch gives `bad-check` even with try 3. I keep all five received C
  digits internally, including values 1021 to 1023, for checking a YES.
- **Timing and NO.** I treat the listed NO lengths as nominal since the wire
  tolerances cover every mark and data run. Only the wire limits apply.
  A high of 599 between apparent frames stays inside one burst. A high of
  600 separates them and can produce an early reply.
- **Reply contents and success.** The retry rules count early and late
  replies as failures. Step 5 still decodes their contents, so an intact
  late YES can have a total and a `late` problem together. A correct R
  preserves the full six-digit total, even above 1785. Step 5e compares
  it to the sum for a good ASK or reports `unallowed` for a bad-check ASK.
  Only a problem-free YES wins. A valid NO still requires a retry if tries
  remain. Problems on other bursts do not disqualify a winning YES.
- **Retries and gaps.** The immediately preceding burst determines the
  minimum gap, including after a stray. The expected try before reading the
  new request determines whether the maximum gap applies. Step 4d then
  resynchronizes to a good request's actual try on `try-order`, skipping
  the repeat comparison in that case. I report a missing retry only when
  step 6's final high exceeds 16000, since a shorter capture gives no
  evidence that the deadline passed.
- **Input outside the template.** Bit 0 alone is LINE. If the sample stream
  cannot be read as integers, I return no exchanges and one `malformed`
  problem. The template requires a problem and has no separate input error.

## Verification

Run from the workspace root with Python 3.

```sh
python3 -B stranger/dx/test_dec2.py -v
python3 -B kit/dec_check.py stranger/dx
```

The tests use both published edge lists and a test asker and answerer in
`devices.py`. The devices exchange run lengths with independent clock scales
and edge jitter. The test harness sets the gaps in wire samples and expands
the bursts into a single sampled LINE. Other cases directly change marks,
data, checks, timing, retries, pulses and capture boundaries.
