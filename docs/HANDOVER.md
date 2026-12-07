# Handover: where the project stands (updated 2026-12-07)

For any new session (local or cloud) picking up the work. Facts live in the
linked files; this page only points at them.

## Branches and status
- `main` = **v5**, the chip being submitted (merged into main on
  2026-12-07). Tiny Tapeout GDS + precheck + gate-level test pass on v5
  (run 47723215536 on `v5` at 9cb8030); reproduce passed (47708336149);
  routed 50 MHz with +2.13 ns slack at the slow corner
  (`docs/v5-layout-notes.md`). Plan, decisions and merge log:
  `docs/v5-plan.md`; stage designs: `docs/v5-stage-designs.md`.
- `v5` (local worktree `/Users/jedd/IdeaProjects/pemu-v5`) holds the same
  content as main; hardware work continues there and merges into main.
- History: tag `v4-final` = the v4 chip sign-off; tag `v4-main-final` =
  main's last v4 head (docs/firmware after sign-off; chip RTL identical).
- `v5-elite`: the engine-lite trial (a lighter fourth engine) is in
  progress; not merged.
- `v5-stranger`: the v5 run of the stranger test (9/10 on every required
  judge, sigrok run 47823815239; USB PD a full pass with v5's CRC-32). `v5-e4trial`,
  `v5-pipe`: experiments, not merged.

## Key dates
- Hardware freeze **4 Jan 2027**; submit **15 Jan**; deadline **18 Jan
  2027** AoE. Gate A 22 Dec (see `docs/v5-plan.md`).
- The stranger test ran on 2026-12-07 (`stranger/README.md`, Results).

## To do
- NN recogniser: the final locked run (unseen captures) by **13 Dec**
  (`sw/pemu/nn/ROUND7.md`; shipped weights r6_ft with the L1 vote).
- Fix the lockstep coverage false-fails (`mac_cmd6` and similar coverage
  items that fail although the behaviour is right).
- Split mutation testing so each job finishes under 6 hours.
- Update the lab plan (`docs/bench-plan.md`, `docs/lab-wiring.md`) for v5.
- Demo programs for v5's new units.
- MIDI over USB.
- Stranger test: rerun the passing programs on the RTL and FPGA (rule 8).

## Where results are recorded
- Everything done and how it was checked: `docs/engineering-log.md` (keep it
  updated when results land).
- Independent AI tests (spec only): `sealed/` (README, results/). Rounds 1
  and 1b: 180 tests pass; 95% of hand mutants killed together.
- Neural recogniser: `sw/pemu/nn/ROUND{2..7}.md`. On chip as firmware on the
  shared MAC (r6_ft, L1 vote); coverage .444 / .512 on SEL7.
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
