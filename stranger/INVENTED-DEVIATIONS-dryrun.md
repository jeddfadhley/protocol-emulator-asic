# Invented-protocols round: deviations log, per phase

Written by the driver as events happen (harness faults, resumes, session time
limits, drops are in STATUS.json); entries by hand are marked (by hand).

## P2

No deviation.

## P3

No deviation.

## P4

No deviation.

## P5

No deviation.

## P6

No deviation.

## P7

- 2026-12-15T01:23:26Z draw: 2 entered, 0 held out (of 2 eligible); beacon dry-run

## P8

No deviation.

## P9

No deviation.

## P10

No deviation.

## Notes on the dry run (by hand)

- The dry run is off record. It tested the harness, not the chip.
- P1 ran before this log existed, so P1 has no entry. Its inventor session
  finished with no resume.
- The driver was stopped and restarted three times between P2 and P9 to
  change the harness: the draw (held-out reserve, both vendors per
  protocol), the deviations log and the load limits. Markers made each
  restart resume at the phase it had reached.
- P9 first crashed because this pre-registration did not exist yet, which
  the reviewer's sandbox needs. A half-made reviewer sandbox was removed by
  hand, and the driver now rebuilds one itself.
- The dry-run hand-ins also ran on the RTL locally (Verilator, model in
  lockstep). Both passed. The results are in `results-invented-dryrun/rtl/`.
