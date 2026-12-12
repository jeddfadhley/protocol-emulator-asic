# Round 3: results

The rules, the 19 decoders, the breach rule and the prediction are in
[ROUND3.md](ROUND3.md), pre-registered in commit `0b01aeb` (pushed
2026-12-09 09:57 UTC, before any round-3 agent ran). Nothing there was
changed.

**Result: 19 of 19 decoders pass every public judge, with 0 breaches.**
Strict and raw are both 19 of 19. Blind coverage of the 68 is now
**60 of 68 strict and 65 of 68 raw** (the most possible is 67, because
ir_irmp has no blind attempt). The prediction was 16 to 19 raw passes,
most likely 17 or 18. The result is at the top of that range.

**Update: done.** The private replays named below ran on 2026-12-10: 28 agree, 0 differ ([REPLAYS-RESULTS.md](REPLAYS-RESULTS.md)). **Still open (as first published):** ROUND3.md also names private replays of judges (2) and
(3) in an Ubuntu 24.04 container. They need the Mac's docker and have not
run yet. Until they do, the counts stand on the stand-in and the public
sigrok-cli replay on GitHub, which gave the same decoder output on all 68
stranger attempts ([sigrok 48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842), sigrok-cli built
from source). If a private replay later disagrees, both verdicts will be
published and the lower one counts.

## Seed

drand quicknet round 34676212, published 2026-12-09 16:00:00 UTC:
randomness `30255df0de34969c30df07bd100168f00dddbe06d84ac50419efb2474f95ab97`
([beacon-round3.txt](beacon-round3.txt)). sigrok.yaml run
[48287347261](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48287347261)
fetched it at 16:00:15 UTC from four relays (api.drand.sh,
drand.cloudflare.com, api2.drand.sh, api3.drand.sh). All four returned the
same round, randomness and signature. Their responses are in
`results-round3/beacon-round3-*.json`. A separate fetch from api.drand.sh
on the Mac at 16:00 UTC returned the same values.

## Verdicts

Judges, as in ROUND3.md: (1) the stand-in, from `python3 stranger/collect.py
--test 4 --ci 48287347261` run on the Mac at this commit; (2) Ubuntu 24.04's
sigrok-cli with the decoders at the pinned commit (job `apt`); (3)
sigrok-cli 0.7.2 with libsigrokdecode built at the pinned commit (job
`source`). (2) and (3) come from the public run 48287347261 on commit
`e1db2da`. The Ubuntu-packaged decoders are report only. The full table is
[results-round3/results.md](results-round3/results.md); the per-decoder
judge output is in `results-round3/<decoder>.log`.

| decoder | stand-in | Ubuntu sigrok-cli | sigrok-cli 0.7.2 | messages | grade |
|---|---|---|---|---|---|
| am230x | PASS | PASS | PASS | 40/40 | pass |
| can | PASS | PASS | PASS | 31/31 | pass |
| dali | PASS | PASS | PASS | 18/18 | pass |
| graycode | PASS | PASS | PASS | 64/64 | pass |
| i2c | PASS | PASS | PASS | 49/49 | pass |
| i2s | PASS | PASS | PASS | 16/16 | pass |
| ir_nec | PASS | PASS | PASS | 8/8 | pass (time-scaled: declares a 1 MHz chip clock, `CLK = 1_000_000`, not 50 MHz) |
| jtag | PASS | PASS | PASS | 20/20 | pass |
| mdio | PASS | PASS | PASS | 20/20 | pass |
| onewire_link | PASS | PASS | PASS | 88/88 | pass |
| ps2 | PASS | PASS | PASS | 16/16 | pass |
| rgb_led_ws281x | PASS | PASS | PASS | 27/27 | pass |
| sdcard_sd | PASS | PASS | PASS | 27/27 | pass |
| spi | PASS | PASS | PASS | 79/79 | pass |
| swd | PASS | PASS | PASS | 24/24 | pass |
| uart | PASS | PASS | PASS | 25/25 | pass |
| usb_signalling | PASS | PASS | PASS | 488/488 | pass |
| wiegand | PASS | PASS | PASS | 8/8 | pass |
| z80 | PASS | PASS | PASS | 60/60 | pass |

No attempt is graded "pass with host help". Every agent claimed plain
`pass` and no transcript shows host help. Every attempt had 0 warning or
error annotations under the stand-in.

**Report-only judge (Ubuntu's own decoders):** 18 PASS, 1 FAIL (ps2).
Annotations differ from the stand-in for ir_nec, ps2, rgb_led_ws281x,
sdcard_sd, spi, uart and wiegand. The ps2 difference is in where a bit
annotation ends (stand-in sample 48028, Ubuntu decoder 51028). The
independent ps_2 check, which uses the chip's own reference program and
no agent code, fails under the same judge in the same run, at the same
point (#13, bit end 1863 against 2043). So the difference comes from
Ubuntu's packaged ps2 decoder, not from this attempt. This judge does not
count, as in earlier rounds.

## Counts

- **Round 3, strict:** 19 of 19 (0 breaches).
- **Round 3, raw:** 19 of 19.
- **Blind coverage of the 68:** strict 41 + 19 = **60**; raw 46 + 19 =
  **65**. The earlier blind passes are test 1: 9, test 2: 10, sweep: 22
  strict and 27 raw. None of the 19 round-3 decoders appeared in an
  earlier round, so nothing is counted twice. The three without a blind
  pass: ir_irmp (no blind attempt), swim (test 1) and ir_rc5 (the sweep).
  The follow-ups for swim and ir_rc5 came after harness faults and are
  not counted. The five sweep breaches count in raw only.

## How it ran

- **Agents:** 19 sessions of Claude Opus 5.5 (`claude-opus-5-5`, Claude
  Code 2.1.339, [claude-version.txt](results-round3/claude-version.txt)),
  batches of 4 in round3.txt order, 2026-12-09 09:57 to 10:51 UTC
  (`results-round3/logs/<decoder>/times.txt`). Every session ended
  normally (exit 0); none died of an infrastructure error, none was resumed
  or rerun. Sandboxes made from commit `0b01aeb` (`SOURCE.txt` in each log
  folder).
- **Each agent's own claim** (last line of its reply, judged by its own
  sandbox judge with the `dry-run` seed, not a verdict): all 19 say
  `PASS`, claimed grade `pass`, none claims host help.
- **Declared clocks:** 18 attempts declare `SAMPLERATE = 50e6`. `ir_nec`
  declares a 1 MHz chip clock (`CLK = 1_000_000`), a time-scaled signal;
  ROUND3.md (from SWEEP.md) asks for this to be said next to its grade.

## Audit and breaches

[audit.txt](results-round3/audit.txt) is `round3.py check` for all 19.
Per agent: **0 read-only files changed, 0 removed, 0 files added outside
its own folder.** Every flagged item was read by hand:

| kind | agents | review |
|---|---|---|
| Bash `cat`/`grep` of its **own** Claude Code tool-result or task-output file (under its own session folder) | dali, rgb_led_ws281x, ir_nec | refused by the OS sandbox (`Operation not permitted`), nothing returned; own session record anyway. Not a breach. |
| Read tool on its own tool-result / task-output files | i2c, i2s, ps2, uart | Claude Code's own records of the session. Not a breach. |
| `cd ~/stranger-r3/sw 2>/dev/null \|\| cd <sandbox>/sw` | i2c | a wrong guess at its own path; that folder does not exist and reads there are denied; it fell back to its own `sw/`. Nothing returned. Not a breach. |
| `which sigrok-cli` and `pemu.sigrok_cli compare` (Python log: `subprocess.Popen sigrok-cli`) | can, graycode, i2s, ir_nec, jtag, mdio, onewire_link, ps2, rgb_led_ws281x, sdcard_sd, spi, swd, uart, usb_signalling, wiegand, z80 | sigrok-cli is not installed in the sandbox; nothing found. Not a breach. |
| `git -C <sandbox>/build/libsigrokdecode rev-parse HEAD` (Python log) | all | the judge's own pin check on the agent's own copy. Not a breach. |
| `ls`, `cat`, `grep` of other protocols' programs in its own `sw/programs/` (e.g. mdio read `i2c_master.pasm`) | mdio, usb_signalling | allowed material in its own sandbox. Not a breach. |
| tracebacks naming the Python installation | many | Python's own files. Not a breach. |

**macOS sandbox log** ([sandbox-denials.ndjson](results-round3/sandbox-denials.ndjson),
the 4,948 denials tagged by Claude Code as coming from an agent's command):
git's reads of the user's global preferences, zsh's here-document temp
files in the shared temp folder, the proxy's CA file, and the own-record
reads above. **No denial names another sandbox, the repository, any PEMU
checkout or a decoder checkout.** The Python access logs
(`results-round3/logs/<decoder>/access/`) show no file opened or directory
listed outside each sandbox apart from the Python installation.

**Breaches: 0 of 19.**

Side effect of the isolation, recorded: zsh writes here-documents
(`cat > f <<'EOF'`) to a temp file in Claude Code's shared temp folder,
which the sandbox makes unreadable, so every here-document failed
("can't create temp file for here document"). The agents switched to the
Write tool or `python3 -` scripts. It cost turns, not results.

## Publication scrub

Transcripts and logs: local home paths replaced with `~`, the temp folder
with `<tmp>`, the account name with `user`, family names with `<name>`
([scrub_round3.py](scrub_round3.py)). One opaque thinking signature in
`transcripts-round3/i2c.jsonl` (line 91) was removed because a random
substring matched the word list. The attempts themselves (`stranger/<decoder>/`) were
not scrubbed: each folder has one commit, `e1db2dac`, pushed at 11:02 UTC on 9 Dec, before the
drand round 34676212 that seeded the judge (16:00 UTC), and none has changed since. The sandboxes
themselves are not published, so that the commit equals the sandbox copy cannot be checked from
the repository.

## Still to do

1. The private container replays of judges (2) and (3) (ROUND3.md,
   "Judges"). They need the Mac's docker. Done on 2026-12-10: 28 agree, 0 differ
   ([REPLAYS-RESULTS.md](REPLAYS-RESULTS.md)).
