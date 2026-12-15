Seeded with the drand randomness `21daf858988d10d9ccf2406bf2dec7e2380bffc451e048c8e88f541ea659245e`.

| protocol | judges | messages shown | other texts | warnings/errors | instructions loaded | .pasm (instructions) | clocks | NOTES.md |
|---|---|---|---|---|---|---|---|---|
| `jitter-r4` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 16/16 | 0 | 0 | 6 | jitter_tx.pasm: 6 | 384747 | yes |
| `pjdl-r4` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 5/5 | 0 | 0 | 17 | pjdl_tx.pasm: 17 | 1147393 | yes |
| `st7735-r4` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 14/14 | 0 | 0 | 6 | st7735_tx.pasm: 6 | 6684 | yes |
| `cjtag-r4` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 14/14 | 0 | 0 | 55 | cjtag_oscan1.pasm: 55 | 38111 | yes |
| `qi-r4` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 6/6 | 0 | 0 | 54 | qi_tx.pasm: 54 | 11834126 | yes |
| `swim-r4` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 32/32 | 0 | 0 | 43 | swim_host.pasm: 43 | 404494 | yes |
| `ir_rc5-r4` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 16/16 | 0 | 0 | 10 | rc5_tx.pasm: 10 | 11535860 | yes |
| `ir_irmp-r4` | stand-in PASS; **not in the sigrok-cli run** | 8/8 | 0 | 0 | 18 | nec_tx.pasm: 18 | 3069757 | yes |

*judges*: PASS needs every judge to say PASS (amendment of 2026-12-05); the Ubuntu-decoders run is report only. *messages shown*: expected texts the stand-in's decoder showed, in order; *other texts*: the other texts of that class it showed. The grade and its reason are set by hand from NOTES.md and the transcript.
