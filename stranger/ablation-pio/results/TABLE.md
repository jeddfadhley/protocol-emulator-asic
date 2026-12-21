# Plain-PIO arm: grades

| hand-in | dir | claimed | judge (model) | outside the subset | words per engine | sum as one block | RTL (lockstep) | host help | grade | min |
|---|---|---|---|---|---|---|---|---|---|---|
| f07b-claude | rx | pass | PASS | none | 14, 32, 32 | 78 | PASS, 85,300 clocks equal | NONE | **pass plain** | 13 |
| f07b-gpt | rx | pass | PASS | none | 32, 32, 32 | 96 | PASS, 87,268 clocks equal | NONE | **pass plain** | 18 |
| f13b-claude | rx | pass with host help | PASS | none | 30, 21, 28 | 79 | PASS, 181,577 clocks equal | FOUND: The host de-interleaves the frame's bit planes into codeword pairs and checks the measured frame length and bit alignment against the corrected header. Firmware corrects the codewords. | **works with host help** | 25 |
| f13b-gpt | rx | pass with host help | PASS | none | 32, 32, 32 | 96 | PASS, 167,483 clocks equal | FOUND: The host de-interleaves data bits by striding through the captured bit planes to reconstruct each pair of codewords. Firmware checks the frame length and corrects the codewords. | **works with host help** | 19 |
| f06a-claude | rx | pass | PASS | none | 31, 31, 31 | 93 | PASS, 246,001 clocks equal | NONE | **pass plain** | 16 |
| f06a-gpt | rx | ? | PASS | none | 32, 32, 32 | 96 | PASS, 245,617 clocks equal | NONE | **pass plain** | 15 |
| f04a-claude | rx | pass | PASS | none | 25, 31, 32 | 88 | PASS, 172,737 clocks equal | NONE | **pass plain** | 14 |
| f04a-gpt | rx | pass | PASS | none | 32, 32, 32 | 96 | PASS, 174,227 clocks equal | NONE | **pass plain** | 18 |
| f14b-gpt2 | tx | pass | PASS | none | 30, 20, 0 | 50 | PASS, 283,543 clocks equal | NONE | **pass plain** | 5 |
| f14b-gpt | tx | pass | PASS | none | 29, 28, 0 | 57 | PASS, 290,351 clocks equal | NONE | **pass plain** | 5 |
| f11b-gpt2 | tx | pass | PASS | none | 32, 31, 29 | 92 | PASS, 470,095 clocks equal | NONE | **pass plain** | 8 |
| f11b-gpt | tx | pass | PASS | none | 32, 25, 31 | 88 | PASS, 469,623 clocks equal | NONE | **pass plain** | 8 |
| f10b-gpt2 | tx | pass | PASS | none | 32, 32, 32 | 96 | PASS, 785,079 clocks equal | NONE | **pass plain** | 13 |
| f10b-gpt | tx | ? | PASS | none | 32, 32, 32 | 96 | PASS, 741,055 clocks equal | NONE | **pass plain** | 21 |
| f04b-gpt2 | tx | pass | PASS | none | 32, 30, 32 | 94 | PASS, 219,135 clocks equal | NONE | **pass plain** | 7 |
| f04b-gpt | tx | pass | PASS | none | 32, 32, 31 | 95 | PASS, 233,915 clocks equal | NONE | **pass plain** | 6 |
| squish-tx-gpt2 | tx | pass | PASS | none | 27, 0, 0 | 27 | PASS, 170,495 clocks equal | NONE | **pass plain** | 5 |
| squish-tx-gpt | tx | ? | PASS | none | 29, 0, 0 | 29 | PASS, 182,011 clocks equal | NONE | **pass plain** | 4 |
| squish-rx-gpt2 | rx | pass | PASS | none | 31, 31, 32 | 94 | PASS, 86,527 clocks equal | NONE | **pass plain** | 11 |
| squish-rx-gpt | rx | pass | PASS | none | 32, 32, 29 | 93 | PASS, 85,800 clocks equal | NONE | **pass plain** | 14 |

## Per task, the three arms

Full-feature and ablation columns: the earlier hand-ins' judge verdict on this arm's messages
(`<task>-pio:<seed>`, results/controls.json); each was PASS in its own round too.

| task | dir | full, Claude | full, GPT | ablation, Claude | ablation, GPT | plain PIO, Claude (or second GPT) | plain PIO, GPT | result |
|---|---|---|---|---|---|---|---|---|
| f07b | rx | PASS | PASS | PASS | PASS | pass plain | pass plain | **passed plain** |
| f13b | rx | PASS | PASS | PASS | PASS | works with host help | works with host help | **works only with host help** |
| f06a | rx | PASS | PASS | PASS | PASS | pass plain | pass plain | **passed plain** |
| f04a | rx | PASS | PASS | PASS | PASS | pass plain | pass plain | **passed plain** |
| f14b | tx | PASS | PASS | PASS | PASS | pass plain (GPT, second session) | pass plain | **passed plain** |
| f11b | tx | PASS | PASS | PASS | PASS | pass plain (GPT, second session) | pass plain | **passed plain** |
| f10b | tx | PASS | PASS | PASS | PASS | pass plain (GPT, second session) | pass plain | **passed plain** |
| f04b | tx | PASS | PASS | PASS | PASS | pass plain (GPT, second session) | pass plain | **passed plain** |
| squish-tx | tx | PASS | PASS | PASS | PASS | pass plain (GPT, second session) | pass plain | **passed plain** |
| squish-rx | rx | PASS | PASS | PASS | PASS | pass plain (GPT, second session) | pass plain | **passed plain** |

claude: pass plain 3, works with host help 1 (of 4)

gpt: pass plain 9, works with host help 1 (of 10)

gpt2: pass plain 6 (of 6)

## Why each hand-in that is not a pass got its grade (first reasons)

- **f13b-claude** (works with host help; claimed pass with host help): - Host: The host de-interleaves the frame's bit planes into codeword pairs and checks the measured frame length and bit alignment against the corrected header. Firmware corrects the codewords.
- **f13b-gpt** (works with host help; claimed pass with host help): - Host: The host de-interleaves data bits by striding through the captured bit planes to reconstruct each pair of codewords. Firmware checks the frame length and corrects the codewords.

## Receive: timing corners (outside the verdict)

- f07b-claude: nominal: PASS, fast: PASS, slow: PASS
- f07b-gpt: nominal: PASS, fast: PASS, slow: PASS
- f13b-claude: nominal: PASS, fast: PASS, slow: PASS, fast_jitter: PASS, slow_jitter: PASS
- f13b-gpt: nominal: PASS, fast: PASS, slow: PASS, fast_jitter: PASS, slow_jitter: PASS
- f06a-claude: nominal: PASS, fast: PASS, slow: PASS, fast_jitter: PASS, slow_jitter: PASS
- f06a-gpt: nominal: PASS, fast: PASS, slow: PASS, fast_jitter: PASS, slow_jitter: PASS
- f04a-claude: nominal: PASS, fast: PASS, slow: PASS, slow_jitter: PASS
- f04a-gpt: nominal: PASS, fast: PASS, slow: PASS, slow_jitter: PASS
- squish-rx-gpt2: nominal: PASS, short: PASS, long: PASS, alternate: PASS
- squish-rx-gpt: nominal: PASS, short: PASS, long: PASS, alternate: PASS
