# Triage: round1-harness1b

One entry per failing or erroring test. Never edit a test; if a test is wrong, say so here and why. Classes:

- **chip bug**: the test reads the spec correctly and the chip disagrees. Fix in the next chip version (or document as an erratum); keep the test.
- **spec ambiguity**: the spec text admits the test's reading and the chip's behaviour. Clarify the spec (the chip's behaviour becomes the rule only if it is the sensible one); count it against the spec, not the test.
- **test misreads spec**: the spec is unambiguous and the test expects something else. Quote the sentence that settles it.
- **bench/harness**: the failure comes from our runner or shim, not the chip (fix the harness, rerun the whole round, keep both result files).

