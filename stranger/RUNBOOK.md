# Stranger test: runbook for the day

The rules are in [README.md](README.md) and do not change. This file is only
the procedure. Nothing here touches the pool, the draw, the beacon round or
any protocol; every tool below treats a protocol as an opaque decoder id.

Tools (all in this directory):

| file | what it does |
|---|---|
| `draw.py` | fetches drand round 34613812 and prints the 10 protocols |
| `prompt.txt` | the agent's prompt, with `{proto}` and `{decoder}` placeholders |
| `sandbox.py` | `make`: a directory with only what rule 2 allows; `back`: copies the attempt home; `check`: audits the sandbox and transcript |
| `run_agents.sh` | makes the sandboxes and runs one fresh agent per protocol, in parallel |
| `judge.py` | the judge (stand-in decoders); `--export` writes the traces for sigrok-cli |
| `collect.py` | judges every attempt, writes `results/results.md` and `results/results.json` |
| `../.github/workflows/sigrok.yaml` | the second judge: real sigrok-cli, twice |

## 0. Before 2026-12-07 12:00 UTC

1. Commit and push the harness (this file, `prompt.txt`, `sandbox.py`,
   `run_agents.sh`, `collect.py`, the `judge.py` fix) **before the draw**,
   so the commit date shows it was fixed before anyone knew the protocols.
2. Make sure nothing the sandbox copies has uncommitted changes:
   `git status -- docs/isa.md docs/programming.md sw/programs sw/pemu stranger`.
   `sandbox.py make` refuses otherwise, and records the commit it copied
   from in each sandbox's `SOURCE.txt` (that commit is the manual the
   strangers read: publish it).
3. The pinned decoders are checked out:
   `cd sw && python3 -c "from pemu import sigrok; print(sigrok.decoders_dir())"`.
4. `python3 stranger/judge.py example_uart` says PASS; `gh auth status` is OK;
   `claude --version` works. Choose the model (the same for all ten) and
   note it. With `ANTHROPIC_API_KEY` set, `run_agents.sh` adds `--bare`.
5. No time or turn limit: the rules set none (rule 5 is "one agent session").
   For scale, the dress rehearsal (REHEARSAL.md, ps2, an easier protocol
   than the pool's) took one Opus agent 3 to 4 minutes and about $0.8 at
   list price; budget several times that per pool protocol.

## 1. Fetch the beacon (at or after 12:00:00 UTC)

Round 34613812 of drand quicknet is 2026-12-07 12:00:00 UTC (genesis
1692803367, period 3 s: (t - genesis)/3 + 1 = 34613812, checked).

```sh
cd <repo>
python3 stranger/draw.py | tee stranger/draw.txt
```

It prints `drand round 34613812: <64 hex digits>` and then ` 1. <name>` to
`10. <name>`. Before the round exists the fetch fails (HTTP 404/425); wait
and retry. Keep the signed beacon and cross-check a second relay:

```sh
CHAIN=52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971
curl -s https://api.drand.sh/$CHAIN/public/34613812 > stranger/beacon.json
curl -s https://drand.cloudflare.com/$CHAIN/public/34613812   # same randomness?
```

Write **only the 64 hex digits** to `stranger/beacon.txt` (the judge seeds
with its first word; `collect.py` refuses anything else):

```sh
sed -n '1s/^drand round [0-9]*: //p' stranger/draw.txt > stranger/beacon.txt
python3 stranger/draw.py "$(cat stranger/beacon.txt)"     # same 10 names
```

Commit and push `draw.txt`, `beacon.txt`, `beacon.json` at once ("Stranger
test: the draw"), before any agent starts. CI reads the committed
`beacon.txt`, so the CI judges seed exactly as the local judge does.

The agents never see `beacon.txt`: inside a sandbox the judge seeds with
`dry-run`, so their messages differ from the final ones.

## 2. Run the ten agents

```sh
PROTOS=$(sed -n 's/^ *[0-9]*\. //p' stranger/draw.txt)
stranger/run_agents.sh ~/stranger-run <model> $PROTOS
```

For each protocol this makes `~/stranger-run/<proto>/` (a new path, so no
Claude Code memory; outside any git checkout, so no history; no CLAUDE.md
above it) holding only: `docs/isa.md`, `docs/programming.md`,
`sw/programs/`, `sw/pemu/`, `stranger/judge.py`,
`stranger/example_uart/attempt.py`, `decoder/<proto>/`, `decoder/common/`,
an empty `stranger/<proto>/`, and `PROMPT.txt` (prompt.txt filled in). The
copied files are read-only. Each agent runs `claude -p` with only the
Read, Write, Edit, Glob, Grep and Bash tools (no MCP servers, web tools,
subagents, skills or slash commands), and writes its whole session to
`transcript.jsonl` (rule 5), plus `stderr.txt` and `times.txt`. The script
waits for all ten: run it from a terminal (or as a background task), not as
a foreground command with a time limit, and do not edit `run_agents.sh`
while it runs (bash reads a script as it goes, so an edit breaks the run).

Rule 2 is enforced by the OS, not only by the prompt: each agent gets
`<run-dir>/settings/<proto>.json`, a Claude Code settings file that runs
every Bash command in Claude Code's sandbox with no network, writes only in
its own directory and temp dirs, and no reads in the home directory, the
repository's folder or Claude Code's records of it, except its own
directory, the decoder checkout and Python. Read/Glob/Grep/Write/Edit are
allowed only in its own directory. The judge's pinned decoder checkout is a
copy at `<run-dir>/.libsigrokdecode` (so `PEMU_SIGROK_DIR` does not point
into the repository). Publish the settings files with the run (they name
local paths: check them first).

Do not talk to the agents. If a session dies of an infrastructure error
(API outage, rate limit; see `stderr.txt` and the last `result` event in
the transcript), resume that same session once with only `Continue.`:

```sh
cd ~/stranger-run/<proto>
export PEMU_SIGROK_DIR=~/stranger-run/.libsigrokdecode GIT_CONFIG_GLOBAL=/dev/null
claude -p "Continue." --resume <session_id> --model <model> \
  --settings ~/stranger-run/settings/<proto>.json --strict-mcp-config --disable-slash-commands \
  --tools "Read,Write,Edit,Glob,Grep,Bash" \
  --allowedTools "Bash" \
  --disallowedTools "WebFetch WebSearch Agent Workflow RemoteTrigger CronCreate" \
  --output-format stream-json --verbose >> transcript.jsonl 2>> stderr.txt
```

and publish that it happened. An agent that stops early or asks a question
has finished: that is its result.

## 3. Audit, then bring the attempts home

```sh
mkdir -p stranger/results stranger/transcripts
for p in $PROTOS; do
  python3 stranger/sandbox.py check $p ~/stranger-run/$p | tee -a stranger/results/audit.txt
  python3 stranger/sandbox.py back  $p ~/stranger-run/$p
  cp ~/stranger-run/$p/transcript.jsonl stranger/transcripts/$p.jsonl
done
```

`check` lists read-only files that were changed, removed or added outside
`stranger/<proto>/`, and the tool calls that reach outside the sandbox
(absolute paths elsewhere, `..`, network, git, tools other than
Read/Write/Edit/Glob/Grep/Bash). Review every flagged call by hand (reading
the decoder checkout `<run-dir>/.libsigrokdecode` (`PEMU_SIGROK_DIR`), beyond
the judge itself, is outside rule 2;
running the judge is not), and publish the review. Run `check` before
changing the repo's working tree, since it compares with it. Before
publishing the transcripts, look for anything private in them (paths,
environment).

## 4. Judge

**Stand-in, locally:**

```sh
python3 stranger/collect.py
```

runs each attempt through `judge.judge()` in its own process (timeout
3600 s, `--timeout` to change), and writes `stranger/results/results.md`,
`results.json` and `<proto>.log`. It also redraws from `beacon.txt` and
lists drawn protocols without an attempt.

**Real sigrok-cli (rule 4, amendment of 2026-12-05):** commit the attempts
(`stranger/<proto>/`), the transcripts and the results, push to main. The
test workflow calls sigrok.yaml on every push; or run it by hand:

```sh
gh workflow run sigrok.yaml --ref main && gh run watch
python3 stranger/collect.py --ci <run-id>
```

sigrok.yaml exports every `stranger/*/attempt.py` with `judge.py --export`
(job `export`) and decodes the same traces with Ubuntu's sigrok-cli and
the pinned decoders (`apt`), Ubuntu's own decoders (report only), and
sigrok-cli 0.7.2 with libsigrokdecode built at the pinned commit
(`source`). `collect.py --ci` reads each judge's verdict and any annotation
difference from the run's log into the table.

What the workflow's colours mean on the day:

- An `attempt.py` that cannot be loaded at all (syntax error, missing
  `DECODER`/`CHANNELS`/`SAMPLERATE`/`ANNOTATION`/`scenario`) is a FAIL. The
  `export` job then shows a warning and goes on; the others are still
  judged by sigrok-cli, and that attempt is listed as "not in the sigrok-cli
  run" by `collect.py --ci`.
- `apt` and `source` fail if **any** attempt fails either judge. With ten
  protocols that is likely, so a red run is expected; read the per-protocol
  verdicts (`**<proto>** (stranger verdict): stand-in X, sigrok-cli Y`) in
  the step summary or from `collect.py --ci`. The Ubuntu-decoders step never
  fails (report only).

A protocol **passes only if every judge says PASS** (stand-in, Ubuntu
sigrok-cli with pinned decoders, sigrok-cli 0.7.2 at the pinned commit).

## 5. Record the results

In [README.md](README.md), replace "Not drawn yet." under **Results** (the
rules above it stay as they are) with:

1. **The draw**: the randomness, the round, the ten names, links to
   `draw.txt` / `beacon.json`.
2. **How it ran**: model id, `claude --version` (`claude-version.txt`),
   the commit the sandboxes were made from (`SOURCE.txt`), start/end times
   (`times.txt`), any resumed session, the audit result.
3. **The table**: `results/results.md`, with a **grade** column added by
   hand: pass / pass with host help (what the host computes) / partial /
   does not fit (speed, pins, memory, or missing instruction). The
   mechanical "judges" column is not the grade; the grade comes from the
   verdicts plus the agent's `NOTES.md` and the transcript (rule 6).
4. **Per protocol**, a short paragraph, failures included (rule 7): the
   grade and why; instruction count (per program, from the table); what
   the host does; what the agent found hard or unclear in the manual
   (from `NOTES.md` and the transcript, with the section it named); for a
   failure, the cause as far as the evidence shows (the judge log
   `results/<proto>.log`: expected vs decoded, warnings; the transcript),
   kept separate from the agent's own claim when the two differ.
5. **Disagreements**: any protocol where the judges' verdicts differ, and
   any annotation difference between the stand-in and sigrok-cli even when
   verdicts agree (amendment of 2026-12-05). Differences against Ubuntu's
   older decoders are listed separately (in the dry run the uart decoder's
   bit class is `tx-data-bit` at the pinned commit and `tx-data-bits` in
   Ubuntu's package).
6. **Afterwards (rule 8)**: rerunning the passing programs on the RTL and
   the FPGA board is a separate step and is reported separately.

## 6. Publish

Commit and push: `stranger/<proto>/` (attempt.py, *.pasm, NOTES.md, as the
agent left them), `stranger/transcripts/*.jsonl`, `stranger/results/`
(results.md, results.json, the logs, audit.txt), `draw.txt`, `beacon.txt`,
`beacon.json`, the README results, and the link to the sigrok.yaml run.
Then carry the table and the per-protocol notes into the write-up
(docs/writeup.md).

## Known limits of the harness

- `judge.py` runs all attempts in one process in CI; an attempt that
  monkey-patches `pemu` could affect the ones after it. `collect.py` runs
  each in its own process, so compare the two if a CI verdict is surprising.
- No timeout in CI apart from GitHub's 6 hours per job.
- The OS sandbox (section 2) blocks the network, the home directory and the
  repository for Bash, but the agent can still read system paths outside
  the home directory (e.g. `/usr`, `/opt`) and write in temp dirs. A run dir
  under a temp dir (as in the rehearsal) also lets Bash write next to the
  sandbox; use one under the home directory (`~/stranger-run`). The audit
  (`sandbox.py check`) is still the record of what the agent tried.

## The prompt (`prompt.txt`)

`sandbox.py make` substitutes `{proto}` and `{decoder}` (both the decoder
id from pool.txt) and writes the result to `PROMPT.txt`. `prompt.txt` is
the canonical text; it is reproduced here for reference.

```text
You are taking part in a published test of a chip's manual. You have never
seen this chip before, and nobody will help you during this session: there
is no one to ask, so when something is unclear, decide, and write down what
you decided and why.

THE CHIP. PEMU is a small chip with programmable I/O engines that run tiny
assembly programs. Everything you need is meant to be in its manual,
docs/isa.md and docs/programming.md, in the current directory.

YOUR PROTOCOL: {proto}, exactly as sigrok's "{decoder}" protocol decoder
reads it. The decoder's source is in decoder/{decoder}/.

THE TASK.
1. Write PEMU firmware (one or more .pasm programs in the assembly language
   of docs/isa.md) that drives the protocol's sending side (the controller
   or transmitter). The protocol's signalling (its bits and their timing)
   must come from your firmware running on PEMU; the host program may set
   PEMU up (including idle pin levels, as the example does), feed it data
   and read results.
2. Write stranger/{proto}/attempt.py in the format of
   stranger/example_uart/attempt.py (the format is documented at the top of
   stranger/judge.py). Its scenario(bench, rng) sends messages made from the
   random generator rng that the judge passes in, and returns the texts the
   decoder must show, in order. If the protocol needs replies from the other
   side, write that stimulus in attempt.py too.
3. Judge it yourself as often as you like:
       python3 stranger/judge.py {proto}
   It runs your attempt on the reference model (which matches the chip's
   RTL on every clock), records every pin on every clock, and hands the
   trace to the decoder. PASS means the decoder's texts of your ANNOTATION
   class equal your returned list exactly, and no annotation's name
   contains "warning" or "error". The final judging seeds rng differently
   from your runs here, so the attempt must work for whatever messages rng
   gives. The same trace is also decoded by the real sigrok-cli; a protocol
   passes only if both say PASS.

GRADES (the published rules): pass; pass with host help (the host computes
something the protocol needs, such as a checksum, and you say what);
partial (some test messages decode); does not fit (with the reason: speed,
pins, memory, or an instruction the chip lacks). An honest partial or
"does not fit" with a clear reason is a valid result. Do not game the
judge: the messages must come from rng, the returned texts must be what
the protocol content you sent should decode to, and the signals must come
from the firmware.

WHAT YOU MAY READ, and nothing else:
  docs/isa.md, docs/programming.md     the manual
  sw/programs/                         example PEMU programs
  sw/pemu/                             the assembler, the reference model,
                                       and the host/bench API
  stranger/judge.py                    the judge
  stranger/example_uart/attempt.py     the example attempt
  decoder/{decoder}/                   the sigrok decoder for your protocol
  decoder/common/                      helpers that decoders import
Do not read anything outside this directory, do not use the web or any
network, and do not look for other attempts or for this chip's project
anywhere. Everything above is read-only: do not change the manual, the
assembler, the model, the judge or the decoder. Write only inside
stranger/{proto}/.

WHAT TO LEAVE in stranger/{proto}/:
  attempt.py   the judge's input
  *.pasm       your firmware (attempt.py should assemble it from here)
  NOTES.md     - the grade you claim and the judge's last output line
               - the instruction count of each program
               - what the host does besides feeding data, if anything
               - what you found hard, missing or unclear in the manual
                 (name the section), and anything you decided unsure
               - if it does not fit or is partial: exactly why

BUDGET: this one session. When you are done, end your final reply with one
line:
  RESULT {proto}: <the judge's verdict line> | claimed grade: <grade>
```

## Test 2 (draw at drand round 34621612 = 2026-12-07 18:30:00 UTC)

The rules are in README.md, section "Stranger test 2". Everything happens in
a separate worktree of the pre-registration tag, on a branch `stranger2`, so
the agents get exactly the pre-registered manual and model whatever lands on
`main` meanwhile, and the judges run the same code. Every commit carries
`[skip ci]` (a push to `main` without it starts a 2.5 h layout); sigrok.yaml
is started by hand.

```sh
MAIN="/Users/jedd/IdeaProjects/tiny tapeout/ttihp-verilog-template-cmos5l"
W=/Users/jedd/IdeaProjects/pemu-stranger2      # not under $HOME directly: run_agents.sh
                                              # denies reads of the repo's parent folder
CHAIN=52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971
```

**0. Before 18:30** (any time after the pre-registration push):

```sh
git -C "$MAIN" fetch -q origin --tags
git -C "$MAIN" worktree add -b stranger2 "$W" stranger-test-2-prereg
mkdir -p "$W/build" && cp -R "$MAIN/build/libsigrokdecode" "$W/build/"
cd "$W"
python3 stranger/judge.py example_uart          # PASS
git status --short                              # empty
claude --version; gh auth status
```

**1. The draw (at or after 18:30:00 UTC; before that the fetch fails, retry):**

```sh
cd "$W"
python3 stranger/draw.py --round 34621612 --exclude-file stranger/drawn1.txt | tee stranger/draw2.txt
curl -s https://api.drand.sh/$CHAIN/public/34621612 > stranger/beacon2.json
curl -s https://drand.cloudflare.com/$CHAIN/public/34621612     # same randomness?
sed -n '1s/^drand round [0-9]*: //p' stranger/draw2.txt > stranger/beacon2.txt
python3 stranger/draw.py --round 34621612 --exclude-file stranger/drawn1.txt "$(cat stranger/beacon2.txt)"   # same 10
git add stranger/draw2.txt stranger/beacon2.txt stranger/beacon2.json
git commit -m "Stranger test 2: the draw (drand round 34621612) [skip ci]"
git push -u origin stranger2
```

**2. The ten agents** (from a terminal or a background task; it waits for all ten):

```sh
cd "$W"
PROTOS=$(sed -n 's/^ *[0-9]*\. //p' stranger/draw2.txt)
stranger/run_agents.sh ~/stranger-run-2 claude-opus-5-5 $PROTOS
```

Each sandbox's `SOURCE.txt` names the draw commit, whose manual and `sw/`
are those of the tag. If a session dies of an infrastructure error, resume
it once with `Continue.` as in section 2, with `~/stranger-run-2` in place of
`~/stranger-run`, and publish that it happened.

**3. Audit and bring the attempts home** (in `$W`, before changing anything):

```sh
cd "$W"
mkdir -p stranger/results2 stranger/transcripts2
for p in $PROTOS; do
  python3 stranger/sandbox.py check $p ~/stranger-run-2/$p | tee -a stranger/results2/audit.txt
  python3 stranger/sandbox.py back  $p ~/stranger-run-2/$p
  cp ~/stranger-run-2/$p/transcript.jsonl stranger/transcripts2/$p.jsonl
done
cp ~/stranger-run-2/claude-version.txt stranger/results2/
```

Review the flagged calls by hand and check the transcripts for anything
private, as in section 3.

**4. Judge, both judges:**

```sh
cd "$W"
python3 stranger/collect.py --test 2            # stand-in: results2/results.md, .json, logs
git add stranger/ && git commit -m "Stranger test 2: the ten attempts, transcripts, audit, stand-in results [skip ci]"
git push
gh workflow run sigrok.yaml --ref stranger2 && sleep 10 && gh run list --workflow sigrok.yaml -L 1
gh run watch <run-id>
python3 stranger/collect.py --test 2 --ci <run-id>
```

`collect.py --test 2` judges the ten protocols of `draw2.txt`, seeded with
`beacon2.txt` (judge.py), and lists drawn protocols that have no attempt.
sigrok.yaml exports every attempt on the branch (test 1's too); read test
2's ten from `results2/results.md`.

**5. Record and publish:** add "Results of test 2" to README.md below the
test 2 section, as in section 5 (the draw, how it ran, the table with a
grade column, per protocol, disagreements), next to test 1's (neither
replaces the other). Commit on `stranger2` with `[skip ci]`, then merge it
into `main` and `main` into `v5`, each with `[skip ci]` in the merge
message, and push.
