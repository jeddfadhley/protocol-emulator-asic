# f07 notes: unclear points in the specs and what I decided

Applies to both protocols:
- **Empty sample list.** It has no sample 0 and no edges, so I treat it as valid with no messages ("a capture with no edges is valid").
- **Starting wire levels.** The spec says "the capture starts at 0,0". I track levels from the actual sample 0 instead. When sample 0 is (0,0) the two are the same. When it is not, error 1 already makes the capture invalid.
- **Which frame error 2 spoils.** A pair closer than the minimum (40 samples for f07a, 30 for f07b) is always inside one frame, because it is below the split threshold. That frame yields no message. The other frames still decode.
- **Error 3 (gap too short).** I report it as a capture problem, so the capture is invalid. Both frames around the gap are still decoded and, if correct on their own, are returned as messages. The spec only says "a frame with an error yields no message", and the gap belongs to neither frame.
- **Reporting several errors.** I report every error I find in a frame, not just the first, with one exception: when a frame has no end mark (f07a error 4, f07b error 5) or a bad length (f07a 6, f07b 7), I stop checking that frame. That is because the later checks (left-over bits, CRC) cannot be done without a usable length.
- **Other bits.** Bits other than 0 and 1 are masked off everywhere, including the sample 0 and last-sample checks.
- **Input the decoder cannot handle** (such as non-integer values) is reported as a problem. The decoder never raises.

## f07a (TRITOGGLE)
- **Grouping edges into events.** I follow the spec's scan exactly: the next edge in the sorted list must be on the other wire and at most 20 samples later, and then both edges form a B event. Two wires changing in the same sample make a B event (wire 0 sorts first). There is no limit on edges closer together than that: error 2 catches them through event spacing.
- **Error 2 between frames.** Error 2 compares event times, as the spec defines d. Error 2 and error 3 are therefore exclusive: any d below 40 is inside a frame.
- **Error 5 vs. error 1.** Error 5 is judged only against L, the levels just after the end mark. When there is no homing or the wrong homing, error 1 (last sample not 0) usually also fires; I report both.
- **Error 6 and error 7.** When r > 2, I report error 6 only. I do not also check the left-over bits for error 7.
- **Length checks.** The procedure checks the length (2 ≤ m ≤ 17) but not that the message has 1 to 16 bytes. The two are the same, since the message is m − 1 bytes.

## f07b (SEESAW)
- **Error 4.** A frame whose first burst is on B gets error 4. I still check the end bursts, length and CRC and report those errors too. Either way the frame yields no message.
- **Error 6.** Burst j has count ≥ 5 by definition. It is "bad" if its count is 7 or more, or it leaves its wire at 1. Burst j+1 is checked for the same, plus being missing. Any burst after j+1 is also error 6. When the end bursts are bad, I still check the length and CRC (errors 7 and 8) as well.
- **Levels across frames.** Levels carry over between frames, as the spec says. A frame that leaves a wire at 1 therefore affects the "leave its wire at 0" check of the next frame. I follow that literally.
- **Tag range.** T comes from 2 digits, so 0..15 always holds. D ≤ 62 gives at most 14 data bytes, which matches the message definition.
- **Edge spacing.** There is no check that edges are at most 150 apart beyond the frame split. Anything above 150 is a frame boundary by definition, and above 150 but below 500 it is error 3.

## Testing
Each `<id>/test_sender.py` is my own sender written from the spec, plus tests:
- the spec's worked CRC values and its example capture;
- 1500 random multi-frame captures, with the rate scaled to the tolerance limits, ±2 samples of jitter, random spacing (f07a: 60..150 per event), minimum gaps, and junk in the higher bits;
- targeted captures for each numbered error.

`kit/dec_check.py` passes for both.
