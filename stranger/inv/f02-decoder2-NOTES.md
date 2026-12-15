# NOTES: where the specs were unclear and what I decided

General (both): `decode` wraps everything in try/except and turns any
internal failure into a problem, so it never raises. An empty sample list is
treated as an all-idle capture (valid, no messages). Only bit 0 (f02a) or bits
0/1 (f02b) of each sample are read; other bits are ignored. Messages are
returned only when they decode completely and their CHECK matches. The spec
says returned messages do not matter for an invalid capture, so after an
error I only resync to keep going; I do not try to recover messages.

## f02a (HEXPAIR)

- **First sample high (E1):** the high run at the start has no rising edge,
  so it is not a pulse. I report E1 and do not width-check that run or use it
  for framing.
- **Last sample high (E2):** its rising edge still counts for framing (it is
  a rising edge). It gets no width check because it has no falling edge. If
  that pulse leaves a message open, E9 is reported as well.
- **Width check (E3)** covers every pulse, including pulses outside messages.
- **Intervals:** every interval inside a message uses the window rule with
  the previous pulse's position, LEAD = 0. That includes the step from the
  second slot of one pair to the first slot of the next. I compare against
  the windows using integers only, with both ends included.
- **Recovery after E4 (no window, or b outside 0..5):** I drop the message
  and treat the bad edge as the LEAD of a new message, without a gap check.
  After E5 (reserved code) I drop the message and the next edge is a LEAD,
  also without a gap check. These choices only affect captures that are
  already invalid.
- **E6 (symbol count)** is checked only when END arrives. A message that
  runs on without an END is caught by E9 at the end of the capture, or by
  some later error.
- **E8 gap:** measured from the END pair's rising edge (the second pulse of
  the END pair) to the next rising edge, and it must be >= 3000. A gap of
  exactly 3000 is accepted.
- **The rest:** low-run lengths are not checked (the spec says nothing else
  is checked), and there is no limit on the gap before the first LEAD.

## f02b (RATIOSTROBE)

- **First/last sample (E1):** checked for each wire. A DAT high run that
  begins at sample 0 has no rising edge, so it is not a pulse.
- **Frame start:** a new frame starts at the next STB edge after a frame
  ends, whatever its direction. If that edge is a falling edge, I also report
  a problem, because the spec says a frame starts on a rising edge. This can
  only happen in captures that are already damaged.
- **Slot membership:** a DAT rising edge belongs to slot [e_j, e_(j+1)), with
  the start included and the end excluded. So a rise exactly at e_D is
  outside the frame (E5), and a rise exactly at e_j is in slot j. Its pulse
  must fall strictly before e_(j+1).
- **Digit when T is out of range:** if T is outside 530..670, I report E3
  but still decode the digit using the measured T. That keeps the framing
  (H, hence D) going.
- **Slot 0 unreadable** (no single rise, or no digit fits): D is unknown. I
  treat the following STB edges as one damaged frame, up to the first STB
  edge that comes >= 2000 samples after the edge before it. I take that edge
  as the next frame start. This only affects captures that are already
  invalid.
- **Capture cut off (E8):** the capture ends before e_D, or before e_1 when
  only e_0 is present. DAT rises after the last STB edge of the open frame
  are counted as inside the frame, not as E5.
- **E6 gap:** e_0 minus the previous frame's e_D must be >= 2000; exactly
  2000 is accepted. There is no limit before the first frame.
- **Digit rule:** `4*|10d-(k+1)T| <= T` for k = 0..7, in integers only, as
  the spec writes it.
- **DAT pulse widths (E2):** checked for every DAT pulse, including stray
  ones outside frames (those also get E5).
- **Not checked:** STB high and low times, other than T as the slot length.
  The spec says nothing else is checked.

## Testing

Each `<id>/test_send.py` is a sender I wrote from the spec, plus tests:
- the spec's worked example (CRC and CHECK values, nominal edges, the
  decoded JSON);
- the exact tolerance limits: window edges for k = 1..11 (f02a); widths,
  gaps and T at 530/670 against 529/671 (f02b);
- 400 random valid captures each, at the rate limits and at random rates,
  with ±2-sample jitter on every edge;
- damage: pulses dropped or added, cuts, rate scaling, stretched runs, and
  swapped wires (f02b).

All valid captures decode with no problems. Some damaged captures are
accepted, and each has a harmless reason:
- a cut that falls in idle or between messages;
- a rate scale that, combined with the sender's own scale, lands inside the
  tolerance (f02b positions are read relative to T, so they don't change);
- an added pulse that overlaps a real one and stays within the allowed
  width;
- a stretch inside idle time.
