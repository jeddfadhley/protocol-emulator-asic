# Handover: where the project stands (updated 2026-12-05 evening)

For any new session (local or cloud) picking up the work. Facts live in the
linked files; this page only points at them.

## Branches
- `main` = **v4**, the signed-off chip (tag `v4-final`), the fallback submission.
  `src/` is frozen on main. Work on main is firmware, software, docs, CI.
- `v5` (local worktree `/Users/jedd/IdeaProjects/pemu-v5`) = the hardware
  upgrade. Plan and decisions: `docs/v5-plan.md`; stage designs:
  `docs/v5-stage-designs.md` (both on v5). Merge v5 into main only when it is
  fully green and the owner agrees.

## Key dates
- 2026-12-07 12:00 UTC: stranger-test draw (`stranger/RUNBOOK.md`).
- v5: stage 1 (SRAM) ~8 Dec, stage 1b ~9 Dec, parallel branches A/B/C
  (CRC-32+race fix then line-coding RX; third engine; MAC + on-chip
  recogniser firmware) ~9–17 Dec. Gate A 22 Dec; Gate B (hardware freeze)
  4 Jan; feature freeze 8 Jan; submit 15 Jan; deadline 18 Jan 2027 AoE.

## Where results are recorded
- Everything done and how it was checked: `docs/engineering-log.md` (keep it
  updated when results land).
- Independent AI tests (spec only): `sealed/` (README, results/). Rounds 1
  and 1b: 180 tests pass; 95% of hand mutants killed together.
- Neural recogniser: `sw/pemu/nn/ROUND{2,3}.md` (v5). Decision: on chip as
  firmware on the shared multiplier, paired with rules.
- Real-capture protocol detection: `docs/instruments.md` §3.
- Bench plan for the owner: `docs/bench-plan.md`, `docs/lab-wiring.md`.
- Drafts (video, form answers, final write-up outline): `docs/drafts/`.

## Automation (GitHub Actions, free)
- Nightly batches 01:00 / 04:00 / 07:00 UTC (`nightly.yaml`), weekly
  mutation Sundays 02:00; morning summary issue 09:00 (`morning-report.yaml`,
  label `nightly-report`).
- On demand: `gds-quick`, `gds-sweep`, `gl-timed`, `lockstep-long`,
  `mutation`, `nn-search`, `sigrok`, `reproduce`, `verilator`.
- `gds-split`: the official sign-off (same tt-gds-action versions and
  config) split into parallel jobs: route, then Magic DRC stripes, LVS, STA,
  precheck shards and GL shards, and one verdict table. `gh workflow run
  gds-split.yaml [-f ref=v5]`; `-f route_run_id=<run> -f jobs=gl` re-runs
  only some checks on an earlier run's routed layout.
- Nightly skips a heavy job when its branch has no new commit since that
  job's last successful run (pages always runs; `-f force=true` by hand
  overrides). Batches 1 and 3 also run `gds-quick` on up to 4 other `v5*`
  branches with commits in the last 24 h.
- Queue for the night: add a line to `.github/nightly-queue.txt` on main,
  `<batch> <workflow file> [--ref <branch>] [-f name=value ...]`, e.g.
  `2 gds-sweep.yaml --ref v5-b -f mode=nosignoff` (batch 1/2/3/weekly).
  The batch starts it and commits the file back without that line. Only
  existing workflow files and `--ref`/`-f` are accepted.
- One run per branch per workflow: a new `gds-quick`, `verilator`,
  `reproduce` or `gl-timed` run cancels the older one on that branch;
  `gds-sweep`, `lockstep-long`, `mutation`, `nn-search` wait instead (only
  the newest waiting run is kept). `mutation` uses at most 12 runners.
- Commit messages: end with `[skip ci]` (a push without it starts a 2.5 h
  layout build) and the Co-Authored-By line.

## Working rules agreed with the owner
- The owner does not write code; explain in plain English.
- Fable for design/review, Opus for building.
- The Claude plan is shared: ask the owner to run `/usage`; stop starting new
  agents at 60% weekly usage. Agents report once and stay quiet.
- Honesty: declare targets before testing; publish failures; label
  simulation vs hardware.
