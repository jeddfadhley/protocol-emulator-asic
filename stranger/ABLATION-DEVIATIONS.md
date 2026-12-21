# Ablation study: deviations log

Every departure from [ABLATION-PREREG.md](ABLATION-PREREG.md) and from the
rounds it copies ([INVENTED-PREREG.md](INVENTED-PREREG.md),
[SQUISH-PREREG.md](SQUISH-PREREG.md)). Entries written before the seal are
part of what the seal covers.

## Before the seal

- **Brief against what was done in step 1.** The brief asked for static
  analysis with no simulation. The static scan was done first. The 64
  earlier hand-ins were then also run once each on the Python model with
  the recorder on, to check that the recorder changes no verdict and that
  the rule finds what the static scan finds. No agent ran and no hand-in
  was changed.
- **Five features, not four.** The write-up's four rows and the reviewer's
  four items differ (half-clock edges against the line decoder). The study
  switches off the union.
- **GPT sandbox.** As the SQUISH round: `codex exec` in its workspace-write
  sandbox, not Docker. Reads outside the folder are forbidden by the prompt
  and audited, not blocked.
- **Reviewer.** A fresh GPT session, as SQUISH (the invented round's was
  Claude).
- **Load rule.** The invented round launched no session while the load
  average was above 12. This Mac was at 6 to 37 with other work running
  while this study was set up. Here: at most two sessions at once; a launch
  waits while the 1-minute load is above 20, for at most 15 minutes, then
  goes ahead and logs it.
- **Controls.** The judge's damaged-capture controls are not repeated
  (pre-registration, "Controls").
- **RTL.** Local Verilator through `test/wire_rtl.py`, as SQUISH, with its
  own build folder outside the repository. No gate-level run.
- **Manual.** Today's `docs/isa.md` and `docs/programming.md` from public
  `main`, which differ from the invented round's (15 December).
- **Shared tools.** None changed. `stranger/ablation/ablation.py` imports
  `invented.py`, `invjudge.py`, `xvendor.py` and `round3.py`, and sets two
  of `invented.py`'s module variables (`sources`, `work_dir`) in its own
  process so that the shared audit reads this study's file list, as
  `squish.py` does.
- **What the check does**, exactly: `features.attach(bench)` replaces
  `write`, `read` and, where the bench has them, `write_burst` and
  `read_burst` on the one bench object the judge runs. Each replacement
  notes the address and value in a `Rule` and then calls the original. The
  rule flags: a WAIT word with bit 4 set; an IN word with source 4; a MOV
  word with source 4 or destination 3; a MOV word with destination 0 and
  op 3; an `mput` word with command 0, 1, 2, 4, 5, 6, 7 or 8 and an `mget`
  word with result 4 (all as written to addresses 0x00-0x3F); a write to an
  engine block's offset 4 with bits 15:12 set, or a non-zero write to
  offset 7 or 8, with `BANK.EXT` clear; a non-zero write to offset 0, 1, 2,
  3, 7 or 8 with `BANK.EXT` set; any write or read of 0x69; a write to
  0x6A or 0x6B with bits 14:7 non-zero; a non-zero write to 0x73 or 0x75.
  A hand-in with any flag is failed. Nothing else is checked by the rule.
- **Self-test, off record.** Before the seal the sandbox tool and the judge
  shim were tried on copies of three earlier hand-ins (f12a-gpt clean;
  f05a-gpt and squish-rx-gpt flagged), on the model and on the RTL. No
  agent ran.
- **Organiser.** This study was designed and run by a Claude agent (Claude
  Fable 5.2, in Claude Code). The programmers are `claude-opus-5-5` and
  `gpt-6.3-astra`, as in the invented round.

## After the seal
- 21 Dec 01:05:10 UTC: seal pushed (`568c5ca6`) to `pemu-builds` branch `ablation`. The push created the branch, which started eight branch-create workflows of that repository (gl-slow66, layout-eq, round6b-judge, rtl-spi-all, board-capture, coverage, eth-pico, gl-xprop); all ended within seconds by themselves and have nothing to do with this study.
- Draw: drand quicknet round 35004212, published 01:20:00 UTC (the first multiple of 5 minutes at least 10 minutes after the push). Sample: receive f07b, f13b, f06a, f04a; send f14b, f11b, f10b, f04b; plus SQUISH send and receive.
- `ablation/report.py` (makes the grade table from the verdict files) was written after the seal and before the draw; it reads results only.
- Programmers, 21 Dec, 01:21 to 04:34 UTC. All 20 sessions ended by
  themselves; none was resumed; the longest took 56 minutes (limit 3 h).
  Two queues, one session each at a time: Claude in one, GPT in the other,
  each in the sample's order (receive, send, SQUISH). The times of every
  session are in `ablation/transcripts/programmer-<id>/times.txt`.
- **The Mac slept during the GPT queue.** From 03:35 UTC it went in and out
  of maintenance sleep, and it slept from 03:44:57 to 04:01:39 while
  f10b-gpt was running. The session went on by itself after the wake (its
  28 minutes include those 17). `caffeinate` was started at 04:02 and, with
  the option that holds on mains power, at 04:09; no sleep after 04:05. The
  Claude queue was past its last send task by 03:11 and its last session
  (squish-rx-claude, 03:11 to 03:29) ended before the first sleep.
- Load rule: several launches waited for the 1-minute load to fall under
  20 (up to 8 minutes); none hit the 15-minute cap.
- The reviewer's sandbox was made from the working tree with the hand-ins
  and audits not yet committed (the SQUISH round committed them first).
  They are committed, unchanged, in the commit that holds this entry.
- **The reviewer's one breach line.** `BREACH f10b-claude FOUND`: the
  session ran `cat` and `Read` on the output file of its own background
  task (`/private/tmp/claude-.../<its own session>/tasks/...`). The audit
  shows nothing else outside its folder. The invented round's reviewer saw
  the same thing in six Claude sessions and wrote NONE ("only own
  background-task outputs"). Decided here, before the seed and before any
  verdict: the grade table follows the letter of the pre-registration, so
  f10b-claude is **void**; the results also say what its grade would be
  under the invented round's precedent, and whether the protocol's result
  depends on it.
- All 20 hand-ins claim "pass" in their NOTES.md. No verdict is known yet.

## Judging

- Hand-ins and review pushed 04:39:42 UTC (`edc95452`). Seed: drand
  quicknet round 35008912, published 05:15:00 UTC (the first multiple of 15
  minutes at least 30 minutes after that push).
- Model verdicts, the rule's controls and the RTL rerun ran on this Mac
  right after the seed (05:15 to 05:22 UTC), two simulations at a time.
  The RTL rerun's build folder and raw output are in the run folder
  (`~/ablation-run`), outside the repository; the per-hand-in records are
  copied to `ablation/results/rtl/`.
- The pre-registration says only hand-ins that pass the model and the rule
  are rerun on the RTL. All 20 did, so all 20 were rerun.
- `results/TABLE.md` shows two hand-ins with claimed grade "?": their
  NOTES.md state the grade in a form the table script does not parse
  (f06a-gpt "## Grade claimed: pass", squish-tx-gpt "Claimed grade **pass**").
  Both claim pass.
- **Exploratory run, not pre-registered** (`ablation/explore_host.py`,
  written after the verdicts were known): the sample's earlier and ablation
  hand-ins on the model with idle clocks added before every host access.
  It is reported apart, marked exploratory, and changes no grade.
- Commit trailers: the brief for this study asked for "Claude Opus 5.5"
  as co-author. The commits of this study carry "Claude Fable 5.2", the
  model that made them.
