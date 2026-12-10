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
