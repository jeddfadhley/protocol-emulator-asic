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
