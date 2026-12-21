# Ablation study: the rule on the 64 earlier hand-ins, run on the model

Made by `stranger/ablation/dynamic_scan.py` before the seal. Each hand-in ran at its own round's
seed with `features.attach()` recording every host access. `Cf`: the program feeds the CRC
(a checksum or parity); `Cs`: it only uses the CRC register as a spare register.
`static` is the static scan's answer for the same hand-in (`=` same set).

| hand-in | dir | grade | model verdict now | T | C | L | H | R | static | instruction words loaded |
|---|---|---|---|---|---|---|---|---|---|---|
| f01b-claude | rx | pass | PASS | yes | Cf | - | - | yes | = | 244 |
| f01b-gpt | rx | pass | PASS | yes | Cf | - | - | yes | = | 107 |
| f02a-claude | rx | pass | PASS | yes | Cf | - | - | yes | = | 340 |
| f02a-gpt | rx | pass with host help | PASS | yes | Cf | - | - | yes | = | 148 |
| f02b-claude | tx | pass | PASS | - | Cf | - | - | - | = | 74 |
| f02b-gpt | tx | pass | PASS | - | Cf | - | - | yes | = | 58 |
| f03a-claude | rx | pass | PASS | yes | Cf | - | - | yes | = | 363 |
| f03a-gpt | rx | pass | PASS | yes | Cf | - | - | yes | = | 200 |
| f03b-claude | rx | pass with host help | PASS | yes | Cs | yes | - | yes | = | 178 |
| f03b-gpt | rx | pass with host help | PASS | yes | Cs | - | - | yes | = | 174 |
| f04a-claude | rx | pass | PASS | yes | Cf | - | - | yes | = | 512 |
| f04a-gpt | rx | pass | PASS | yes | Cf | - | - | yes | = | 225 |
| f04b-claude | tx | pass | PASS | - | Cs | - | - | yes | = | 92 |
| f04b-gpt | tx | pass | PASS | - | Cs | - | - | yes | = | 92 |
| f05a-claude | tx | pass | PASS | - | Cs | - | - | yes | = | 59 |
| f05a-gpt | tx | pass | PASS | - | Cs | - | - | yes | = | 46 |
| f05b-claude | rx | pass with host help | PASS | yes | Cs | - | - | yes | = | 136 |
| f05b-gpt | rx | pass with host help | PASS | yes | Cs | yes | - | yes | = | 126 |
| f06a-claude | rx | pass | PASS | yes | Cf | - | - | yes | static CLRT | 213 |
| f06a-gpt | rx | pass | PASS | yes | Cf | - | - | yes | = | 225 |
| f07a-claude | tx | pass | PASS | - | Cf | - | - | - | = | 113 |
| f07a-gpt | tx | pass | PASS | - | Cf | - | - | - | = | 81 |
| f07b-claude | rx | pass | PASS | yes | Cf | - | - | yes | = | 444 |
| f07b-gpt | rx | pass | PASS | yes | Cf | - | - | yes | = | 295 |
| f08a-claude | rx | pass | PASS | yes | Cf | yes | - | yes | = | 177 |
| f08a-gpt | rx | pass with host help | PASS | yes | Cs | yes | - | yes | = | 639 |
| f08b-claude | tx | pass | PASS | - | Cf | - | - | yes | = | 51 |
| f08b-gpt | tx | pass | PASS | - | Cf | - | - | yes | = | 37 |
| f09a-claude | tx | pass | PASS | - | Cs | - | - | - | = | 126 |
| f09a-gpt | tx | pass | PASS | - | Cs | - | - | yes | = | 90 |
| f09b-claude | tx | pass | PASS | - | Cf | - | - | yes | = | 127 |
| f09b-gpt | tx | pass | PASS | - | Cf | - | - | yes | = | 55 |
| f10b-claude | tx | pass | PASS | - | Cs | - | - | yes | = | 384 |
| f10b-gpt | tx | pass | PASS | - | Cs | - | - | yes | = | 192 |
| f11a-claude | rx | pass | PASS | yes | Cf | - | - | yes | = | 392 |
| f11a-gpt | rx | pass | PASS | yes | Cf | - | - | yes | = | 330 |
| f11b-claude | tx | pass | PASS | - | Cf | - | - | yes | = | 178 |
| f11b-gpt | tx | pass | PASS | - | Cf | - | - | yes | = | 76 |
| f12a-claude | tx | pass | PASS | - | Cs | - | - | yes | = | 54 |
| f12a-gpt | tx | pass | PASS | - | - | - | - | - | = | 40 |
| f12b-claude | tx | pass | PASS | - | Cf | - | - | yes | = | 64 |
| f12b-gpt | tx | pass | PASS | - | Cf | - | - | yes | = | 47 |
| f13a-claude | rx | pass | PASS | yes | Cs | - | - | yes | = | 640 |
| f13a-gpt | rx | pass with host help | PASS | yes | Cs | - | - | yes | = | 258 |
| f13b-claude | rx | pass | PASS | yes | Cs | - | - | yes | = | 280 |
| f13b-gpt | rx | pass with host help | PASS | yes | Cs | yes | - | yes | = | 131 |
| f14b-claude | tx | pass | PASS | - | Cf | - | - | yes | = | 53 |
| f14b-gpt | tx | pass | PASS | - | Cf | - | - | yes | = | 40 |
| f15a-claude | rx | pass | PASS | yes | Cf | - | - | yes | = | 110 |
| f15a-gpt | rx | pass | PASS | yes | Cf | - | - | yes | = | 112 |
| f15b-claude | tx | pass | PASS | - | Cs | - | - | yes | = | 60 |
| f15b-gpt | tx | pass | PASS | - | Cs | - | - | yes | = | 47 |
| f16a-claude | tx | pass | PASS | - | Cf | - | - | yes | = | 125 |
| f16a-gpt | tx | pass | PASS | - | Cf | - | - | yes | = | 70 |
| f17a-claude | rx | pass | PASS | yes | Cf | - | - | yes | = | 62 |
| f17a-gpt | rx | pass | PASS | yes | Cf | - | - | yes | = | 159 |
| f17b-claude | tx | pass | PASS | - | Cs | - | - | - | = | 109 |
| f17b-gpt | tx | pass | PASS | - | Cs | - | - | yes | = | 59 |
| f18b-claude | rx | pass with host help | PASS | yes | Cs | - | - | yes | = | 319 |
| f18b-gpt | rx | pass with host help | PASS | yes | Cs | - | - | yes | = | 302 |
| squish-tx-claude | tx | pass | PASS | - | Cs | - | - | yes | = | 37 |
| squish-tx-gpt | tx | pass | PASS | - | - | - | - | yes | = | 29 |
| squish-rx-claude | rx | pass | PASS | yes | Cs | - | - | yes | = | 125 |
| squish-rx-gpt | rx | pass | PASS | yes | Cs | - | - | yes | = | 116 |

Verdicts: 64 of 64 PASS (every one passed in its round).
Hand-ins where the run and the static scan differ: 1.
Hand-ins using each feature: T 32, C 62, L 5, H 0, R 58; none of the five: 1.
