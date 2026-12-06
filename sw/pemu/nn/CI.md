# Classifier search on GitHub Actions

`.github/workflows/nn-search.yaml` runs `sw/pemu/nn/ci_search.py` on GitHub's
free runners (public repo: about 20 jobs at once, 4 cores and 6 hours each), so
a round can try many training settings in parallel instead of on the laptop.

## Honesty rules (unchanged from ROUND3.md)
- **VAL and TRAIN only.** The workflow never sets `R3_FINAL` or `R2_FINAL`;
  `ci_search.py` exits if either is set, disables `fresh_catalogue()` /
  `fresh_dataset()`, drops the OLD-TEST directories before opening any capture,
  and checks that no capture it reads is listed in `round3_fresh_files.txt`.
- UberGuidoZ/Flipper-IRDB (FRESH-IR) is never cloned.
- The one FRESH-TEST run stays a local, deliberate step (`R3_FINAL=1`).
- A CI search is a step-g search: it chooses on VAL. Declare the grid and the
  rule (below) in the round's notes before launching it.

## Data
Fetched at the commits the local round-2/3 studies used, shallow, cached by
`actions/cache` (key = both commits):

| set | repository | commit |
|---|---|---|
| sigrok-dumps | github.com/sigrokproject/sigrok-dumps | `0ad13477abc959d37fc9a5acbd23901c371c9c76` (2024-10-07) |
| Flipper IRDB (official) | github.com/flipperdevices/irdb | `f7b15366521cc81ba11b341538f0097bddbb748b` (2026-04-24) |

Splits (ROUND3.md): VAL = sigrok dirs with `crc32(dir) % 3 == 0` and IRDB VAL
brands; TRAIN-REAL = old-TEST dirs with `crc32(dir + "|r3") % 2 == 0` and IRDB
TRAIN brands. Up to K = 5 windows of 1,022 runs per wire, CLKDIV auto, 4 files
per directory.

## Jobs
1. **plan**: expands the grid (or the `configs` JSON), checks every config
   against the checked-out code (e.g. `aug: 3`, `neg`, `cw_power` need round-3
   code and fail here rather than silently), deals them round-robin to shards.
2. **prepare**: fetches the dumps, makes the VAL/TRAIN recordings, the IRDB
   recordings and the simulation set (SIM_SEED, 40 x 10 per source, uniform
   data), uploads them as one artifact (`nn-prepared`).
3. **shard** x N: per config, generates the training set (`train.dataset`,
   fixed data seed, cached per code hash), adds TRAIN-REAL if asked, trains with
   the config's seed (QAT, `train.train`), evaluates on VAL, writes
   `<name>.json` (config, metrics, timings) and `weights/<name>.json`.
4. **merge**: ranks every config and writes the table to the run summary;
   artifact `nn-search-<round>` holds all results, weights and `ranking.json`.

## Selection rule (ROUND3.md + amendment 1)
Per config: the margin threshold t (grid 0..128) with the largest sigrok-VAL
coverage at VAL AwA >= 95% and VAL negatives rejected >= 80%, voted per wire
(K = 5); if no t qualifies, the best AwA + negatives. Ranking: weights <=
1,536 B first, then configs meeting the rule by coverage, then the rest by AwA +
negatives, ties -> fewer MACs. Reported beside it (not used): single-window VAL,
IRDB-VAL at the chosen t, simulation accuracy (all and held-out generators).

## Configs
Keys and defaults: `DEFAULT` in `ci_search.py` (blocks, hidden, lr, lr2,
epochs, l2, batch, seed, cw_power, aug, n_base, n_aug, neg, real, real_repeat,
data_seed, optional name). Named grids: `smoke` (4 tiny configs, plumbing
only), `hp` (24: blocks x hidden x lr x seed), `data` (24: real x aug x hidden x
seed), `r3` (24, needs round-3 code committed). Add grids to `GRIDS`.
Hard-example mining (round-3 step d) is not in CI yet: it is sequential.

## Launching
The workflow file is on main too (needed for `gh workflow run`); `--ref`
picks the code that runs.

    # a 20-shard search over a named grid
    gh workflow run nn-search.yaml --ref v5 -f grid=hp -f shards=20 -f round=r4-hp
    # explicit configs
    gh workflow run nn-search.yaml --ref v5 -f shards=20 -f round=r4-x \
        -f configs='[{"hidden":[24],"real":true,"seed":1}, {"hidden":[24],"real":true,"seed":2}]'
    gh run watch            # then: gh run download <id> -n nn-search-r4-hp

Only committed code runs: commit (and push) the round's code to v5 first.
Locally, the same steps: see the docstring of `ci_search.py`.

## Round 4 (ROUND4.md)
Configs `{"r4": NAME, "name": NAME}` (NAME in `round4.CANDIDATES`) train one round-4
candidate per config. `prepare` then also runs `round4.prepare_ci`: it fetches
danshev/VEVOR-TV-Lift-in-Apple-Home at its pinned commit and builds TRAIN4-REAL
(`prepared/r4/real4_48.npz`) from **TRAIN captures only** (round 4's split: old
TRAIN-REAL directories plus the 70% of never-used files whose hash says TRAIN, some of
them in old OLD-TEST directories); it never opens a VAL, VAL4, FRESH, FRESH4, RESERVE or
round-3 OLD-TEST capture (asserted in `round4.chip_cache4`). Shards only train; VAL4 /
old VAL evaluation and selection are local (`python3 -m pemu.nn.round4 eval`).

    gh workflow run nn-search.yaml --ref v5 -f shards=3 -f round=r4 \
        -f configs='[{"r4":"r4_len","name":"r4_len"},{"r4":"r4_sim","name":"r4_sim"},{"r4":"r4_cap","name":"r4_cap"}]'

## Round 5 (ROUND5.md)
Configs `{"r5": NAME, "name": NAME}` (NAME in `round5.CANDIDATES`). `prepare` also runs
`round5.prepare_ci`: TRAIN-REAL for round 5 (`prepared/r5/real5_cap3_48.npz`, `real5_all_48.npz`)
from TRAIN captures only (round 4's TRAIN plus the TRAIN negative sources); shards generate
g3 + g4 + NEG5 / servo / pwm_sweep and train. Selection is local, on SEL5:
`python3 -m pemu.nn.round5 eval DUMPS IRDB VEVOR --weights DIR [--emit]`.

    gh workflow run nn-search.yaml --ref v5 -f shards=3 -f round=r5 \
        -f configs='[{"r5":"r5_neg","name":"r5_neg"},{"r5":"r5_ft","name":"r5_ft"},{"r5":"r5_irall","name":"r5_irall"}]'

## Round 6 (ROUND6.md)
Configs `{"r6": NAME, "name": NAME}` (NAME in `round6.CANDIDATES`). `prepare` also runs `round6.prepare_ci`:
it downloads the round-6 TRAIN sources' files (`r6_files.json`, SHA-256 checked; the split is `r6_split.json`)
and builds TRAIN6-REAL (`prepared/r6/real6_all_48.npz` = round 5's `real5_all_48.npz` + the new TRAIN windows).
Selection is local, on SEL6: `python3 -s -E -m pemu.nn.round6 eval DUMPS IRDB VEVOR --weights DIR [--emit]`.

    gh workflow run nn-search.yaml --ref v5 -f shards=2 -f round=r6 \
        -f configs='[{"r6":"r6_irall","name":"r6_irall"},{"r6":"r6_ft","name":"r6_ft"}]'

## Round 8 (ROUND8.md): the home PC's GPU
Teachers need a GPU, so round 8 runs on the owner's home PC (self-hosted runner `home-pc`), which is
attached only to the private repository jeddfadhley/pemu-builds. Its workflow `nn-gpu.yaml` checks out
this public repository at `ref`, keeps the pinned sigrok-dumps / IRDB copies on the runner, and runs
`python -m pemu.nn.round8 gpu SIGROK IRDB OUT [--smoke]` in `pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime`
with `--gpus all`: TRAIN7-REAL with raw runs (round 7's TRAIN sources only), the teachers (4 folds each),
out-of-fold soft targets, and the three students (CPU, in parallel). Artifact `nn-gpu-<label>`: student
weights, teacher networks (numpy), `round8_gpu.json` (times), the log. Selection is local:
`python3 -s -E -m pemu.nn.round8 eval DUMPS IRDB VEVOR --weights DIR/weights --teachers DIR`.

    gh workflow run nn-gpu.yaml -R jeddfadhley/pemu-builds -f ref=v5-nn8 -f label=r8
