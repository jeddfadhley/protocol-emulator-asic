# Plain-PIO arm: the rule on the 40 existing hand-ins of the ten tasks

Made by `stranger/ablation-pio/usage_scan.py` before the seal. Each hand-in ran once on the
model at its own round's seed with `piorule.attach()` recording every host access.
`full`: the invented and SQUISH rounds' hand-ins (every feature available).
`ablation`: the ablation study's hand-ins (the five "Beyond PIO" features off).
Words per engine counts distinct instruction-memory addresses written (all pages).

| hand-in | arm | dir | model verdict | T | C | L | H | R | S | W | A | I | E | M | P | Z | N | words per engine | one-block words |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| f04a-claude | full | rx | PASS | x | x | - | - | x | x | - | x | x | x | x | x | x | - | 512, 0, 0 | 512 |
| f04a-gpt | full | rx | PASS | x | x | - | - | x | x | - | x | x | x | - | x | x | - | 52, 82, 91 | 225 |
| f04b-claude | full | tx | PASS | - | x | - | - | x | x | - | x | - | - | - | x | x | - | 92, 0, 0 | 92 |
| f04b-gpt | full | tx | PASS | - | x | - | - | x | x | - | x | - | - | - | x | x | - | 64, 28, 0 | 92 |
| f06a-claude | full | rx | PASS | x | x | - | - | x | x | - | x | x | - | - | x | x | - | 61, 152, 0 | 213 |
| f06a-gpt | full | rx | PASS | x | x | - | - | x | x | x | x | x | x | - | x | x | - | 106, 109, 10 | 225 |
| f07b-claude | full | rx | PASS | x | x | - | - | x | x | x | x | - | x | - | x | x | - | 444, 0, 0 | 444 |
| f07b-gpt | full | rx | PASS | x | x | - | - | x | x | x | x | x | - | x | x | x | - | 128, 104, 63 | 295 |
| f10b-claude | full | tx | PASS | - | x | - | - | x | x | - | x | - | - | x | x | x | - | 384, 0, 0 | 384 |
| f10b-gpt | full | tx | PASS | - | x | - | - | x | x | - | x | - | - | x | x | x | - | 192, 0, 0 | 192 |
| f11b-claude | full | tx | PASS | - | x | - | - | x | x | - | - | - | - | - | x | x | - | 178, 0, 0 | 178 |
| f11b-gpt | full | tx | PASS | - | x | - | - | x | x | - | - | - | - | - | x | x | - | 32, 44, 0 | 76 |
| f13b-claude | full | rx | PASS | x | x | - | - | x | x | - | x | - | - | x | x | x | - | 280, 0, 0 | 280 |
| f13b-gpt | full | rx | PASS | x | x | x | - | x | x | x | x | x | x | x | x | x | - | 93, 26, 12 | 131 |
| f14b-claude | full | tx | PASS | - | x | - | - | x | - | - | x | - | - | - | x | x | - | 53, 0, 0 | 53 |
| f14b-gpt | full | tx | PASS | - | x | - | - | x | - | - | x | - | - | - | x | x | - | 40, 0, 0 | 40 |
| squish-tx-claude | full | tx | PASS | - | x | - | - | x | x | - | x | - | - | - | x | x | - | 37, 0, 0 | 37 |
| squish-tx-gpt | full | tx | PASS | - | - | - | - | x | x | - | x | - | - | - | - | - | - | 29, 0, 0 | 29 |
| squish-rx-claude | full | rx | PASS | x | x | - | - | x | x | - | x | x | x | x | x | x | - | 95, 30, 0 | 125 |
| squish-rx-gpt | full | rx | PASS | x | x | - | - | x | x | x | x | x | x | - | x | x | - | 81, 27, 8 | 116 |
| f07b-claude | ablation | rx | PASS | - | - | - | - | - | x | - | x | - | - | - | x | x | - | 60, 37, 280 | 377 |
| f07b-gpt | ablation | rx | PASS | - | - | - | - | - | x | x | x | x | - | - | x | x | - | 426, 124, 124 | 674 |
| f13b-claude | ablation | rx | PASS | - | - | - | - | - | x | - | x | - | x | x | x | x | - | 381, 411, 344 | 1136 |
| f13b-gpt | ablation | rx | PASS | - | - | - | - | - | x | - | x | x | x | x | x | x | - | 512, 486, 481 | 1479 |
| f06a-claude | ablation | rx | PASS | - | - | - | - | - | x | x | x | x | - | x | x | x | - | 413, 228, 45 | 686 |
| f06a-gpt | ablation | rx | PASS | - | - | - | - | - | x | x | x | x | x | x | x | x | - | 118, 131, 67 | 316 |
| f04a-claude | ablation | rx | PASS | - | - | - | - | - | x | - | x | x | x | - | x | x | - | 250, 81, 250 | 581 |
| f04a-gpt | ablation | rx | PASS | - | - | - | - | - | x | x | x | x | x | - | x | x | - | 222, 117, 113 | 452 |
| f14b-claude | ablation | tx | PASS | - | - | - | - | - | x | - | x | - | - | x | x | x | - | 112, 28, 0 | 140 |
| f14b-gpt | ablation | tx | PASS | - | - | - | - | - | x | - | - | - | - | - | x | x | - | 53, 0, 0 | 53 |
| f11b-claude | ablation | tx | PASS | - | - | - | - | - | x | - | x | - | - | x | x | x | - | 75, 57, 43 | 175 |
| f11b-gpt | ablation | tx | PASS | - | - | - | - | - | x | - | x | - | - | - | x | x | - | 56, 56, 0 | 112 |
| f10b-claude | ablation | tx | PASS | - | - | - | - | - | x | - | x | - | - | x | x | x | - | 224, 0, 0 | 224 |
| f10b-gpt | ablation | tx | PASS | - | - | - | - | - | x | - | x | - | - | x | x | x | - | 320, 0, 0 | 320 |
| f04b-claude | ablation | tx | PASS | - | - | - | - | - | x | - | x | - | - | - | x | x | - | 122, 2, 0 | 124 |
| f04b-gpt | ablation | tx | PASS | - | - | - | - | - | x | - | x | - | - | - | x | x | - | 60, 35, 0 | 95 |
| squish-tx-claude | ablation | tx | PASS | - | - | - | - | - | x | - | x | - | - | - | - | - | - | 27, 0, 0 | 27 |
| squish-tx-gpt | ablation | tx | PASS | - | - | - | - | - | x | - | x | - | - | - | - | - | - | 27, 0, 0 | 27 |
| squish-rx-claude | ablation | rx | PASS | - | - | - | - | - | x | x | x | x | x | - | x | x | - | 114, 38, 18 | 170 |
| squish-rx-gpt | ablation | rx | PASS | - | - | - | - | - | x | x | x | x | x | - | x | x | - | 45, 93, 104 | 242 |

Letters: T wait timeouts; C CRC unit; L line decoder; H half-clock edges; R packet RAM + DMA; S skip; W wake; A add (mov x, x + src); I TIME; E edge waits; M multiply unit; P pages; Z program size (32 words, loaded once); N other non-PIO.
- **ablation** (20 hand-ins): PASS 20; clean of the rule 0; using each: T 0, C 0, L 0, H 0, R 0, S 20, W 6, A 19, I 8, E 7, M 8, P 18, Z 18, N 0.
- **full** (20 hand-ins): PASS 20; clean of the rule 0; using each: T 10, C 19, L 1, H 0, R 20, S 18, W 5, A 18, I 8, E 7, M 7, P 19, Z 19, N 0.
