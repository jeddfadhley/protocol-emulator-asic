# Decisions where the spec was unclear

Common to both protocols:
- **Empty capture (0 samples):** treated as valid and decoded to `[]`. With no
  samples there is no first or last sample that could be non-zero.
- **Messages returned when there are problems:** the spec says these do not
  matter. I return only messages that decoded cleanly: the right event or pulse
  count, the check matching, and no bad mask or width inside them.
- **Sample bits above bit 3** are masked off before anything else. Edges on them
  are not edges.
- **Problems** are free-text strings, one per error found. Several may come
  from one cause.

## f08a (OTQ-4)
- **"A wire with two edges inside one event":** detected while grouping, when
  two edges in t..t+12 change the same wire. The event's mask is the OR of all
  wires that changed. Since this is already an error, the mask's value does not
  matter.
- **Step 5 ("levels at that event's last edge"):** I check sample[index of the
  event's last edge] & 15 == 0. This check runs for every message, including
  ones that also fail other checks and ones ended by a timing error.
- **Timing error:** the message ends at the event before the bad interval and
  is checked on its own (count, levels, check). The next event starts a new
  message.
- **Count check:** if the event count is wrong, I do not try the check
  digits.
- **Masks:** any mask with 1 or 3 bits set is accepted. Every such mask agrees
  with the P parity rule, so there is no separate parity check. The closing
  event is not checked against the XOR of the earlier masks. That XOR rule is
  enforced through the step 5 "all wires 0" check, which is what the receiver
  algorithm specifies.
- **Step 7:** t is the time of the capture's last event (its first edge), so
  the condition is `len(samples) - t < 250`.

## f08b (SWL-4)
- **Pairing:** each rise is paired with the first fall after it. A fall with no
  rise before it can only happen if the first sample has STB=1, which is
  already an error, so it is ignored.
- **Cut-off pulse (rise with no fall):** error. Its keep-out window runs from
  r-12 to the end of the capture.
- **Bad pulse width:** reported as a timing error. The pulse still counts
  towards its message's pulse count and still gets a low-time check. The
  message is then not decoded.
- **Low time:** measured from a pulse's fall to the next rise, as the spec
  says. A timing error splits the message, as in f08a.
- **Keep-out:** a data-wire edge at index e counts as an error if r-12 <= e <= f+12
  for any pulse. Each offending edge/pulse pair gets its own problem entry.
- **Data levels between messages:** they may be anything (step 4). Only the
  first and last samples of the capture must be all 0. A capture that ends
  with a data wire high is therefore invalid, even after a long gap.
- **Step 7:** uses the fall of the capture's last pulse. If that pulse is cut
  off, step 1 already reports it.
- **Check mismatch or wrong count:** the message is not returned.

## Testing
Each protocol folder has `test_sender.py`, a sender written from the spec. It
runs 3000 random valid captures (rate 0.95..1.05, ±2 jitter on each edge,
random upper bits), which must decode exactly with no problems. It then runs
4000 damaged captures and reports the ones not detected. I checked those by
hand: all were damage the spec allows, such as cuts or stretches in idle time,
data-wire edges in gaps, or rate changes that stay inside the windows, except
for rare check collisions.

`test_edges.py` checks every window boundary in the spec: spread 12/13,
interval 41/42/58/59, gap 249/250, tail 249/250, widths, low times and
keep-out 12/13. The spec examples are reproduced exactly.
