Seeded with the drand randomness `56798a78a3368b11a17cbb5dff7be263c3eaad9c5ea068a342e4e836d4a53a87`.

| protocol | judges | messages shown | other texts | warnings/errors | instructions loaded | .pasm (instructions) | clocks | NOTES.md |
|---|---|---|---|---|---|---|---|---|
| `aud` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 40/40 | 0 | 0 | 11 | aud_bt.pasm: 11 | 1778 | yes |
| `cec` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 8/8 | 0 | 0 | 20 | cec_tx.pasm: 20 | 1427037 | yes |
| `example_uart` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 12/12 | 0 | 0 | 6 | - | 3870 | no |
| `lfast` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 181/181 | 0 | 0 | 47 | lfast_tx.pasm: 47 | 27725 | yes |
| `microwire` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 233/233 | 0 | 0 | 8 | microwire_tx.pasm: 8 | 22151 | yes |
| `morse` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 8/8 | 0 | 0 | 176 | morse_tx.pasm: 176 | 114463 | yes |
| `rc_encode` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 12/12 | 0 | 0 | 16 | rc_tx.pasm: 16 | 14355 | yes |
| `sda2506` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 16/16 | 0 | 0 | 8 | sda2506_tx.pasm: 8 | 15008 | yes |
| `seven_segment` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 58/58 | 0 | 0 | 5 | seven_segment.pasm: 5 | 29325 | yes |
| `swim` | FAIL: judge did not finish (exit 1); see swim.log | - | - | - | - | - | - | yes |
| `usb_power_delivery` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 43/43 | 0 | 0 | 142 | pd_tx.pasm: 142 | 707151 | yes |

*judges*: PASS needs every judge to say PASS (amendment of 2026-12-05); the Ubuntu-decoders run is report only. *messages shown*: expected texts the stand-in's decoder showed, in order; *other texts*: the other texts of that class it showed. The grade and its reason are set by hand from NOTES.md and the transcript.
