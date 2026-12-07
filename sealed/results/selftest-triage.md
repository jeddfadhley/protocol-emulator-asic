# Triage: selftest

One entry per failing or erroring test. Never edit a test; if a test is wrong, say so here and why. Classes:

- **chip bug**: the test reads the spec correctly and the chip disagrees. Fix in the next chip version (or document as an erratum); keep the test.
- **spec ambiguity**: the spec text admits the test's reading and the chip's behaviour. Clarify the spec (the chip's behaviour becomes the rule only if it is the sensible one); count it against the spec, not the test.
- **test misreads spec**: the spec is unambiguous and the test expects something else. Quote the sentence that settles it.
- **bench/harness**: the failure comes from our runner or shim, not the chip (fix the harness, rerun the whole round, keep both result files).

### `test_input_seen_after_synchronizer.py`

- Claim (docstring): An input change reaches the engines through a 2-flop synchronizer.
- Spec cited: isa.md 1 "Inputs pass through a 2-flop synchronizer, so engines see a pin change two clocks after it happens."; API.md timeline (the drive returned at clock T is on the pad from the middle of clock T).
- Test's confidence: medium
- model: fail AssertionError: pin 8 rose 4 clocks after the input changed  [line 43: assert seen[0] - T == 3, f"pin 8 rose {seen[0] - T} clocks after the input changed"]
- rtl: fail AssertionError: pin 8 rose 4 clocks after the input changed  [line 43: assert seen[0] - T == 3, f"pin 8 rose {seen[0] - T} clocks after the input changed"]
- Classification: **spec ambiguity** (filled in by Claude when the kit was made; this
  test was written deliberately from the spec sentence alone, to see whether the
  pipeline surfaces an under-specified sentence).
- Justification (quote the spec): isa.md 1 says "Inputs pass through a 2-flop
  synchronizer, so engines see a pin change two clocks after it happens." It does
  not define when a change "happens" relative to a clock edge, nor which
  evaluation counts as "seeing" it. On the API.md timeline the pad changes in the
  middle of clock T; the flops capture it at rising edges T+1 and T+2; the first
  instruction evaluation that sees it is at rising edge T+3 (the WAIT completes
  there), so `set pins, 1` shows at clock T+4. The test read "two clocks" as an
  evaluation at T+2. Both readings fit the sentence.
- Model and RTL agree? Yes: both measure 4.
- Action: clarify isa.md 1 (docs only, no chip change), e.g. "A level present
  on an input at rising edge k is first seen by an instruction evaluated at
  rising edge k + 2." Keep the test unchanged; it stays FAIL in this round.

