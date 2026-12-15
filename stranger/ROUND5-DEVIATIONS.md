# Round 5: deviations from the pre-registration

Round 5's pre-registration, sealed files and drivers are on branch
`stranger-round5` (seal commit `dfb53c22`, `stranger/ROUND5-PREREG.md`,
`stranger/r5/SHA256SUMS`). Those files are sealed and are not edited. This
file records where the run departed from the registered schedule. No
attempt, hidden test, task sheet, note or selftest was changed.

## 1. Programmer phase paused, 10 Dec 08:45:49 UTC

- **What:** at 2026-12-10T08:45:49Z every Round 5 driver process and its
  children (21 processes) were suspended with SIGSTOP. Nothing was killed or
  restarted. The driver's `pause.log` records the time and the process list:

  ```
  2026-12-10T08:45:49Z PAUSED (SIGSTOP) round5 processes: 16612 16618 3044 3463 75599 75600 75603 75606 75610 75612 75625 75631 75632 78144 80030 80032 80508 80557 82252 82530 82567
  ```

- **Why:** an owner decision, made on 10 Dec at about 01:30 GMT, to free the
  Mac (the machine running the sessions) for other work if Round 5 had not
  finished by 08:45.
- **State at the pause** (driver's `programmers.log`): the programmer phase
  had started at 06:38:50Z on the sealed commit. 20 of 68 programmer sessions
  had finished, all with exit 0. Four were running and were frozen in the
  middle of their sessions: `ir_irmp`, `ir_nec`, `ir_rc5`, `ir_rc6` (started
  08:32:47Z). The other 44 had not started.
- **Resume:** at 20:00 GMT (local time) on 10 Dec, with SIGCONT to the same
  processes (`kill -CONT`, the list in `pause.log`). The four frozen sessions
  continue from where they stopped, and the driver then starts the rest.
- **What it can affect:** the four frozen sessions' wall-clock times include
  the pause of about 11 hours. Whether each of them continues normally after
  the resume will be recorded here, together with the resume time.

## 2. Earlier start (recorded before the pause)

The pre-registration scheduled the examiners for Thu 10 Dec 10:00 UTC and
the programmers from 21:05 at the earliest. On the owner's instruction ("just do round 5
tonight", 2026-12-09T23:27:38Z, recorded in the driver's `GO` file), the
examiners started at 23:27:38Z on 9 Dec. The seal was pushed at 06:38:36Z on
10 Dec (`dfb53c22`), and the programmers started right after it, at
06:38:50Z. As registered, the seal was still pushed before any programmer
session began.

## 3. Status on 14 Dec 2026 (added 14 Dec 2026)

Round 5 has no result. Its hand-ins exist and were pushed before the seed, but
nothing has been judged. These are the facts on record.

- **Resume.** The driver's `pause.log` records the resume at 19:57:27Z on
  10 Dec. A second pause, 20:00:20Z to 20:01:17Z, freed the Mac for one group
  of the Round 6 board run. The sessions then ran on.
- **Frozen sessions.** The driver's `programmers.log` records `ir_rc6`
  exiting with status 0 at 08:45:17Z, 32 s before the pause. So three
  sessions were frozen, not the four listed in section 1: `ir_irmp`, `ir_nec`
  and `ir_rc5`. Each exited with status 0 after the resume, at 19:57:59Z,
  20:07:30Z and 20:09:17Z. Their wall-clock times include about 11 hours of
  pause.
- **Programmer phase.** All 68 programmer sessions exited with status 0. The
  last finished at 01:07:13Z on 11 Dec.
- **Hand-ins.** The 68 hand-ins and the programmer audit were pushed in
  commit `4fa8316d` on branch `stranger-round5`, at 01:07:21Z on 11 Dec.
  That is before the registered seed, drand quicknet round 34729012
  (11 Dec 12:00 UTC).
- **Not done.** The registered hand-in reviewer session, due before the seed,
  did not run. No seed file (`beacon-round5.txt`) was stored. Judges 1 to 4
  did not run. `ROUND5-RESULTS.md` on the branch still holds only the pause
  entry.
- **Counts.** No Round 5 hand-in is counted in any blind total. Round 6 did
  not run Round 5 hand-ins either ([ROUND6-BOARD-RESULTS.md](ROUND6-BOARD-RESULTS.md)).

The reviewer session can no longer run before the seed, because the seed is
now public. If the round is judged later, that will be a recorded deviation
here. As of 14 Dec, no decision to judge or to close the round is recorded.

## 4. Judging started late, 14 Dec 2026 (recorded before the seed file is stored)

The owner decided on 14 Dec 2026 (about 19:10 UTC) to finish Round 5:
"yes start round 5 judging". This section is written and pushed before the
hand-in reviewer session runs and before `beacon-round5.txt` is stored.
Nothing sealed and no hand-in, task sheet, hidden test, judge, prompt or rule
is changed.

- **Delay.** The registered schedule put the hand-in reviewer on Fri 11 Dec
  in the morning, the seed at Fri 11 Dec 12:00 UTC and the judges that
  afternoon. They run from 14 Dec about 19:15 UTC: about 3 days 7 hours
  after the seed was published.
- **Seed.** The registered seed stands: drand quicknet round **34729012**
  (11 Dec 12:00 UTC). The fallback, round 34757812, applies only "if any
  programmer session is still running" at 11 Dec 12:00; the last ended at
  01:07:13Z on 11 Dec, so the fallback does not apply. No other round is
  chosen. The hand-ins were pushed before that round was published
  (`4fa8316d`, 01:07:21Z on 11 Dec) and are unchanged.
- **Review after the seed was public.** The pre-registration says the
  reviewer works "before the seed is known" and that "every hand-in, review
  and audit is committed before the seed is published". The hand-ins and
  audits were; the review cannot be. The reviewer session still runs before
  the organiser fetches the beacon or judges anything: it has no network
  (as every Round 5 session), is not given the beacon or any verdict, and
  its prompt ([prompt-reviewer.txt](round5/prompt-reviewer.txt), unchanged)
  still tells it the seed is not yet known, which was true when the prompt
  was written and is no longer true. The review is committed and pushed
  before `fetch_round5_beacon.py` runs.
- **The three frozen sessions** (`ir_irmp`, `ir_nec`, `ir_rc5`). The
  pre-registration's only rule for a harness fault in a session is "One
  `Continue.` is allowed only after an infrastructure error (API error,
  rate limit, crash: the session has no successful final result)". Each of
  the three ended with a successful final result (`result` event, subtype
  `success`, `is_error` false), and the driver's `continue_round5.sh` found
  no session to continue. So none is resumed or rerun: the three hand-ins
  stand as handed in. Their wall-clock times include about 11 hours of
  pause. ir_nec's notes say one of its own trial runs stopped at its time
  limit; whether the pause caused that is not known, and nothing is
  changed for it.
- **Reviewer harness added after the hand-ins.** `round5.py` and
  `run_round5.sh` had no sandbox for the hand-in reviewer (only for the
  examiner, programmer and task-sheet reviewer). A `reviewer` role is added,
  built like the task-sheet reviewer's, with what the pre-registration's
  "Roles" table and the prompt name and nothing else: the 68 hand-in
  folders `stranger/<decoder>-r5/` without the organiser's `attempt.py`
  shims, the 68 `stranger/r5/<decoder>/TASK.md`, `stranger/results-round5/audit-*.txt`,
  `stranger/ROUND5-PREREG.md` and `stranger/ROUND3.md` (named in the prompt
  for "Breaches"). It runs once, under the same sandbox settings, model and
  tool list as the other Round 5 sessions, with one `Continue.` only after
  an infrastructure error.
- **RTL judge.** `stranger-rtl.yaml` on this branch has no Round 5 set (the
  pre-registration says one is to be added, "like set=blind60, over the
  passes"). It is added on this branch, RTL only, with the lock check
  against `05ab6850`, over the hand-ins that pass judge 1.
- **Controls.** The controls need a change on branch `blind-controls`
  ("Change on blind-controls, before the judging"). This run pushes only
  `stranger-round5`, so the controls are not run with the judging; they
  are listed as not done in ROUND5-RESULTS.md. The pre-registration says
  "No verdict changes because of a control", so the verdicts do not wait
  for them.
- **Transcripts.** Publishing the scrubbed transcripts and the per-session
  cost table is a separate step and is not part of this judging run.

## 5. During the judging, 14 Dec 2026 (after the seed file was stored)

Order of record: deviations pushed `8a8d4380` (19:14:08Z); reviewer session
19:14:14Z-19:20:39Z, exit 0, no `Continue.` needed; review and its audit
pushed `9ede1760` (19:21:04Z); seed file stored and pushed `cb8371cc`
(19:21:15Z): drand quicknet 34729012, randomness
`cd78b987276db0e8951f7c77bb2bf33a47652bcf5c0d63416cf21f46b9b9ec15`, four
relays agree.

- **Judge 1 for ir_irmp, run twice.** The first local run of
  `judge.py ir_irmp-r5` from the repository root gave no verdict: the
  stand-in decoder could not load `libirmp.dylib` (ctypes looks in the
  current folder). That is the organiser's harness, not the hand-in. It
  was run again as `round5.py selftest` runs ir_irmp, from
  `build/libirmp/` with `DYLD_LIBRARY_PATH` set, same seed, unchanged
  hand-in. Both logs are in `results-round5/judge1/` (`ir_irmp.nolib.log`,
  `ir_irmp.log`).
- **sigrok.yaml on this branch did not have round 4's ir_irmp export.**
  The pre-registration says "ir_irmp: source build only, as in round 4".
  Round 4's two steps (export ir_irmp apart with libirmp built from the
  pinned source; compare it with sigrok-cli 0.7.2 + libirmp) were added
  for `ir_irmp-r5`. The first sigrok.yaml run on the seed commit
  (49371491106) was still queued when this was found and was cancelled
  before it started; nothing from it was used.
- **stranger-rtl.yaml set=round5** builds libirmp the same way for the
  ir_irmp job (the stand-in decodes the RTL's trace).
- **Reviewer audit.** `round5.py check reviewer` lists
  `stranger/results-round5/audit-reviewer.txt` as "removed": the organiser
  wrote that file into the repository before the check listed the sources,
  so the check expected it in the sandbox. It was never in the sandbox. The
  "added" file is the review itself. Section 4 says "ir_nec's notes" about
  a trial run that hit its time limit; it is ir_nec's final message in its
  transcript, not its NOTES.md.

## 6. Judge 2 rerun after a harness fault, 15 Dec 2026 (written before the rerun is dispatched)

- **Cancelled run.** sigrok.yaml run
  [49386261810](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49386261810)
  (commit `1e2ef45b`, dispatched 14 Dec 20:33Z) waited in the queue; its
  `export` job started at 22:35:09Z and was cancelled at 04:35:25Z on 15 Dec
  by GitHub's 6-hour cap on a hosted job. The `apt` and `source` jobs were
  skipped. It gave no verdict for any decoder.
- **Cause.** The export job regenerates, in one job, every
  `stranger/*/attempt.py` on the branch (every earlier round's attempts as
  well as Round 5's) and the independent checks at real speed. The 68 Round 5
  hand-ins alone took about 3.0 hours on the Mac in judge 1 (ir_irmp 68
  million clocks, cec, the IR decoders). A harness fault, not a verdict on any
  hand-in.
- **Rerun (coordinator's decision, a labelled rerun after a harness fault).**
  sigrok.yaml gets `set=round5`. The judge is unchanged: the same export and
  compare commands, decoders at the pinned commit, Ubuntu's sigrok-cli package
  (apt) and sigrok-cli 0.7.2 with libsigrokdecode built at the pinned commit
  (source), ir_irmp source build only with libirmp from the pinned source,
  and the independent and stacked real-speed checks. Two things change:
  1. The export runs as 8 jobs. Jobs s0-s5 each export the hand-ins that
     [sigrok-shards.txt](results-round5/sigrok-shards.txt) lists for them:
     the 67 hand-ins other than ir_irmp, balanced by judge 1's wall time.
     Job `irmp` exports ir_irmp-r5. Job `indep` runs the independent and
     stacked checks. The `apt` and `source` jobs take all the exported
     traces and compare each suite. That makes 10 jobs.
  2. Only the 68 `*-r5` hand-ins are exported, not the earlier rounds'
     attempts.

  The `irmp` job fetches the pinned decoder source before it builds
  libirmp. In one job, the export before it had already fetched that
  source.
- **Result of record.** The rerun is judge 2's result of record. Every outcome,
  FAIL included, is published in ROUND5-RESULTS.md. The headline rule is the
  sealed one (judges 1 + 2 + 3 + 4, no host help, no breach).
- **Rerun dispatched** at 04:38:56Z on 15 Dec, after this section was pushed
  (`47a15c70`, 04:38:49Z): sigrok.yaml `set=round5` run
  [49464691117](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49464691117)
  on `47a15c70`.

## 7. Judge 4: three RTL runs crashed in the harness; a labelled rerun (15 Dec 2026, written before it is dispatched)

- **Record stays.** stranger-rtl.yaml `set=round5` run
  [49386267443](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49386267443)
  (commit `1e2ef45b`, finished 08:20:52Z on 15 Dec; src/ and model.py identical
  to `05ab6850`) is judge 4's first run and is published as it is: 63 PASS,
  2 FAIL (spi, wiegand; section 8), 3 with no verdict (ac97, microwire, swd).
- **Harness fault.** For ac97-r5, microwire-r5 and swd-r5 the simulation
  stopped at `test/test_stranger_rtl.py` line 137, in `StrangerBench._pins`
  (`low |= dev.step(wires)`), with
  `TypeError: unsupported operand type(s) for |=: 'int' and 'tuple'`. Their
  peer devices return a `(low, high)` tuple from `step()`. The model's bench
  (`sw/pemu/bench.py`, `ModelBench._cycle`, lines 52-58) and the plain RTL
  bench (`test/rtl_bench.py`, `RtlBench._pins`) accept both shapes and pass
  `dev_high` and `pulldown` to `resolve()`; the stranger harness's own `_pins`
  accepted only an int and passed neither. The hand-ins never ran on the RTL.
- **Fix.** `test/rtl_bench.py` gets `step_gpio()`, the ModelBench rule
  (int: pins pulled low; tuple: pins pulled low, pins driven high), used by
  `RtlBench._pins` (unchanged behaviour) and by `StrangerBench._pins`, which
  now also passes `dev_high` and `pulldown` to `resolve()` as both other
  benches do. Unit test `test/test_step_gpio.py`: int shape, tuple shape,
  mixed, and the same result as ModelBench for one clock. Nothing else in the
  judge changes.
- **Rerun.** stranger-rtl.yaml `set=round5` gets a `list` input; the rerun
  uses [rtl-rerun-list.txt](results-round5/rtl-rerun-list.txt) (ac97-r5,
  microwire-r5, swd-r5 only), RTL only, the same lock check against
  `05ab6850`. Its verdicts are judge 4's result for those three decoders;
  `finalize` reads the first run for the other 65 and the rerun for these
  three. The headline rule is unchanged.
- **Rerun dispatched** at 08:34:43Z on 15 Dec, after this section was pushed
  (`7e9f5733`, 08:34:40Z): stranger-rtl.yaml `set=round5`,
  `list=stranger/results-round5/rtl-rerun-list.txt`, run
  [49498730089](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49498730089)
  on `7e9f5733`.

## 8. Judge 4: why spi and wiegand fail on the RTL (investigation, 15 Dec 2026; no rerun)

Both FAILs in run 49386267443 stand in the results with this explanation.
Neither is a difference between the RTL and the model: the RTL's pins equal
the lockstep model's on every clock in both runs.

- **What the hand-ins do.** Both `setup()`s ask for the reset strap
  (ui_in[7] high during reset, isa.md section 1), so that pins 8-14 (CS#;
  Wiegand's D0/D1) are high from the first clock. They do it only through the
  model bench's internals: `if bench.core ... and bench.cycles == 0:
  core.reset(strap=1)` (spi-r5/handin.py:30-32, wiegand-r5/handin.py:33-38;
  their comments say "elsewhere the bench's own reset applies").
- **(a) Reset and strap levels differ between the judges' benches.** Judge 1's
  ModelBench has `core`, so the hand-ins reset it with the strap high before
  clock 0. The RTL harness's `StrangerBench` has no `core`; it resets the RTL
  with `start_clock()`'s default strap 0 and its lockstep model with strap 0
  too, so the hand-ins' strap request never happens on judge 4. (The RTL
  honours the strap: test/test.py `test_reset_strap`. The stranger harness
  never sets it.)
- **Reproduced on the model.** Judge 1 rerun locally with the model's
  `Core.reset` forced to strap 0 (diagnostic only, not a verdict):
  - spi-r5: FAIL, decoded `['', '80 01 7F FE', ...]`. That is 13 texts
    against 12: one empty transaction at the start, where CS# goes from low
    (reset level) to high. **(c)** The RTL run decodes 13 texts too. So it is
    a start-of-trace difference: CS# starts low without the strap. The
    capture window is not the cause.
  - wiegand-r5: FAIL, the same limit error at clock 0, "pulse width 0.02 us
    ... pulse interval 0.00 us". **(b)** It is a reset artefact before the
    program starts. D0/D1 start low and go high at setup's first `PIN_SET`
    write. That write takes 1 clock on the model and about 195 clocks
    (3.90 us) over the RTL's SPI host port, which gives the RTL's 3.90 us
    pulse.
- **Status.** The cause is the harness: the two judges' benches give the
  hand-in different reset strap levels. It is not a chip or model difference.
  The rerun was not done here. Honouring the strap on the RTL needs a new
  harness feature: a strapped reset requested from `setup()`, with the
  lockstep model reset the same way. It is not a one-line fix. It is left
  for a decision.

## 9. Judge 2 rerun: the result of record; one failing step outside Round 5 (15 Dec 2026)

- **Run.** sigrok.yaml `set=round5` run
  [49464691117](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49464691117)
  (commit `47a15c70`): the 8 export jobs and `apt` succeeded. `source`
  ended "failure".
- **Every Round 5 hand-in has its judge 2 verdicts.** From the run's verdict
  files (`sigrok-apt-judging/stranger-s*.txt`,
  `sigrok-source-judging/stranger-s*.txt` and `stranger-irmp.txt`, copied
  to [judge2-4/](results-round5/judge2-4/)):
  - the 67 hand-ins other than ir_irmp are PASS on apt (Ubuntu's sigrok-cli
    with the pinned decoders) and PASS on source (sigrok-cli 0.7.2 with
    libsigrokdecode built at the pinned commit);
  - ir_irmp-r5 is PASS on source, its only judge;
  - in every suite, every decoder run is identical between the stand-in and
    sigrok-cli.

  The `source` job ran these comparisons before the step that failed.
- **The failing step is outside Round 5.** The step is "ir_irmp (the IRMP C
  library) on the IR traces" (`sw/pemu/irmp_judge.py`). It judges the IRMP
  library on traces from the earlier tests' attempts: `stranger/ir_rc6/` and
  `stranger/ir_sirc/` (the chip sends) in `out/stranger/`. `set=round5`
  exports only the `*-r5` hand-ins, as section 6 says, so those rows read
  "FAIL: not exported". That is a harness fault in a check that is not part
  of Round 5. It does not touch any Round 5 verdict. Nothing is rerun.
