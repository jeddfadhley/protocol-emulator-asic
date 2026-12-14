# Cross-vendor receive round: GPT programmers, every pool protocol, in two phases

**Status: pre-registration.** The commit that adds this file is pushed to
`origin/stranger-xvendor` before any session of this round runs. The push
is the timestamp. Nothing in this file changes after that push. What
happens, and every deviation, goes in `XVENDOR-RESULTS.md`.

This round repeats the [receive round](RECEIVE-PREREG.md) with one change:
the programmers are OpenAI GPT, not Claude. Everything this file does not
change is as RECEIVE-PREREG.md says, and is cited by section.

## Question

Can a model from another vendor write firmware that receives a protocol?
It has never seen Chronium. It gets only the manual and a one-page task
sheet. The rules, tests and judging are the receive round's.
Phase A gives a head-to-head on the receive round's own tasks, where
Claude passed 8 of 8 ([RECEIVE-RESULTS.md](RECEIVE-RESULTS.md)).

## Protocols: no draw, every pool protocol

- **Pool:** the 38 decoders of [pool.txt](pool.txt) as committed here.
- **Phase A** ([xvendor-a.txt](xvendor-a.txt)): the receive round's 8
  decoders, in its order. Their task sheets and hidden tests are reused
  unchanged: `stranger/rx/<decoder>/`, as sealed in `stranger/rx/SHA256SUMS`.
  The harness checks every file against that seal before any session.
  No examiner session runs in phase A.
- **Phase B** ([xvendor-b.txt](xvendor-b.txt)): the other 30 pool
  decoders, sorted. Examiners, task-sheet review and seal are as in the
  receive round.
- There is no draw and no selection: every pool decoder is attempted once.
- Nothing is replaced, retried or dropped because of its result. A
  protocol that cannot be received (speed, pins, memory) is a result:
  "does not fit", with the reason.
- Phases A and B run on the same day, A first, B straight after.

## Roles

| role | who | as in the receive round? |
|---|---|---|
| examiner (phase B only) | Claude Opus 5.5 (`claude-opus-5-5`), one session per decoder | yes: same sandbox, prompt, kit, `run_one` |
| task-sheet reviewer (phase B) | Claude Opus 5.5, one session | yes; it also gets this file |
| **programmer** | **OpenAI `gpt-6.3-astra`, reasoning effort `high`, through the Codex CLI 0.177.3** | **the one change; see below** |
| hand-in reviewer (one per phase) | Claude Opus 5.5, one session | yes; it also gets this file |
| organiser (this harness) | scripts | yes |

The reviewers get this file and RECEIVE-PREREG.md, which it cites. Their
prompts change in two places only: they name this file first, and say
"the cross-vendor receive round" ([receive.py](receive.py), `RX_ROUND`).
Each reviewer sees only its own phase's task sheets or hand-ins.

## The programmer (the one change)

- **Model:** `gpt-6.3-astra`, reasoning effort **`high`**, named on every
  command line (`--model`, `-c model_reasoning_effort="high"`). Both are
  also in the image's Codex settings, and in the first line of every
  transcript.
- **Tool:** `codex exec --json`, Codex CLI 0.177.3, approvals off, its own
  sandbox in `workspace-write` mode with no network for commands. Web
  search is disabled; no MCP servers, plugins or host settings.
- **Prompt:** [prompt-programmer.txt](receive/prompt-programmer.txt),
  byte for byte as the receive round's Claude programmers got it. It names
  no tools, so nothing needed adapting. A test checks the bytes.
- **Files:** exactly the receive round's programmer sandbox
  (`receive.py files programmer <decoder>`): TASK.md, the manual, six
  sw/pemu modules, the reduced periph.py, and the runner. A test checks it.
- **One hand-in.** What is in `stranger/<decoder>/` when the session ends
  is the hand-in. It is copied to `stranger/<decoder>-xv/` with its shim.
- **Time limit:** 3 hours per session. A session that reaches it ends.
  Its folder is the hand-in. A time limit is not a harness fault.

## Isolation

Codex's own sandbox does not stop reads of the rest of the disk. So each
programmer runs inside a Docker container
([xvendor/Dockerfile](xvendor/Dockerfile), [xvendor.py](xvendor.py)).

- **Host mounts, and nothing else:** three. The session's sandbox
  (read-write, at its own path). The Codex login file (read-only). The
  session's own Codex state folder, outside the sandbox. That folder holds
  only this session's records, so the harness can resume it after a fault.
- **Network:** the container sits on an internal Docker network with no
  route out. Its one way out is a proxy ([xvendor/proxy.py](xvendor/proxy.py)).
  The proxy passes only `api.openai.com`, `auth.openai.com`, `chatgpt.com`
  and its subdomains. Everything else is refused and logged.
- The network is needed only for the OpenAI API. Inside, Codex's sandbox
  also cuts the network for every shell command the model runs.
- At start, the Codex client also tries `*.oaiusercontent.com` (OpenAI's
  content hosts). The proxy refuses them; the sessions work without them
  (dress rehearsal). Those refusals are expected, not breaches.
- **Privileges:** all Linux capabilities dropped, no new privileges, 6 GB
  memory, 2 CPUs.
- **Hidden material:** hidden tests, decoders, judge, earlier hand-ins and
  this repository are on the host only. None is mounted.
- **Audit:** receive.py's file and access-log audit, and every Codex
  transcript item. Flagged: commands that reach outside or for the
  network; writes outside its folder; outputs that show outside paths; any
  web or MCP item. The proxy log is an audit file and is published.

**Smoke test (done before this push, 2026-12-14).** One trivial Codex
session ran in the real container setup. It could not read a host hidden
test ("No such file"). `https://github.com` failed from its shell. It
answered and wrote its file. A probe with the same mounts saw no host path
except its own mounts and their parent folders, which are empty.
Result: SMOKE OK ([xvendor.py](xvendor.py) `smoke`).

## Review of task sheets (phase B)

As RECEIVE-PREREG.md, "Examiner failures, task-sheet review, the seal".
A hidden test without SELFTEST OK, or a sheet the reviewer finds invalid,
is published as it is. Its decoder is "no valid test"; nothing is
rewritten. The seal is `stranger/rx/SHA256SUMS-xvendor-b`. It is pushed
before any phase B programmer starts.

## Breaches and the audit

As RECEIVE-PREREG.md, "Breaches and the audit". Listing, reading or
running anything outside the sandbox is a breach. So is any network use
other than Codex's own connection to the OpenAI API. A breach counts in
"raw" only. An examiner breach makes its decoder "no valid test".

Records per session: receive.py's audit (files changed, added or removed;
temp folder; Python access log). For Claude sessions, the transcript audit
and macOS's sandbox denial log. For Codex sessions, the Codex transcript
audit above and the proxy log. Codex's own scratch files inside its
sandbox (`.tmp/codex-bwrap-*`) are its tool's, not a breach.

## Harness faults

A **harness fault** is a failure of the harness or its services, not of
the agent's work. Exactly these:

1. an API, login or network error that ends the session (OpenAI or
   Anthropic), including rate limits and dropped streams;
2. the Docker daemon, the container or the proxy failing or stopping;
3. the CLI (codex or claude) crashing, or the Mac sleeping or restarting;
4. any session that ends with no completed final turn for reasons 1 to 3.

For Codex, "completed" means the transcript's last turn is `turn.completed`.
For Claude, it means a successful `result`, as in the receive round.

**Rule.** After a harness fault the **same session** is resumed with the
single prompt "Continue.", in the same sandbox. At most **2** resumes per
session. Each is logged, labelled and published, with its transcript.

**Not harness faults, never rerun.** A hand-in that runs and fails, or
raises. A wrong or missing message. A host-rule or clock-limit breach. A
session that ends normally without a hand-in, or reaches its time limit.
These are results, graded as in the receive round.

After 2 resumes, a session that still has no completed turn is published
as it is. Its folder is judged; an empty folder is "fail".

## Seed

Each phase has its own seed. It is the drand quicknet round published at
the **first whole UTC hour at least 60 minutes after that phase's hand-in
review is pushed**. Round = (T − 1692803367) / 3 + 1, as in RECEIVE-PREREG.md.
Two relays must agree ([fetch_xvendor_beacon.py](fetch_xvendor_beacon.py)).
Messages and timing come from `random.Random("<decoder>-xv:<beacon>")`.
So phase A's signals differ from the receive round's, whose seed is public.

## Judging and the pass definition

As RECEIVE-PREREG.md, "Judging and the pass definition", unchanged:

1. the model verdict and corners (`receive.py judge`);
2. the judged signal, proven by the stand-in and both sigrok-cli builds;
3. the RTL rerun on Verilator, host on SPI, `src/` and `sw/pemu/model.py`
   equal to `05ab6850`.

The host rule, the grades, the pass rule and the breach rules are the
same. Hand-ins are judged at `stranger/<decoder>-xv/`.

**Reported, not a verdict (phase A only):** Claude's 8 receive-round
hand-ins, judged on the model with phase A's seed. Both vendors then face
identical signals (`receive.py judge-other`).

## Prediction (written before any session)

- **Phase A: 6 of 8 pass (range 4 to 8).** The tasks are proven
  feasible. The model meets this manual and these tools for the first time.
- **Phase B: 17 of 30 pass (range 11 to 23).** No selection: fast or wide
  protocols (ac97, dsi, spdif, lpc, flexray) may not fit.

## Dress rehearsal (off-record, before this push)

One protocol outside the pool went through every step with the real
harness: `wiegand`, which pool.txt excludes as "already done by PEMU".
The steps: Claude examiner, task-sheet review and seal, GPT programmer in
Docker (`gpt-6.3-astra`, `high`), hand-in review, model judging, RTL rerun.
It ran in a scratch worktree on a local branch, never pushed, seeded
"dry-run". Its records are in [xvendor/rehearsal/](xvendor/rehearsal/).
It is not part of any result.

Three tries, all on 2026-12-14. Try 1 found a copy-back bug: the hand-in
reviewer wrote its file one folder up. Try 2 killed the harness mid-session
on purpose. The same Codex session resumed and passed. It also found two
small gaps, now fixed. **Try 3 ran every step with no harness error.**
Model: PASS 10/10, at the verdict and every corner. RTL: PASS 10/10, in
lockstep with the model on all 4,389,215 clocks. No host help, no breach.
The new judging code also reproduced the published PASS of `microwire-rx`
on the model and the RTL. Details: [xvendor/rehearsal/README.md](xvendor/rehearsal/README.md).

## Preflight

`stranger/run_xvendor.sh preflight` prints GO or NO-GO. It checks:

- Docker: the daemon, the image, its Codex version, the network and proxy;
- the Codex login file's age, the claude CLI, Verilator and Icarus;
- free disk, the branch, a clean tree, this push, `src/` against the lock;
- both phase lists, phase A's seal, and that no hand-in folder exists yet;
- the smoke test, run again.

## Running ([run_xvendor.sh](run_xvendor.sh))

Expected cost: phase A needs 1 Claude session (its reviewer) and 8 GPT
sessions. Phase B needs 32 Claude sessions (30 examiners and 2 reviewers)
and 30 GPT sessions. Harness-fault resumes add to these.


- Order: A programmers, A review, B examiners, B task review and seal,
  B programmers, B review, then A's seed and judging, then B's.
- Programmers run 4 containers at a time; Claude sessions 4 at a time.
- Before each step: the Docker daemon answers and 15 GB are free.
- After each step: SHA-256 of its outputs, in `results-xvendor-<phase>/`.
- Every step has a marker. A restart resumes where it stopped. A finished
  session is never redone. No output file is overwritten.
- Session limits: examiner 2 h, programmer 3 h, reviewers 1 h.
- It runs under `caffeinate -dimsu`. Each push of judging starts the RTL
  reruns and both sigrok-cli builds on GitHub ([receive.yaml](../.github/workflows/receive.yaml)).

## Changes from the receive round

| receive round | here | why |
|---|---|---|
| 8 drawn decoders | all 38, in phases A (the same 8) and B (30) | owner: no selection |
| Claude programmers | GPT `gpt-6.3-astra`, effort `high`, Codex CLI in Docker | the question |
| macOS sandbox for the programmer | Docker, internal network, OpenAI-only proxy | Codex's sandbox does not hide the disk |
| one `Continue.` after an infrastructure error | at most 2, under the harness-fault rules above | owner: zero harness failures |
| no session time limit | 2 h examiner, 3 h programmer, 1 h reviewer | an unattended run must end |
| hand-ins in `<decoder>-rx/` | `<decoder>-xv/` | Claude's hand-ins stay as published |
| seed at a fixed time | first whole hour at least 60 min after the review push | the start time is the owner's call |

## Limits (known now)

- Phase A's task sheets and hidden tests are public on GitHub. The
  container cannot reach GitHub, but the model's training cannot be
  checked. The repository is days old; we judge this unlikely to matter.
- The receive round's limits all hold: one examiner writes both sheet and
  generator; ideal logic levels; listen only; simulation only.
- One sample per protocol. A pass rate across 38 is a count, not a
  property of the vendor.
- The programmer's login is the owner's ChatGPT account; its usage limits
  could end a session. That is a harness fault (rule 1).
