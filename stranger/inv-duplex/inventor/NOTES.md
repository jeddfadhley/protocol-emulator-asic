# NOTES on TALLYHOP

## What is new

1. **Every run hops.** A digit is not a run length but the cyclic *step* (1..4 of 5) from the previous run's
   length class to this one. High and low runs carry digits alike. Two neighbouring runs can never have the same class.
2. **Reply bound to the request.** The YES check starts from the check value of the very request it answers, so a YES
   to other content does not verify, except by a chance collision of the check.
3. **The YES has to prove the work.** It carries the sum of the data, which the asker (and a decoder) can recompute.

## Nearest known protocols (from memory; nothing was looked up)

| Known | Shared trait | Difference |
|---|---|---|
| 1-Wire, DHT-style sensors | one open-drain wire, timed answer | they send a bit per slot or pulse width, with fixed absolute meaning; here lengths mean nothing alone, and there are no slots |
| SENT (SAE J2716) | value in the time between edges | SENT measures falling edge to falling edge, absolute, one-way (nibble = 12..27 ticks); here each half is a digit, relative to the last one |
| IR remotes, PWM/PPM codes, Morse | mark/space lengths | absolute lengths, normally no timed reply bound to the request |
| MFM / RLL, Manchester, differential Manchester | information in run lengths or transitions | bit-cell clocked, equal neighbouring runs are normal; here there is no bit cell |
| LIN, Modbus RTU, UART half duplex | request, then reply in a window; silence ends a Modbus frame | UART characters, addresses, CRC or sum; no hop code, no chained reply check |
| SWD, I2C | acknowledgement by the other side | clocked, with a second wire |
| Rotating ternary code used for DNA storage | next symbol always differs from the last | the closest relative of the hop rule, but it is a storage code over four bases, not a wire protocol; here it is base 4 over five time lengths |

Changing constants in any of these does not give TALLYHOP. I cannot prove a negative: "new" is to the best of my knowledge.

## Decisions, and why

- **One wire**: every capture is one list of runs, so no ordering question between wires can split two decoders.
- **Bursts split by a high of 600 or more**, before anything is interpreted: damage in one burst cannot move the borders of another
  unless it hits the gap itself. The longest legal data high is 360, the shortest legal gap 1000.
- **Fixed limits, no rate estimate.** Spacing 60, half-width 20. Worst sender error for 340: 2.5 % rate (8.7) + 2 x 5 jitter + 1 sampling = 19.7.
  With the receiver's own clock off too it is under 30, the midpoint. For the 900 mark: 23.1 + 11 = 34.1, inside 35.
  Cost: a capture scaled only a little (a few %) can still pass; that is intended.
  Two devices' differing rates are not compared either.
- **Mod 1021 and mod 251, factor 37**: 37 is a primitive root of both primes (checked). The check has 5 digits (0..1023), so 1021..1023 are never right.
  A misread run changes two neighbouring digits; `check.py` tried 28,720 single wrong classes in good requests and none was accepted.
- **NO is a fixed pattern**, not bound to the request: the asker must be able to recognise it even if the C digits were what got damaged.
- **Bad-check and malformed are different.** A frame with the right shape but wrong C gets NO; a broken shape gets silence. So both failure
  paths, negative reply and no reply, exist in normal use. A malformed request is a capture problem, a bad check is not.
- **Reply values are a pure function of the request**, so both devices and the decoder can be tested without knowing any application.
- **Wide window, 20..100 us**, for slow answerers. The edges are exact on the wire; the 2500 target leaves room for any allowed clock.
- **Stateless answerer.** The try digit only tells a listener that this is a repeat. YES has no side effect, so repeats are harmless.
- **The decoder checks the asker's retry discipline** (order, same content, 16000 limit). A test script that sends one bad request and never
  retries it is therefore reported ("retry-late") once 16000 samples have passed.
- **An uncounted mark**: an ASK whose mark is damaged is no longer recognisable as a request, so it gets no entry: it is a bad reply if one was awaited,
  else "stray". The next real ASK may then add "try-order". Such follow-on problems are deliberate and exactly defined.

## Budget

Longest ASK is at most 11,660 samples nominal. 48 tries (16 messages x 3), each with the longest NO and a full 16,000 gap, all 2.6 % slow:
under 1.75 M samples, below the 4 M limit, given that the asker starts waiting messages within 16,000.
Shortest run on the wire: 100 x 0.975 - 10 - 1 = 86 samples, above the 25 required.

## Checked

- `model.py`: codec, session simulator, reference decoder; prints the worked example. 3000 random sessions with rates of
  -2.5, 0 or +2.5 % per device, jitter of +-5, bad checks and missing replies: no problems reported, entries exactly as expected.
- `check.py`: a second decoder working on raw samples, both run on SPEC.md's own example text and on damaged or misbehaving
  captures (`check.py [seed] [captures]`); identical exchanges and problems on all, every problem string exercised.

## Unsure of

- Both decoders have the same author, so their agreement shows the rules are consistent, not that every reader takes each sentence the same way.
  Where prose and the numbered steps under "Errors" could seem to differ, the steps decide for a decoder.
- Nothing was run on hardware. A slow pull-up shortens high runs and lengthens low ones; that has to fit in the +-5 samples per edge.
- The order of the problem strings is defined, but a comparison may only need "empty or not".
