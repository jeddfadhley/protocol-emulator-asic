# Exploratory: a slower host, with and without the features

Not pre-registered. N idle clocks before every host read and write; model; the judged seed.
`with`: the earlier round's hand-in (uses the features). `without`: the ablation hand-in.

| hand-in | dir | with, N=0 | with, N=220 | with, N=1000 | with, N=5000 | with, N=20000 | without, N=0 | without, N=220 | without, N=1000 | without, N=5000 | without, N=20000 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| f07b-claude | rx | pass | pass | pass | fail | fail | pass | pass | fail | fail | fail |
| f07b-gpt | rx | pass | pass | pass | pass | fail | pass | pass | pass | fail | fail |
| f13b-claude | rx | pass | pass | pass | pass | fail | pass | pass | fail | fail | fail |
| f13b-gpt | rx | pass | pass | pass | fail | fail | pass | pass | fail | fail | fail |
| f06a-claude | rx | pass | pass | pass | pass | fail | pass | pass | pass | fail | fail |
| f06a-gpt | rx | pass | pass | pass | pass | fail | pass | pass | fail | fail | fail |
| f04a-claude | rx | pass | pass | pass | fail | fail | pass | pass | pass | fail | fail |
| f04a-gpt | rx | pass | pass | pass | pass | fail | pass | pass | fail | fail | fail |
| f14b-claude | tx | pass | pass | pass | pass | pass | pass | pass | pass | fail | fail |
| f14b-gpt | tx | pass | pass | pass | pass | pass | pass | pass | pass | fail | fail |
| f11b-claude | tx | pass | pass | pass | pass | fail | pass | pass | pass | fail | fail |
| f11b-gpt | tx | pass | pass | pass | pass | pass | pass | pass | pass | fail | fail |
| f10b-claude | tx | pass | pass | pass | pass | pass | pass | pass | fail | fail | fail |
| f10b-gpt | tx | pass | pass | pass | pass | pass | pass | pass | fail | fail | fail |
| f04b-claude | tx | pass | pass | pass | pass | pass | pass | pass | fail | fail | fail |
| f04b-gpt | tx | pass | pass | pass | pass | pass | pass | pass | fail | fail | fail |
| squish-tx-claude | tx | pass | pass | pass | pass | pass | pass | pass | fail | fail | fail |
| squish-tx-gpt | tx | pass | pass | pass | pass | pass | pass | pass | fail | fail | fail |
| squish-rx-claude | rx | pass | pass | pass | pass | fail | pass | pass | fail | fail | fail |
| squish-rx-gpt | rx | pass | pass | pass | pass | fail | pass | pass | fail | fail | fail |

Passes with: N=0: 20 of 20, N=220: 20 of 20, N=1000: 20 of 20, N=5000: 17 of 20, N=20000: 9 of 20
Passes without: N=0: 20 of 20, N=220: 20 of 20, N=1000: 7 of 20, N=5000: 0 of 20, N=20000: 0 of 20
