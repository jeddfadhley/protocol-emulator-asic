# NOTES: unclear points and decisions

Common to both decoders (x00a, x00b):

- **When decoding stops, and what comes back.** The spec says the first error makes the
  capture invalid and that "a receiver may stop there". I stop at the first error, so
  `problems` holds exactly one entry. I still return the messages from frames that
  finished before the error. The capture is invalid either way.
- **Leading idle.** The first run may have any length, even 1 sample (the spec says
  "may have any length"). The ≥ 900 minimum does not apply to the run before the first
  SYNC/START.
- **Trailing idle shorter than 900.** Step 4 says the run after END (or after the last
  TOCK) must be ≥ 900. I also apply this to the last frame of the capture, so a capture
  that ends in idle shorter than 900 after a frame is an error ("gap too short"), even
  though step 1 only asks that the last run be idle-level. The spec's own senders always
  leave ≥ 1000 nominal (≥ 900 measured).
- **Two errors on one run.** Example: the capture ends on a run that is also outside its
  window. I report "message cut off" (the step-1 rule about the last run) rather than a
  timing error. This changes only the wording of the error; the capture is invalid
  either way.
- **Capture ends on a non-idle-level run.** This is always reported as "message cut
  off", even if that run's length would fit the expected window (for example, a SYNC as
  the last run in x00a, or a valid TOCK as the last run in x00b).
- **Bad input.** Only bit 0 of each sample is read (`s & 1`). Input that cannot be read
  (not ints) gives the problem "bad input" and no messages. The decoder never raises.
- **Windows.** All windows are inclusive integer ranges, exactly as listed. Lengths that
  fall in a gap between windows (for example, 61..64 in x00a) are timing errors.

## x00a (TRIRUN)

- **First run high.** Step 1 says the first run "must be low". A capture that starts
  high is an error, even if that run looks like a SYNC.
- **Low run that is not a trit.** Following step 3: if it is ≥ 900 or the last run, it
  is "message cut off"; otherwise it is a timing error. A low run that *is* a trit but
  is the capture's last run is also "message cut off".
- **High run that is not a trit.** Timing error. If it is the last run, it is
  "message cut off" (step 1).
- **Frame checks.** Step 5 is checked in the order the spec lists: fewer than 2 digits,
  then m not in the valid list, then C1/C2 mismatch, then nonzero padding. Because I
  stop at the first error, only one of these is reported.
- **Byte count.** n = floor(3m/8). For every valid m this matches ceil(8n/3) = m.
  Padding = 3m − 8n low bits of the digit string.
- **Long frames.** A frame with more digits than 43 + 2 is simply read until END and
  then rejected as an invalid m. There is no early cut-off.
- **"Between frames" high run.** A high run that is not 180..220 where a SYNC is
  expected is reported as a timing error (the spec only says "error").

## x00b (TICKTOCK)

- **First run low.** An error (step 1: the first run "must be high").
- **Frame length.** It is fixed after bit 7: 8 × (low nibble of H + 2) bits. A data
  length of 0 (a 2-byte frame: H and R) is valid. The tag is H >> 4 and may be any
  value 0..15.
- **Check order per bit.** For the TOCK, I first check whether it falls in any TOCK
  window (otherwise timing error), then whether its count matches (otherwise sequence
  error), following step 3.
- **High run that is not a TICK.** If it is ≥ 900 or the last run, it is "message cut
  off" (as step 3 says); otherwise it is a timing error. A TICK-length high run that is
  the last run is also "message cut off".
- **After the last TOCK.** A high run shorter than 900 (for example, an extra TICK) is
  the error "frame too long or gap too short" (step 4). It is checked before the CRC,
  in the spec's step order.
- **CRC.** Computed exactly as described (poly 0x9B, init 0xFF, MSB first). Checked
  against the given values: 0xDA for "123456789" and 0x46 for the worked example.
