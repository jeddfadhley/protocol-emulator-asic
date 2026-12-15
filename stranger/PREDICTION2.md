# Prediction for stranger test 2, committed before the draw (2026-12-07; draw at drand round 34621612 = 2026-12-07 18:30:00 UTC)

Made from test 2's pool (pool.txt minus the ten protocols of test 1: 28 decoders) and
PEMU v5's documented limits (docs/new-protocols.md, "What does not fit, and why"),
without studying any protocol in depth and before knowing which 10 will be drawn.
Written knowing test 1's outcome (9 of 10 sigrok-confirmed on v4; swim not judged
because of a harness bug, fixed before this test).

**Prediction: 7 to 10 of the 10 drawn protocols graded "pass" or "pass with host help";
most likely 8 or 9. 10/10 is possible but not the expected outcome (roughly a one-in-four
to one-in-three chance).**

Reasoning:
- The pool left after test 1 is harder on average than test 1's draw: test 1 happened
  to take many of the simple clocked or pulse-width protocols, and the two protocols
  named as most likely to fail last time (FlexRay, DCF77) are both still in the pool.
  Each has about a 10-in-28 (36%) chance of being drawn.
- Likely to pass (slow, clocked, pulse-width, Manchester or biphase signalling, well
  inside 50 MHz and three 512-instruction engines): caliper, em4100, em4305, ir_rc5,
  ir_rc6, ir_sirc, miller, ook, pjdl, qi, sae_j1850_vpw, sdq, st7735, stepper_motor,
  t55xx, tdm_audio, tlc5620, xy2-100, dsi, avr_pdi, sle44xx.
- Medium risk (more framing, several signals, or picky decoders that one session may
  not get fully right): ac97, cjtag (escape sequences, OScan1), lpc, maple_bus
  (two-phase signalling and an XOR checksum, which may need host help: the chip's
  only XOR is the CRC unit), spdif (preambles and the decoder's bit-rate guessing).
- Hard:
  - **DCF77**: a frame is one minute long. At the 50 MHz clock the judge records, two
    minutes are 6 billion samples, far beyond what the reference model can trace, so an
    attempt has to find another legitimate way (e.g. a slower chip clock) or end partial.
    I expect partial or a failure if drawn.
  - **FlexRay**: 10 Mbit/s with TSS/FSS/BSS framing, an 11-bit header CRC and a 24-bit
    frame CRC. v5's CRC unit is wide enough, and transmit only needs 5 clocks per bit,
    so it can fit, but it is a lot to get exactly right in one session. Pass with host
    help (host-computed CRCs) is the likely good outcome; partial is quite possible.
- Possible "pass with host help": checksums the agent chooses not to do on the chip
  (maple_bus, qi, FlexRay).
- As in test 1, misses are more likely to come from the attempt (one session, no help)
  than from the chip.

This file will not be edited after the draw; results are published separately in README.md.
