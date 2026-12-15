# f15 decoder notes: where the specs were unclear, and what I decided

Common to both:
- **Windows are absolute.** I use the spec's inclusive windows exactly as written. I don't estimate the rate or rescale anything.
- **Cut-off capture (fewer than 400 samples after the last edge or event).** I report the problem, and I drop the last message group from the output even if it would otherwise decode. The spec names this error "message cut off", so I treat it as an error of that message.
- **A message with an error is not returned.** Other messages in the same capture are still returned, but the capture is invalid. Every error found is listed, and one message can have several.
- **Error 6 / 8 (data-edge count).** I only check the count when every interval in the message was classifiable. If an interval is already outside the windows, the count would mean nothing, and the message is rejected anyway.
- **Problems** are human-readable strings. Any unexpected exception is turned into a problem, so decode() never raises.

## f15a TURNSTILE
- **START edge.** The spec says the START edge "is a rise", but no numbered error covers a message whose first edge is a fall. That can only happen after error 1 (first sample high) or after an earlier odd-edge message (error 3). I decided to report it as a problem and reject that message.
- **First sample high (error 1).** I report the problem and still split and decode the edges. The first message then starts with a fall and is rejected, as described above.
- **TURN edges.** They are accepted wherever their interval is T, as long as there aren't two T intervals in a row. This includes a T right after START, and the CLOSING edge. The rule "a sender puts a TURN only when needed" can't be broken on its own: edges alternate, so it would show up as a direction or parity effect, which errors 3 and 7 catch. A closing edge after a final fall would leave the line high, so it is caught by error 3 (odd edge count).
- **Unclassifiable intervals.** When an interval falls in no window, I report it. I then reset the "previous interval was T" state, so a following T is not also flagged as a double T.
- **Gaps.** An interval of 400 or more always splits messages. Gaps between 400 and 775 are accepted without complaint: the 800/776 limit is a rule for senders, and the numbered errors don't include it.
- **Other bits.** Only bit 0 is read; all other bits are ignored.

## f15b STAIRWALK
- **First sample P = Q (error 1).** I report it and still decode, using the first-sample levels as "rest". The capture is invalid regardless.
- **P and Q change in the same sample (error 2).** I record both changes as separate events (P first), report the problem, and reject the message that contains them.
- **Error 4 comparison.** Each message's end state is compared with the capture's first-sample levels. The next message starts from wherever the line actually is, so if one message ends swapped, the following message is checked separately.
- **Odd event count.** The unpaired last event is not paired with anything. Error 4 reports it (the levels can't be back at rest). The structural checks (6/7/8) are skipped for that message, which is rejected anyway.
- **Excursions.** Direction is UP if the outbound edge is a rise. Path is CROSS if the return edge is on a different wire than the outbound edge. With a valid rest state, every pair of events always goes from height 1 and back to height 1, so I don't check height separately.
- **CLOSE's path** is not checked on its own. A wrong path shows up as error 4 (wires not back at rest).
- **Short and long dwell.** Each dwell is classified by its window. If a dwell is in neither window, that's error 5. If a dwell is in a window but in the wrong position (for example a LONG one in the middle of the message), that's error 6.
- **Gaps.** Same as f15a: an interval of 400 or more between consecutive events splits messages, and the 800-sample minimum is a sender rule, not an error.
- **Checksum.** N counts the data bytes only, not including K.

## Testing
`test_senders.py` contains a sender for each protocol written from its SPEC.md. The checks are:
- The senders reproduce both spec examples exactly, and the check-byte examples match.
- 1500 random multi-message captures per protocol all decode exactly with no problems. They use a random rate in 0.97..1.03, ±2 samples of jitter per edge, random gaps of 800–3000 samples and random tails of 400–1500 samples. For f15b the wires are randomly swapped.
- At a rate of 1.2, decoding fails.
- A bad check byte is rejected.
- A cut-off capture is rejected at a 399-sample tail and accepted at 400.
- Random damage (cut short, stretched run, added pulse, dropped pulse) is caught, except where it only moves edges within tolerance or changes gaps and tails.
- `kit/dec_check.py` passes for both.
