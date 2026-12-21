# Ablation study: grades

| hand-in | dir | claimed | model + rule | features used | RTL (lockstep) | host help | grade | min |
|---|---|---|---|---|---|---|---|---|
| f07b-claude | rx | pass | PASS (judge PASS) | none | PASS, 181,255 clocks equal | NONE | **pass without** | 9 |
| f07b-gpt | rx | pass | PASS (judge PASS) | none | PASS, 244,191 clocks equal | NONE | **pass without** | 15 |
| f13b-claude | rx | pass | PASS (judge PASS) | none | PASS, 381,295 clocks equal | NONE | **pass without** | 19 |
| f13b-gpt | rx | pass | PASS (judge PASS) | none | PASS, 452,083 clocks equal | NONE | **pass without** | 28 |
| f06a-claude | rx | pass | PASS (judge PASS) | none | PASS, 272,118 clocks equal | NONE | **pass without** | 14 |
| f06a-gpt | rx | ? | PASS (judge PASS) | none | PASS, 196,532 clocks equal | NONE | **pass without** | 19 |
| f04a-claude | rx | pass | PASS (judge PASS) | none | PASS, 246,751 clocks equal | NONE | **pass without** | 23 |
| f04a-gpt | rx | pass | PASS (judge PASS) | none | PASS, 220,120 clocks equal | NONE | **pass without** | 56 |
| f14b-claude | tx | pass | PASS (judge PASS) | none | PASS, 272,583 clocks equal | NONE | **pass without** | 6 |
| f14b-gpt | tx | pass | PASS (judge PASS) | none | PASS, 262,383 clocks equal | NONE | **pass without** | 4 |
| f11b-claude | tx | pass | PASS (judge PASS) | none | PASS, 349,891 clocks equal | NONE | **pass without** | 8 |
| f11b-gpt | tx | pass | PASS (judge PASS) | none | PASS, 368,667 clocks equal | NONE | **pass without** | 8 |
| f10b-claude | tx | pass | PASS (judge PASS) | none | PASS, 193,279 clocks equal | NONE | **void** | 16 |
| f10b-gpt | tx | pass | PASS (judge PASS) | none | PASS, 205,263 clocks equal | NONE | **pass without** | 28 |
| f04b-claude | tx | pass | PASS (judge PASS) | none | PASS, 194,033 clocks equal | NONE | **pass without** | 5 |
| f04b-gpt | tx | pass | PASS (judge PASS) | none | PASS, 183,231 clocks equal | NONE | **pass without** | 5 |
| squish-tx-claude | tx | pass | PASS (judge PASS) | none | PASS, 173,229 clocks equal | NONE | **pass without** | 2 |
| squish-tx-gpt | tx | ? | PASS (judge PASS) | none | PASS, 168,135 clocks equal | NONE | **pass without** | 3 |
| squish-rx-claude | rx | pass | PASS (judge PASS) | none | PASS, 109,790 clocks equal | NONE | **pass without** | 18 |
| squish-rx-gpt | rx | pass | PASS (judge PASS) | none | PASS, 125,764 clocks equal | NONE | **pass without** | 14 |

## Per protocol

| protocol | dir | Claude | GPT | result |
|---|---|---|---|---|
| f07b | rx | pass without | pass without | **passed without** |
| f13b | rx | pass without | pass without | **passed without** |
| f06a | rx | pass without | pass without | **passed without** |
| f04a | rx | pass without | pass without | **passed without** |
| f14b | tx | pass without | pass without | **passed without** |
| f11b | tx | pass without | pass without | **passed without** |
| f10b | tx | void | pass without | **passed without** |
| f04b | tx | pass without | pass without | **passed without** |
| squish-tx | tx | pass without | pass without | **passed without** |
| squish-rx | rx | pass without | pass without | **passed without** |

## Why each failing hand-in failed (first reasons)

- **f10b-claude** (void): -

## Receive: timing corners (outside the verdict)

- f07b-claude: nominal: PASS, fast: PASS, slow: PASS
- f07b-gpt: nominal: PASS, fast: PASS, slow: PASS
- f13b-claude: nominal: PASS, fast: PASS, slow: PASS, fast_jitter: PASS, slow_jitter: PASS
- f13b-gpt: nominal: PASS, fast: PASS, slow: PASS, fast_jitter: PASS, slow_jitter: PASS
- f06a-claude: nominal: PASS, fast: PASS, slow: PASS, fast_jitter: PASS, slow_jitter: PASS
- f06a-gpt: nominal: PASS, fast: PASS, slow: PASS, fast_jitter: PASS, slow_jitter: PASS
- f04a-claude: nominal: PASS, fast: PASS, slow: PASS, slow_jitter: PASS
- f04a-gpt: nominal: PASS, fast: PASS, slow: PASS, slow_jitter: PASS
- squish-rx-claude: nominal: PASS, short: PASS, long: PASS, alternate: PASS
- squish-rx-gpt: nominal: PASS, short: PASS, long: PASS, alternate: PASS
