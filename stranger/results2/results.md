Seeded with the drand randomness `8866fddfb76a6858af99c50bcb922f3554673eae2e35fe3753cf7e6de92f206f`.

| protocol | judges | messages shown | other texts | warnings/errors | instructions loaded | .pasm (instructions) | clocks | NOTES.md |
|---|---|---|---|---|---|---|---|---|
| `sle44xx` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 12/12 | 0 | 0 | 9 | sle44xx_cmd.pasm: 9 | 329578 | yes |
| `em4305` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 34/34 | 0 | 0 | 18, 62 | em4305_enc.pasm: 62, em4305_mod.pasm: 18 | 5813959 | yes |
| `ir_sirc` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 7/7 | 0 | 0 | 15 | sirc_tx.pasm: 15 | 14221862 | yes |
| `ir_rc6` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 8/8 | 0 | 0 | 22 | rc6_tx.pasm: 22 | 13656649 | yes |
| `tdm_audio` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 40/40 | 0 | 0 | 5 | tdm_tx.pasm: 5 | 5767 | yes |
| `t55xx` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 8/8 | 0 | 0 | 26 | t55xx_write.pasm: 26 | 13782753 | yes |
| `maple_bus` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 24/24 | 0 | 0 | 42 | maple_tx.pasm: 42 | 29032 | yes |
| `xy2-100` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 24/24 | 0 | 0 | 12 | xy2_tx.pasm: 12 | 17854 | yes |
| `flexray` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 296/296 | 0 | 0 | 80, 14 | flexray_hcrc.pasm: 14, flexray_tx.pasm: 80 | 20620 | yes |
| `dsi` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 16/16 | 0 | 0 | 11 | dsi_tx.pasm: 11 | 10449909 | yes |

*judges*: PASS needs every judge to say PASS (amendment of 2026-12-05); the Ubuntu-decoders run is report only. *messages shown*: expected texts the stand-in's decoder showed, in order; *other texts*: the other texts of that class it showed. The grade and its reason are set by hand from NOTES.md and the transcript.
