# Prediction, committed before the draw (2026-12-05, draw at drand round 34613812 = 2026-12-07 12:00 UTC)

Made from the pool (pool.txt, 38 decoders) and PEMU v4's documented limits (docs/new-protocols.md, "What does not fit, and why"), without studying any protocol in depth and before knowing which 10 will be drawn.

**Prediction: 7 to 10 of the 10 drawn protocols graded "pass" or "pass with host help"; most likely 8 or 9.**

Reasoning:
- Most of the pool is slow, clocked, pulse-width or biphase/Manchester signalling well inside PEMU's 50 MHz / 20 ns timing and 64-instruction engines (e.g. IR RC-5/RC-6/SIRC, HDMI-CEC, RFID EM4100/T55xx, Microwire, ST7735, TLC5620, SAE J1850 VPW, S/PDIF, PJON, Qi, morse, OOK, Miller, seven-segment, stepper).
- Likely "pass with host help": protocols whose checksums exceed the 16-bit CRC unit (e.g. USB Power Delivery's CRC-32).
- Most likely partial or fail: FlexRay (complex framing and CRCs at 10 Mbit/s), DCF77 (a 60-second frame makes the trace very long), and any protocol where the fresh agent's first attempt has a mistake it does not find in one session.
- Misses are more likely to come from attempt quality than from chip limits.

This file will not be edited after the draw; results are published separately in README.md.
