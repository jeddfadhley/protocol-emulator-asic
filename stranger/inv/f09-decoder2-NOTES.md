# f09 notes: places where the specs were unclear, and what I decided

## Shared by both decoders (f09a, f09b)

- **Capture that starts at the wrong level.** The decoder reports a problem and
  then keeps segmenting as usual (step 2). For f09a a leading 1-run starts a
  frame, and for f09b a leading 0-run does. That frame then usually fails
  further checks too. The spec only says this makes the capture invalid; it
  doesn't say what to do with the partial frame.
- **Empty capture (`[]`).** Treated like an all-idle capture: valid, `[]`.
- **Messages from failing frames.** A frame that fails steps 3-6 gives no
  message. Frames before and after it still decode and are reported.
- **CUT OFF frame.** It gives no message and only the CUT OFF problem; its
  contents are not checked. The spec says it is "cut off", not that it gets
  decoded.
- **One problem per failing frame.** Checks run in the spec's order (timing,
  run count/structure, marker, check, pad/count). The first failure is the one
  reported. Validity only needs problems to be non-empty.
- **A short last run as the gap.** If the capture's last run is at idle level,
  it ends the frame even when it is shorter than 500, as step 2 literally says
  ("or is the last run of the capture"). The frame before it can still be valid.
- **Samples with bits above bit 0.** These are ignored (`& 1`). If a value is
  not an int, the decoder catches the error and reports it as a problem; it
  never raises.
- **Problem text.** Each problem starts with the spec's error name (TIMING,
  FRAMING, CHECK, CUT OFF). The wrong-start-level problem is plain text.

## f09a (NINEPAIR)

- **Run count must be even, odd and ≥ 9.** A frame starts at a 1-run and ends
  just before a 0-run, so K is always odd. The even-K check is kept anyway
  (it costs nothing).
- **Order of checks.** Timing on every run comes first. Then K odd/≥9, then
  g ≤ 40, then pair 0 = MARKER, then no later MARKER (C1/C2 pairs included,
  since "no other pair"). Then the check, then the pad bits. The closing run
  is not part of a pair, so a closing L can't be mistaken for a MARKER.
- **p and the pad.** p is the class of the closing run (0/1/2). The pad check
  looks at the last p of the 3g bits. A pad bit of 1 is FRAMING even when the
  check matches. Since g ≥ 1 and p ≤ 2, n ≥ 1 always holds.
- **g ≤ 40 against n ≤ 120.** With g = 40 and p > 0, n is below 120, which is
  fine. g = 41 is rejected even though the sender could never produce it.

## f09b (TRIWALK)

- **Frame with only START (or no END MARK).** If no run has step 0, this is
  "last run not END MARK" (FRAMING).
- **Order in step 4/5.** First find the END MARK (first s = 0) and require it
  to be last. Then check that n = 19 + 8k with k ≥ 0 (n < 19 is FRAMING), then
  count field == k, then k ≤ 14, then the CRC. A count field of 15 with k = 15
  gets past the "count == k" check and is caught by k ≤ 14 (FRAMING).
- **START class.** START counts as class 0 only after its length passes the
  170-230 window. A START outside that window is TIMING, and the frame is not
  examined further.
- **END MARK level.** The spec says the END MARK is a 0-run. The decoder does
  not check this separately: a frame always ends just before a 1-run, so its
  last run is always a 0-run. Wrong-parity frames fail the n = 19 + 8k check.

## Testing

`f09a/test_dec2.py` and `f09b/test_dec2.py` each contain a sender written from
the spec. They check the spec examples (run lengths and classes, the CRC
values 0x30 and 0xDD, the check values C1 = C2 = 4). They then run 3000
random valid captures each: 1-4 frames, rate scaled across the whole
tolerance, every edge jittered by ±2 samples, random gaps ≥ 1000 and
lead/tail idle. Gap edges are tested at exactly 500 (accepted) and 499
(rejected). Each named error is injected and its rejection checked. Finally,
2000 damaged captures each (truncated, a pulse inserted, values scaled,
decimated) confirm the decoder never raises.
