# Decoder decisions

I found no contradictions between the framing rules, timing tests and worked examples. The following choices cover the interface details left open by the specs and the cases where the prose could suggest an extra check.

## Both protocols

- The kit asks for every error, while each spec explicitly requires one fatal error and no messages. I return one diagnostic string for a failed check and discard all messages, including those from earlier frames. Neither spec defines diagnostic wording or priority among simultaneous faults.
- I interpret integer samples as Python values of type `int` in the stated range. I reject booleans, floats and other types even if they compare equal to a legal level. This keeps sample validation strict and avoids implicit conversion.
- I use the 2000-tick split threshold on observed edges, including equality. The minimum period uses the fitted scale. These are separate rules, so I impose no extra fixed number of high samples at the end. The unrestricted first start can be negative, and the capture can end exactly at the last fitted period boundary.
- I treat a missing or extra edge as an error when the observed edges cannot describe a legal frame. Each placed edge toggles the level once, and all remaining cells hold that level. Neither decoder assumes an edge at the end of the capture or tries to infer the originally transmitted payload.

## g03 — Shingle Ring

The timing instructions resolve the two possible meanings of “previous edge”. I use the previous edge on either wire for grouping and the previous edge on the same wire for cell advances. I include the RIGHT offset of 1100 ticks when fitting both wires to one start. This also rejects a reversal of the wire order even when each character separately looks legal. Both copies of every nibble must agree, including DA with AB.

## g04 — Threaded Scan

The record position identifies the station, and the low bits identify its successor. I treat a change to just the header's head bits on a valid cycle as a legal change in visit order. The XOR covers only the readings, and the spec allows any first visit. I require four distinct visits and a return to that specific head.

## Tests

Run `python3 -B stranger/w2/test_decoders.py -v` from the workspace root. The nominal senders are in each protocol's `test_sender.py`. The timing tests use rational arithmetic to compare every possible earlier start constraint against later ones, independently of the decoders' forward pass.
