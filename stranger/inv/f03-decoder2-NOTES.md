# NOTES: unclear spots in the specs and what I decided

Common to both decoders:
- **Bits other than bit 0.** Each spec has only one wire, wire 0. I read only `sample & 1` and ignore any higher bits.
- **Several errors in one capture.** Both specs say a receiver "may stop at the first one". My decoders stop there and report one problem. The messages decoded before the error are returned too, but the spec says they don't matter.
- **Input that can't be read** (values that aren't ints, etc.). This is reported as a problem. The decoder never raises.
- **Receiver vs. sender limits.** The receiver uses only the receiver windows. The sender minimum gaps (500 for f03a, 800 for f03b) are not checked, because the error lists only use 400 and 600. Valid gaps of 400..499 (f03a) and 600..799 (f03b) are accepted.
- **Error wording.** The problem strings are my own wording. Only empty vs. non-empty matters for validity.

## f03a (RUNTRIT)
- **A trit run whose level doesn't fit.** Every run in a frame is classified only by its length, whatever its level, as step 3 says. Trit runs alternate low/high by construction, so the level is never checked separately.
- **Low run in a frame that is the last run of the capture.**
  - If it is >= 400, it ends the frame normally (final idle).
  - If it is shorter, it is either outside every window (timing error), or it is a trit and then "no run left" gives cut off. Either way it is an error.
- **Order of the cut-off and START checks for the last high run (step 2).** The cut-off check comes first, as the spec lists it. Either way the capture is invalid.
- **Order of the frame checks in step 4.** I check them in the listed order: the (2,2) pair, then the length (2..16 bytes) and pad (<= 2 bits, all zero), then the CRC. The pad check also rejects frames with extra trit pairs, as the spec requires.
- **Zero trits** (START followed directly by a low run >= 400). nbytes = 0, so it is a length error.
- **Run counts after a high run.** "Runs alternate" is automatic with run-length encoding. The first run being low is checked once at the start; after that, a run in the IDLE state is always high.

## f03b (TESSERA)
- **Step 3 when H < 600 and H is the last run.** I check the period L+H first, then cut off ("continue 3 ... error, cut off, if there is none"). Both are errors.
- **Step 3 when H >= 600 and it is the last run.** This is valid: it is the final idle, and the spec says a capture is cut off only if the last high run is < 600.
- **L is the last run of the capture.** This is cut off, checked before the symbol windows (the spec's order).
- **No period check on the last symbol.** The last symbol's high run is >= 600, so there is no period check there, as the spec says.
- **Sum in step 4.** The check sum K uses s_0..s_(n-3), which includes the channel digits. I verified this against the worked example (K=13, digits 3,1).
- **Symbol count.** n is accepted only if 10 <= n <= 58 and (n-4) % 6 == 0. This gives k = 1..9.
- **Output form.** The JSON form is a dict with keys "ch" and "vals" in that order. vals is a list of ints. Each value is built from its 6 digits, most significant first.
