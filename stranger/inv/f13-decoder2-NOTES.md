# NOTES: places where the specs were unclear, and what I decided

The tests and senders (written from the specs) are in `f13a/test_dec2.py` and `f13b/test_dec2.py`.

## f13a (QUINTRUN)

1. **Empty capture (0 samples).** The spec says "R1 must be high", and here there is no R1.
   I report a problem ("not idle at start"). An idle capture of one high run is still valid with no messages.
2. **Sample values.** Only bit 0 (LINE) is used. Higher bits are masked off.
3. **What happens after an error (resync).** The spec does not say how to continue, so this only affects
   which messages come back from an invalid capture:
   - Low run outside a frame that is not a START: report it and go on to the next run.
   - High runs outside a frame (only possible after R1 was low): skipped. They are not a separate error,
     because the spec only names *low* non-START runs.
   - Non-symbol run inside a frame: report it and drop the frame. Scanning starts again at that run if it is
     low (it may be a START), otherwise at the run after it.
   - Header N outside 1..16: report it and drop the frame. Scanning starts again at the run after the 6 header runs.
   - Data block value > 255: report it. The rest of the frame (whose length is known) is still read, but the
     message is not emitted, because it cannot be put in the JSON form (0..255).
   - Frame cut off (it needs RM, or runs past the end, as a symbol): report it and stop decoding.
4. **The gap run is shorter than 300.** Reported as an error. The frame's message is still emitted, since the
   spec says the run "ends the frame, the message is complete". The capture is invalid anyway.
5. **"none of them may be RM".** This is checked before the run's length is classified. RM is never a symbol,
   even if its length falls in a symbol window.
6. **The run after the last symbol is RM.** Its length is counted to the end of the capture and must be
   >= 300. There is no separate 1000-sample check for the tail: the spec's receiver procedure and its error
   list only require >= 300. The 1000 figure is a sender rule.
7. **One error per cause.** If both R1 and RM are low, both are reported. Error messages are free text; only
   whether the problems list is empty matters.
8. **Corrected symbols.** They are corrected silently, as the spec says. A block can correct to a different
   value, which may be > 255 (an error) or, in the header, outside 1..16 (an error).

## f13b (WEAVE-8)

1. **Empty capture (0 samples).** There is no "first sample", so I report a problem. This matches f13a.
   All-zero captures are valid with no messages.
2. **Edges.** An edge happens at index i >= 1 where the wire differs from sample i-1. A wire that is 1 at
   index 0 is reported as "not idle at start". That is not treated as an edge.
3. **DAT level at a CLK edge.** This is the DAT value in the sample at the CLK edge's own index, as the spec says.
4. **Setup/hold check.** It is |u - t| <= 10 for any DAT edge u and any CLK edge t, including u == t
   (simultaneous edges), and it also applies between frames. I report up to 20 violations one by one,
   then give a count.
5. **Bad CLK spacing (d <= 37 or 63..149).** Reported. For grouping into frames I treat any d < 150 as the
   same frame. This affects only messages from captures that are already invalid.
6. **Order of frame checks.** E < 8 → error. Then the header is decoded; if it is uncorrectable → error and
   the frame is skipped. Then E must equal 8 + 16*N, or it is an error and the frame is skipped. Then every
   data codeword is decoded. If any is uncorrectable, all of them are reported and the message is dropped.
7. **"fewer than 150 samples from the last CLK edge's index to its end".** I test L - c_last < 150, with L
   the number of samples. This check is only made if there is at least one CLK edge.
8. **What is not checked.** The DAT "return to 0" after a frame is not checked except as "last sample DAT=1".
   DAT edges are also not checked against the midway (25) position; the spec says "apart from that DAT is not checked".
9. **Syndrome bit order.** S = s3 s2 s1 s0 with s_k = recomputed p_k XOR received p_k. Weight 0 or 1 means
   no change to the nibble. The four weight-3 patterns flip the data bit given. Weight 2 or 4 is uncorrectable.
