# Ablation study, step 1: which hand-ins use a "Beyond PIO" feature (static)

Made by `stranger/ablation/static_scan.py`: assembled programs and the text of `handin.py`,
no simulation. T wait timeouts, C CRC unit, L line decoder, H half-clock edges, R packet RAM + DMA
(the rule is in `stranger/ablation/features.py`). `other` lists what else the programs use that a
stock RP2040 PIO block lacks; those are not disabled in this study.

| hand-in | dir | grade | T | C | L | H | R | words | other (not disabled) |
|---|---|---|---|---|---|---|---|---|---|
| f01b-claude | rx | pass | yes | yes | - | - | yes | 244 | add, mac, page, skip, time |
| f01b-gpt | rx | pass | yes | yes | - | - | yes | 107 | add, edge, skip, time |
| f02a-claude | rx | pass | yes | yes | - | - | yes | 340 | add, page, skip, time, wake |
| f02a-gpt | rx | pass with host help | yes | yes | - | - | yes | 148 | add, mac, page, skip, time |
| f02b-claude | tx | pass | - | yes | - | - | - | 74 | page, skip, wake |
| f02b-gpt | tx | pass | - | yes | - | - | yes | 58 | add, skip |
| f03a-claude | rx | pass | yes | yes | - | - | yes | 363 | add, page, skip |
| f03a-gpt | rx | pass | yes | yes | - | - | yes | 200 | add, edge, page, skip, time, wake |
| f03b-claude | rx | pass with host help | yes | yes | yes | - | yes | 178 | add, edge, mac, page, skip, time |
| f03b-gpt | rx | pass with host help | yes | yes | - | - | yes | 174 | add, skip, time, wake |
| f04a-claude | rx | pass | yes | yes | - | - | yes | 512 | add, edge, mac, page, skip, time |
| f04a-gpt | rx | pass | yes | yes | - | - | yes | 225 | add, edge, page, skip, time |
| f04b-claude | tx | pass | - | yes | - | - | yes | 92 | add, page, skip |
| f04b-gpt | tx | pass | - | yes | - | - | yes | 92 | add, skip |
| f05a-claude | tx | pass | - | yes | - | - | yes | 59 | add, skip |
| f05a-gpt | tx | pass | - | yes | - | - | yes | 46 | add, skip |
| f05b-claude | rx | pass with host help | yes | yes | - | - | yes | 136 | add, skip, time, wake |
| f05b-gpt | rx | pass with host help | yes | yes | yes | - | yes | 94 | add, page, skip |
| f06a-claude | rx | pass | yes | yes | yes | - | yes | 213 | add, page, skip, time |
| f06a-gpt | rx | pass | yes | yes | - | - | yes | 225 | add, edge, page, skip, time, wake |
| f07a-claude | tx | pass | - | yes | - | - | - | 113 | add, page, skip, wake |
| f07a-gpt | tx | pass | - | yes | - | - | - | 81 | add, page, skip |
| f07b-claude | rx | pass | yes | yes | - | - | yes | 444 | add, edge, page, skip, wake |
| f07b-gpt | rx | pass | yes | yes | - | - | yes | 295 | add, page, skip, time, wake |
| f08a-claude | rx | pass | yes | yes | yes | - | yes | 177 | add, page, skip, time |
| f08a-gpt | rx | pass with host help | yes | yes | yes | - | yes | 639 | add, mac, page, skip, time, wake |
| f08b-claude | tx | pass | - | yes | - | - | yes | 51 | add, skip |
| f08b-gpt | tx | pass | - | yes | - | - | yes | 37 | skip |
| f09a-claude | tx | pass | - | yes | - | - | - | 126 | add, page, skip |
| f09a-gpt | tx | pass | - | yes | - | - | yes | 90 | add, page, skip |
| f09b-claude | tx | pass | - | yes | - | - | yes | 127 | page, skip |
| f09b-gpt | tx | pass | - | yes | - | - | yes | 55 | add, skip |
| f10b-claude | tx | pass | - | yes | - | - | yes | 384 | add, mac, page, skip |
| f10b-gpt | tx | pass | - | yes | - | - | yes | 192 | add, mac, page, skip |
| f11a-claude | rx | pass | yes | yes | - | - | yes | 392 | add, edge, mac, page, skip, time, wake |
| f11a-gpt | rx | pass | yes | yes | - | - | yes | 330 | add, edge, mac, page, skip, time |
| f11b-claude | tx | pass | - | yes | - | - | yes | 178 | page, skip |
| f11b-gpt | tx | pass | - | yes | - | - | yes | 76 | skip |
| f12a-claude | tx | pass | - | yes | - | - | yes | 54 | add, skip |
| f12a-gpt | tx | pass | - | - | - | - | - | 40 | add, skip |
| f12b-claude | tx | pass | - | yes | - | - | yes | 64 | add |
| f12b-gpt | tx | pass | - | yes | - | - | yes | 47 | add |
| f13a-claude | rx | pass | yes | yes | - | - | yes | 640 | add, edge, mac, page, skip, time |
| f13a-gpt | rx | pass with host help | yes | yes | - | - | yes | 258 | add, edge, mac, page, skip, time |
| f13b-claude | rx | pass | yes | yes | - | - | yes | 280 | add, page, skip |
| f13b-gpt | rx | pass with host help | yes | yes | yes | - | yes | 131 | add, edge, page, skip, wake |
| f14b-claude | tx | pass | - | yes | - | - | yes | 53 | add |
| f14b-gpt | tx | pass | - | yes | - | - | yes | 40 | add |
| f15a-claude | rx | pass | yes | yes | - | - | yes | 110 | add, edge, page, skip, time |
| f15a-gpt | rx | pass | yes | yes | - | - | yes | 112 | add, edge, skip, time, wake |
| f15b-claude | tx | pass | - | yes | - | - | yes | 60 | mac, skip |
| f15b-gpt | tx | pass | - | yes | - | - | yes | 47 | add, mac, skip |
| f16a-claude | tx | pass | - | yes | - | - | yes | 125 | add, page, skip |
| f16a-gpt | tx | pass | - | yes | - | - | yes | 70 | skip |
| f17a-claude | rx | pass | yes | yes | - | - | yes | 62 | add, skip, time |
| f17a-gpt | rx | pass | yes | yes | - | - | yes | 159 | add, page, skip, time, wake |
| f17b-claude | tx | pass | - | yes | - | - | - | 109 | add, page, skip |
| f17b-gpt | tx | pass | - | yes | - | - | yes | 59 | add, skip |
| f18b-claude | rx | pass with host help | yes | yes | - | - | yes | 319 | add, edge, page, skip, time, wake |
| f18b-gpt | rx | pass with host help | yes | yes | - | - | yes | 214 | add, mac, page, skip, time, wake |
| squish-tx-claude | tx | pass | - | yes | - | - | yes | 37 | add, skip |
| squish-tx-gpt | tx | pass | - | - | - | - | yes | 29 | add, skip |
| squish-rx-claude | rx | pass | yes | yes | - | - | yes | 125 | add, edge, page, skip, time |
| squish-rx-gpt | rx | pass | yes | yes | - | - | yes | 116 | add, edge, page, skip, time, wake |
