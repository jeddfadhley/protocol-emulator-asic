# Round 3: results (provisional: judging waits for the seed)

The rules, the 19 decoders, the breach rule and the prediction are in
[ROUND3.md](ROUND3.md), pre-registered in commit `0b01aeb` (pushed
2026-12-09 09:57 UTC, before any round-3 agent ran). Nothing there was
changed.

**Status at this commit:** all 19 agents have run and their attempts,
transcripts and audit are published here. The official verdicts need the
pre-registered seed, drand round 34676212, which is published at
2026-12-09 16:00 UTC. The public judge (sigrok.yaml on this branch) has
been started and waits for that round, then runs all three judges; the
private judges run when the Mac is back. **No official verdict exists
yet.** This file is completed after that.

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
substring matched the word list. The attempts themselves (`stranger/<decoder>/`)
are byte-identical to the sandbox copies.

## Still to do

1. After 16:00 UTC: the public sigrok.yaml run on this branch (started
   unattended; it fetches the seed itself, `stranger/fetch_round3_beacon.py`)
   gives the stand-in, Ubuntu sigrok-cli + pinned decoders, and sigrok-cli
   0.7.2 built at the pin. Then commit `beacon-round3.txt` and the relay
   responses, run `python3 stranger/collect.py --test 4` and the private
   container judges, and fill in the table below.
2. Coverage. If the official verdicts match the agents' own runs, blind
   coverage of the 68 becomes: strict 41 + round-3 passes (test 1: 9,
   test 2: 10, sweep strict: 22), raw 46 + round-3 passes (sweep raw 27).
   With 19 round-3 passes that is 60 strict and 65 raw of 68 (max 67:
   ir_irmp has no blind attempt).
