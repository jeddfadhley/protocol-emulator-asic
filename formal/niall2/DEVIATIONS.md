# Follow-up timing proofs: deviations

Dated records. Earlier entries are never edited.

## 1. The first run stopped before any prover ran (15 Dec 2026)

[PRENOTE.md](PRENOTE.md) names the first run of `ni-all2.yaml` as the counted run.
That run, [49627241820](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49627241820), started at 19:26Z.

All eight `prove` jobs stopped at their second step, "The rules, generator and runner of the counted run are unchanged".
The step fetched commit `6ad9b957` by its short id, and GitHub refuses a fetch by short id (`fatal: couldn't find remote ref 6ad9b957`).
No harness was built and no solver ran in any `prove` job, so the run holds no verdict for any program.

The `control` job did run. The leaking program ended FAIL and all five false-helper mutants were caught, as they must be.

Fix: the step now fetches the full id `6ad9b95736d7dc31a928dfa61779f675d6ff4dc1`. Nothing else changes.
The counted run is the next run of `ni-all2.yaml` on main, on the commit that holds this entry.
Its results are published as they fall, as PRENOTE.md says.
