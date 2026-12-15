# f05 second decoders: notes on unclear points

Both decoders stop at the first error, which the spec allows ("After an error a
receiver may stop"). In that case `problems` has one entry. `messages` still
holds the frames that fully decoded before the error, but the capture is
invalid. Input the decoder can't handle, such as non-int samples, is caught
and reported as a problem. The decoders never raise.

Tests: `f05a/test_dec2.py` and `f05b/test_dec2.py` contain my own senders,
written from the specs. They check the worked examples and random valid
captures at rate 0.97, 1.03 and in between, with ±2 samples of jitter on every
edge. They also check every window boundary (in and out by one sample) and
damaged captures: cut short, pulses or edges dropped or added, rate scaled out
of tolerance, wires inverted or swapped, and bits flipped.

## f05a (GAPQUAD-251)

- **Rule 5 against rule 1.** A capture with no low run at all is valid, even if
  it is shorter than 400 samples or empty. Rule 5 says plainly that such a
  capture "is valid and holds no messages", so I let it take precedence over
  "first run high with L < 400". The 400-sample check on the first run applies
  only when the capture has a low run.
- **Final idle gap shorter than 800.** If the capture ends on a high run of at
  least 400 samples after a frame, the frame is complete and valid. The spec
  says "receivers end a frame on any high run >= 400"; the 800 figure is a
  sender rule.
- **A cut-off capture that ends on a short high run.** If the last run is high,
  inside a frame and below 400, I report it as cut off whether or not its
  length is a valid symbol class. Either way it is an error.
- **Low runs of 400 or more.** These are never END; END is "high runs only". A
  long low run is an error: as a start pulse it is not 4T, and as a closing
  pulse it is not 1T.
- **The check comparison.** The 4 check dibits are read as a byte (most
  significant dibit first) and compared with S mod 251. A check value of 251 to
  255 can therefore never match, and is an error.
- **Other bits.** Only bit 0 is used. Higher bits are masked off before runs
  are counted, as the spec says ("any other bits are ignored").
- **A cut inside an idle gap.** If the capture is cut inside the gap between
  frames, the cut leaves a high run of at least 400 after a complete frame.
  That is a valid capture containing the earlier messages. This follows the
  rules as written.

## f05b (RAILFLIP-T2)

- **Empty capture.** With no samples there is no sample 0 and no edge. I treat
  it as valid with no messages (rule 5).
- **Sample 0 not both-low.** This is an error even when the capture has no
  edges, for example all high. Rule 5 only covers "both wires low throughout".
- **Other bits.** Only bits 0 and 1 are used. Higher bits are masked off before
  edges are found, so a change only in a higher bit is not an edge.
- **"Low before the first edge."** Sample 0 must be both-low, and every earlier
  frame must end both-low. So the line is always low before a frame starts, and
  I check this condition only at the frame's last edge (its level after that
  edge).
- **Overlapping errors.** A wrong closing usually also leaves a wire high. I
  check "wire high after the last edge" first, then bit count, CRC and closing
  in that order, and report the first one that fails. Any of them makes the
  capture invalid.
- **Frame gap.** Measured edge to edge: the last edge of one frame to the first
  edge of the next. A gap of 500 or more starts a new frame; 61 to 499 is an
  error. The 1000-sample figure is a sender rule.
- **Cut off.** t_end is the number of samples. I require
  `len(samples) - t_last >= 500`, so exactly 500 is accepted.
- **Two edges at once.** Both wires changing in the same sample is an error,
  and it is checked before any timing check.
- **First edge.** It must be at t >= 500, so exactly 500 is accepted.
