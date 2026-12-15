Seeded with the drand randomness `56798a78a3368b11a17cbb5dff7be263c3eaad9c5ea068a342e4e836d4a53a87`.

| protocol | judges | messages shown | other texts | warnings/errors | instructions loaded | .pasm (instructions) | clocks | NOTES.md |
|---|---|---|---|---|---|---|---|---|
| `aud` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 24/24 | 0 | 0 | 17 | aud_tx.pasm: 17 | 3407 | yes |
| `cec` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 4/4 | 0 | 0 | 24 | cec_tx.pasm: 24 | 38210043 | yes |
| `example_uart` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 12/12 | 0 | 0 | 6 | - | 3868 | no |
| `lfast` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 192/192 | 0 | 0 | 17 | lfast_tx.pasm: 17 | 19860 | yes |
| `microwire` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 288/288 | 0 | 0 | 5 | microwire_tx.pasm: 5 | 17181 | yes |
| `morse` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 18/18 | 0 | 0 | 22 | morse_tx.pasm: 22 | 167463 | yes |
| `ps2` | stand-in PASS; **not in the sigrok-cli run** | 16/16 | 0 | 0 | 13 | ps2_dev_tx.pasm: 13 | 732280 | yes |
| `rc_encode` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 10/10 | 0 | 0 | 16 | rc_tx.pasm: 16 | 53759 | yes |
| `sda2506` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 24/24 | 0 | 0 | 9 | sda2506_ctrl.pasm: 9 | 39257 | yes |
| `seven_segment` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 33/33 | 0 | 0 | 62 | seg7_hex.pasm: 62 | 1912 | yes |
| `swim` | FAIL: judge did not finish (exit 1); see swim.log | - | - | - | - | - | - | yes |
| `usb_power_delivery` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 8/8 | 0 | 0 | 21, 64 | pd_bmc.pasm: 21, pd_sym.pasm: 64 | 481418 | yes |

*judges*: PASS needs every judge to say PASS (amendment of 2026-12-05); the Ubuntu-decoders run is report only. *messages shown*: expected texts the stand-in's decoder showed, in order; *other texts*: the other texts of that class it showed. The grade and its reason are set by hand from NOTES.md and the transcript.

Attempts for protocols that were not drawn: ps2.
