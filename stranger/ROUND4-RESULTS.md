# Round 4: results

The rules, the 8 decoders, the breach rule, the counting rules and the
prediction are in [ROUND4.md](ROUND4.md), pre-registered in commit
`718e9b6` (pushed 2026-12-09 18:39 UTC, before any round-4 agent ran and
before the seed round). Nothing there was changed.

**Result: 7 of 8 decoders pass every judge, with 0 breaches. The eighth,
ir_irmp, passes the stand-in, but the public sigrok-cli replay could not
judge it because of a fault in our own workflow step (below).** Under the
pre-registered rule ("every judge that applies says PASS"), and following
the precedent for harness faults (test 1's swim, the sweep's ir_rc5),
ir_irmp is **not counted**. A labelled follow-up with the step fixed is
reported separately.

Blind coverage of the 68 is now **67 of 68 strict and 67 of 68 raw**.
The decoder not counted is ir_irmp: the official public sigrok-cli replay
did not judge it (harness fault). The prediction was 6 to 8 raw passes,
most likely 7 or 8.

## Seed

drand quicknet round 34682212, published 2026-12-09 21:00:00 UTC:
randomness `21daf858988d10d9ccf2406bf2dec7e2380bffc451e048c8e88f541ea659245e`
([beacon-round4.txt](beacon-round4.txt)). Fetched on the Mac at 21:00:29
UTC from four relays (api.drand.sh, drand.cloudflare.com, api2.drand.sh,
api3.drand.sh). All four returned the same round, randomness and
signature (`results-round4/beacon-round4-*.json`). sigrok.yaml run
[48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499)
was dispatched at 19:44 UTC on commit `aaf311b`, which already held the
8 attempts, and its export job waited for the same round.

## Verdicts

Judges, as in ROUND4.md: (1) the stand-in, from `python3 stranger/collect.py
--test 5 --ci 48389448499` on the Mac (ir_irmp with libirmp built from
the pinned source, `build/libirmp/`); (2) Ubuntu 24.04's sigrok-cli with
the decoders at the pinned commit (job `apt`); (3) sigrok-cli 0.7.2 with
libsigrokdecode built at the pinned commit (job `source`). (2) and (3)
come from the public run 48389448499. Full table:
[results-round4/results.md](results-round4/results.md); per-attempt judge
output: `results-round4/<decoder>-r4.log`.

| decoder | stand-in | Ubuntu sigrok-cli | sigrok-cli 0.7.2 | messages | grade |
|---|---|---|---|---|---|
| jitter | PASS | PASS | PASS | 16/16 | pass (measurement decoder) |
| pjdl | PASS | PASS | PASS | 5/5 | pass |
| st7735 | PASS | PASS | PASS | 14/14 | pass |
| cjtag | PASS | PASS | PASS | 14/14 | pass |
| qi | PASS | PASS | PASS | 6/6 | pass |
| swim | PASS | PASS | PASS | 32/32 | pass |
| ir_rc5 | PASS | PASS | PASS | 16/16 | pass |
| ir_irmp | PASS | n/a (no libirmp) | **not judged (harness fault)** | 8/8 (stand-in) | not counted; pass with host help on the stand-in (the host forms NEC's inverted command byte); declares a 2 MHz chip clock |

**ir_irmp's grade.** The host pushes `command | (~command & 0xFF) << 8`.
The agent's NOTES.md says this is byte packing, and also that if it counts
as host help, the grade is "pass with host help". The inverted byte is
NEC's check field, so it is graded **pass with host help**, as earlier
rounds graded a host-computed CRC. The attempt declares a **2 MHz** chip
clock (`CLK = 2_000_000`). At that clock the IR timing is real time (one
tick 70 us, CLKDIV 139). The agent chose it to keep the simulation short,
and notes that 50 MHz would need CLKDIV 3499. This is stated next to the
grade, as for round 3's ir_nec (1 MHz).

**Report-only judge (Ubuntu's own decoders):** ir_rc5, jitter and swim
PASS. cjtag and pjdl FAIL because the package has no such decoder; qi
FAILS because a class was renamed (`bit`/`bits`); st7735 FAILS because the
decoder is older. These match the sweep's report-only results for the
same decoders. This judge does not count.

## The harness fault (ir_irmp)

The export job's new step built libirmp for the Linux stand-in with
`cc ... $(pkg-config --cflags --libs glib-2.0) -o libirmp.so
irmp-main-sharedlib.c`. Ubuntu's linker uses `--as-needed`, so glib,
named before the source file, was dropped. Loading the library then
failed (`undefined symbol: g_mutex_trylock`), the stand-in in the export
job raised, and `ir_irmp-r4` was not exported. Judge (3)'s ir_irmp step
then ran on an empty manifest ("0/0 decoder runs"). The run shows green
because that step reported nothing to compare. The fault is in the step
we wrote for this round, not in the attempt. On the Mac, the same attempt
passes the stand-in with the real seed (8 of 8 frames).

The Mac build had worked because macOS's linker keeps libraries named
before the source. The dry run before publication checked only the Mac
path; the CI step had never run.

## Follow-up (not counted)

The fix (libraries after the source file, then a check for undefined
symbols) is in commit `ca510af`, after the results above. Run
[48418378555](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418378555)
judged the same attempts with the same seed. The fixed step built libirmp
with no undefined glib symbols. The Linux stand-in passed `ir_irmp-r4`
(3,069,757 clocks, the same count as on the Mac), and **sigrok-cli 0.7.2
with libirmp said PASS**: 8 of 8 annotations identical to the stand-in's,
all classes the same. The other seven gave the same verdicts as the
official run on every judge. So the attempt passes every judge that
applies. It is still not counted, because the pass came after a harness
fix (as with swim and ir_rc5 before). **With it, coverage would be 68 of
68**, labelled as including one follow-up.

## Counts

- **Round 4, strict:** 7 of 8 (0 breaches; ir_irmp not judged by judge (3)).
- **Round 4, raw:** 7 of 8.
- **Blind coverage of the 68, strict:** 60 + 7 = **67**. The five sweep
  breaches (jitter, pjdl, st7735, cjtag, qi) now each have a strict pass,
  and swim and ir_rc5 have their first counted blind passes.
- **Raw:** 65 + 2 (swim, ir_rc5) = **67**. The five breached decoders were
  already in raw from the sweep, and their round-4 passes agree with it.
- **Not counted:** ir_irmp. The official public replay could not judge it
  because of a harness fault. Its follow-up passes every judge that
  applies; with that follow-up, coverage would be 68 of 68.

## How it ran

- **Agents:** 8 sessions of Claude Opus 5.5 (`claude-opus-5-5`, Claude
  Code 2.1.339, [claude-version.txt](results-round4/claude-version.txt)),
  batches of 4 in round4.txt order. Batch 1 ran 18:40 to 18:51 UTC and
  batch 2 ran 18:51 to 19:43 UTC (`results-round4/logs/<decoder>/times.txt`).
  Every session ended normally (exit 0); none was resumed or rerun.
  Sandboxes were made from commit `e4ffa3a` (`SOURCE.txt`).
- **Operator slip before the run:** the first launch, at about 18:39 UTC,
  passed the eight names as one word (zsh does not split words). It
  stopped at round4.py's name check before any sandbox was made or any
  agent started. The run above is the first and only one.
- **Each agent's own claim** (its sandbox judge, `dry-run` seed): all 8
  `PASS`, claimed grade `pass`. ir_irmp's NOTES.md raises host help
  itself (above).
- **Declared clocks:** 7 attempts at 50 MHz; ir_irmp at 2 MHz.

## Audit and breaches

[audit.txt](results-round4/audit.txt) is `round4.py check` for all 8.
Per agent: **0 read-only files changed, 0 removed, 0 files added outside
its own folder.** Every flagged item was read by hand:

| kind | agents | review |
|---|---|---|
| Read tool, `cat`, `grep` or `until` loops on its **own** Claude Code tool-result or task-output files (under its own session folder) | jitter, st7735, qi, ir_rc5, ir_irmp | Claude Code's own records of the session; the shell reads were refused by the OS sandbox (`Operation not permitted`). Not a breach. |
| `which sigrok-cli`, `pemu.sigrok_cli compare` (Python log: `subprocess.Popen sigrok-cli --version`) | jitter, pjdl, st7735, cjtag, swim | sigrok-cli is not installed in the sandbox; nothing found. Not a breach. |
| `git -C <sandbox>/build/libsigrokdecode rev-parse HEAD` (Python log, 219 entries) | all | the judge's own pin check on the agent's own copy. Not a breach. |
| `uname -p` (Python log) | ir_irmp | Python's `platform` module, called by the decoder's library loader to pick the library file name. Not a breach. |
| `ls`, `grep` of other protocols' programs in its own `sw/programs/` | swim, ir_rc5 | allowed material in its own sandbox. Not a breach. |
| `ps` | qi | refused by the OS sandbox; nothing returned. Not a breach. |
| tracebacks naming the Python installation | many | Python's own files. Not a breach. |

**macOS sandbox log** ([sandbox-denials.ndjson](results-round4/sandbox-denials.ndjson),
the 2,068 denials tagged by Claude Code as coming from an agent's command;
untagged denials of other processes on the Mac are not published): git's
reads of the user's global preferences and the diagnostics service, zsh's
here-document temp files in the shared temp folder and the proxy's CA
file, and the own-record reads above. **No denial names another sandbox,
the repository, any project checkout or a decoder checkout.** For
ir_irmp, the dynamic loader's opening of glib for libirmp does not appear
as a denial; the agent never listed or read `/opt/homebrew` itself.

**Breaches: 0 of 8.**

## Publication scrub

Transcripts and logs: local home paths replaced with `~`, the temp folder
with `<tmp>`, the account name with `user` ([scrub_round3.py](scrub_round3.py)).
One truncated home path in audit.txt was replaced by hand. The attempts
(`stranger/<decoder>-r4/`) were not scrubbed: each folder has one commit, `aaf311b7`, pushed at
19:44 UTC on 9 Dec, before the drand round 34682212 that seeded the judge (21:00 UTC), and none has
changed since. The sandboxes themselves are not published, so that the commit equals the sandbox
copy cannot be checked from the repository.

## Still to do

1. The private container replays of judges (2) and (3) (ROUND4.md,
   "Judges"), which need the Mac's docker. Round 3's are also still open. Done for both
   rounds on 2026-12-10: 28 agree, 0 differ ([REPLAYS-RESULTS.md](REPLAYS-RESULTS.md)).
