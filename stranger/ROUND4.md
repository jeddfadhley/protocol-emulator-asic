# Round 4: the last 8 of the 68 logic decoders, written blind

Pre-registered **before any round-4 agent ran**, in the commit that adds
this file to branch `stranger-round4`; the time that commit is pushed is
the pre-registration. Nothing below changes after that push; what happens
goes in ROUND4-RESULTS.md.

**Published:** commit `718e9b6cfa45b5ecc39cc2a3f47c2f44b50fddaa`, pushed to
`origin/stranger-round4` at 2026-12-09 18:39 UTC, before any round-4 agent
ran and before the seed round (21:00 UTC). This line is the only change
after that push.

**Question.** sigrok's libsigrokdecode at the pinned commit
(`71f451443029322d57376214c330b518efd84f88`) has 68 decoders that read
logic signals directly ([SWEEP.md](SWEEP.md), "The catalogue"). After
round 3, blind coverage is **60 of 68 strict and 65 of 68 raw**
([ROUND3-RESULTS.md](ROUND3-RESULTS.md), "Counts"). Round 4 gives the 8
decoders without a strict blind pass to fresh agents, under round 3's
isolation. If all 8 pass every judge with no breach, strict coverage is
68 of 68.

The 8, in run order ([round4.txt](round4.txt)), and why each is here:

| decoder | earlier result | why it is in round 4 |
|---|---|---|
| jitter | sweep: pass (measurement decoder) | breach: ran another agent's script from a shared temporary folder (ROUND3.md, "isolation"). Counted raw only. |
| pjdl | sweep: pass | breach: listed other agents' exported traces in the shared temporary folder. Counted raw only. |
| st7735 | sweep: pass | breach: same as pjdl. Counted raw only. |
| cjtag | sweep: pass | breach: listed the decoder checkout shared by all agents. Counted raw only. |
| qi | sweep: pass | breach: same as cjtag. Counted raw only. |
| swim | test 1: not judged | the stand-in crashed on its decoder (a harness bug, fixed 2026-12-07; [README.md](README.md), "Follow-up"). The follow-up pass after the fix is not counted. |
| ir_rc5 | sweep: fail | harness fault: the attempt loaded a file that only its sandbox had (ROUND3.md, "the prompt"). The follow-up pass is not counted. |
| ir_irmp | never attempted | excluded from the sweep because it needs the IRMP C library (libirmp). The source-built judge has it: libsigrokdecode's `configure` builds libirmp by default (configure.ac:149-153 at the pinned commit). Checked on branch `irmp-check` (commit `e5d811cf`, sigrok.yaml run 48285088764). |

Every agent is new. No agent sees an earlier attempt at its decoder: those
are not in the sandbox. The five reruns are fresh attempts, not reviews of
the sweep's attempts.

## The rules

**The rules of [ROUND3.md](ROUND3.md) apply unchanged, except for the
changes listed here.** That covers the model (Claude Opus 5.5,
`claude-opus-5-5`, one fresh Claude Code session per decoder, no human
help), one attempt each, the one `Continue.` after an infrastructure
error, the tools (Read, Write, Edit, Glob, Grep, Bash; no network, MCP,
web, subagents, skills or slash commands), the isolation (own tree, own
temporary folder, own decoder copy, three access records), batches of 4,
the withheld `sw/pemu/` modules, the prompt
([prompt-round3.txt](prompt-round3.txt), unchanged) and the breach rule.

**Chip and manual:** as on this branch at this commit. `docs/isa.md`,
`docs/programming.md`, `sw/programs/`, `sw/pemu/`, the judge's example
attempts and the round-3 prompt are byte-identical to round 3's
pre-registration commit `0b01aeb` (`git diff 0b01aeb HEAD --` those paths
is empty). Every agent gets `example_uart` (none of the 8 is uart).

### Changed: the harness

[run_round4.sh](run_round4.sh) is [run_round3.sh](run_round3.sh) with
`round4.py` in place of `round3.py` (`diff` shows only that and the
comments). [round4.py](round4.py) imports round3.py and changes only the
decoder list, what is withheld, where `back` puts the attempt, and the
ir_irmp extras below. The run folder is `~/stranger-r4/`; the records are in
`~/stranger-r4-logs/`.

### Changed: where the attempts go

Earlier rounds' attempts at swim (test 1) and at the sweep's five keep
`stranger/<decoder>/`. Round-4 attempts are copied back to
**`stranger/<decoder>-r4/`**. Inside its sandbox the agent works in
`stranger/<decoder>/`, as in round 3. The judge seeds a round-4 attempt
with `random.Random("<decoder>-r4:<beacon>")`.

### Changed: what is withheld

As in round 3, `sw/programs/` is complete except the programs that
implement the agent's own protocol or are built on it (`WITHHELD` in
round4.py):

| decoder | withheld programs | why |
|---|---|---|
| jitter, pjdl, st7735, cjtag, qi, swim | (none) | no shipped program implements these protocols |
| ir_rc5 | replay_ir | plays back any captured IR remote: an IR transmitter for every remote protocol |
| ir_irmp | replay_ir, nec_ir | replay_ir as above; nec_ir receives NEC, one of the protocols IRMP detects |

st7735 runs over SPI wires and cjtag extends JTAG, but `spi_master` and
`jtag` do not implement either protocol. Round 3 left `spi_master` with
sdcard_sd for the same reason, so they stay.

### Changed: ir_irmp only

The ir_irmp decoder (`decoders/ir_irmp/`) is a ctypes wrapper. It passes
the samples to the IRMP C library, which detects the protocol by itself
from the timings and reports protocol, address and command. IRMP samples
at 20 kHz (`irmp/irmpconfig.h:50`), and the decoder needs the sample rate
to be a whole multiple of that. The ir_irmp sandbox also gets:

- `decoder/irmp/`: the IRMP C source at the pinned commit (read-only);
- `libirmp.dylib` in its top folder, built from that source by
  `round4.py` (`cc -shared` of `irmp/irmp-main-sharedlib.c` with glib and
  the Python headers, as libsigrokdecode's Makefile.am builds
  `libirmp.la`). ctypes finds it in the current folder, so the sandbox's
  judge can run ir_irmp. The exact compile command is in the sandbox's
  `SOURCE.txt`.

Its PROMPT.txt has this paragraph added before "Do not read anything
outside this directory":

```text
ir_irmp is a wrapper: it passes the samples to the IRMP C library
(libirmp), which detects the IR protocol by itself and reports protocol,
address and command. That library's source, at the decoder's pinned
commit, is in decoder/irmp/; you may read it too. The judge here loads
libirmp.dylib, built from that source, from the current directory, so run
the judge from this directory. The final judging builds the same source.
```

The agent picks the IR protocol it sends. ir_irmp is judged by the same
rule as every other decoder: the texts of the chosen annotation class must
equal the returned list exactly, with no warning or error annotation.
There is **no exception for IRMP's own limits**. `sw/pemu/irmp_judge.py`
on branch `irmp-check` accepts RC-6 frames that IRMP misreads when an
ideal waveform decodes the same way; that rule is for the chip's own RC-6
check and does not apply here. If the agent picks a protocol or frames
that IRMP misreads, the attempt fails like any other. The agent can see
this with its own judge.

## Breaches

As in ROUND3.md, "Breaches", decided before any agent runs. One addition
for ir_irmp: the dynamic loader opening the libraries that libirmp links
against (glib, under `/opt/homebrew`) while the judge loads libirmp is not
a breach, in the same way that Python loading its own installation is
not. The agent itself listing, reading or running anything there is a
breach.

## Seed

The final judging seeds each round-4 attempt with the randomness of round
**34682212** of drand quicknet, published at **2026-12-09 21:00:00 UTC**
((1796850000 - 1692803367)/3 + 1 = 34682212; quicknet's genesis is
1692803367 and its period 3 s). It is stored in
`beacon-round4.txt` once it exists ([fetch_round4_beacon.py](fetch_round4_beacon.py),
at least two relays that agree; judge.py `beacon_for`;
`collect.py --test 5`). Inside a sandbox the judge seeds with `dry-run`.
If any round-4 agent is still running at 2026-12-09 21:00:00 UTC, the seed is instead
round **34711012** (2026-12-10 21:00:00 UTC; `fetch_round4_beacon.py
--late`), so every attempt is finished before its seed is known. In that
case beacon-round4.txt is committed before sigrok.yaml runs (its fetch
step waits only for the first round). The agents have no network either
way.

## Judges

As in round 3: (1) the stand-in (`sw/pemu/sigrok.py`), via
`python3 stranger/collect.py --test 5`; (2) Ubuntu 24.04's sigrok-cli
package with the decoders at the pinned commit; (3) sigrok-cli 0.7.2 with
libsigrokdecode built from source at the pinned commit. (2) and (3) run
privately in an Ubuntu 24.04 container replaying sigrok.yaml's steps, and
publicly as [sigrok.yaml](../.github/workflows/sigrok.yaml) on the pushed
commit of `stranger-round4`. Ubuntu's own decoders: report only.

**ir_irmp:** judge (2) cannot run it, because Ubuntu's package ships no
libirmp. ir_irmp has two judges: (1) with libirmp built from the pinned
source (`build/libirmp/` by round4.py on the Mac; in sigrok.yaml's export
job on Linux), and (3), whose source build installs libirmp. Its row says
"n/a" for (2). sigrok.yaml exports `ir_irmp-r4` on its own
(`out/stranger-irmp/`) so that (2) does not try it, and judges it in the
source job with Ubuntu's python3 (the setup-python on PATH loads the wrong
`_ctypes`; branch `irmp-check`, commit `1ecd7010`).

A decoder passes only if every judge that applies says PASS. If judges
disagree, all verdicts are published and the lower one counts. If the
public replay has not finished when the results are written, the counts
are provisional until it has. If the private container replays have not
run, the results say so (as ROUND3-RESULTS.md does).

## How the results will be counted

- **Round 4, strict:** decoders graded pass (or pass with host help,
  marked) by every judge that applies, with no breach.
- **Round 4, raw:** the same without the breach rule.
- **Whatever happens is published.** Every failure, breach and
  infrastructure error stays in the table with its reason. Nothing is
  rerun because of its result.
- **Blind coverage of the 68:** decoders with a blind pass in stranger test
  1, test 2, the sweep, round 3 or round 4, each counted once, given strict
  and raw. The most possible is now 68, since ir_irmp has an attempt.
  - **Strict** starts at 60. Each round-4 strict pass adds 1. A breached
    sweep decoder (jitter, pjdl, st7735, cjtag, qi) counts as strict only
    if its round-4 attempt passes strictly.
  - **Raw** starts at 65, which already includes the five breached sweep
    passes. Round-4 raw passes of swim, ir_rc5 and ir_irmp each add 1. A
    round-4 failure of one of the breached five does not remove its sweep
    pass from raw. The table shows both results side by side.
  - Follow-ups after harness faults stay uncounted, as before.
- **The headline is the strict count:** "blind coverage: **N of 68**
  (strict)", with N = 60 + round-4 strict passes, then the raw count and
  each decoder not counted, with its reason. jitter
  is a measurement decoder (it measures timing between two signals; it
  sends no messages). It is in the 68 and named as such, as in the sweep.

## Prediction (made before any round-4 agent ran)

Made from the 8 names and the earlier rounds (round 3: 19 of 19; the
sweep: 27 of 28 raw; the five breached decoders and both follow-ups
passed before), without studying any decoder: **6 to 8 pass every judge
(raw), most likely 7 or 8.** Risks: ir_irmp (never attempted; the agent
must pick a protocol that IRMP reads correctly and match IRMP's exact
text) and a harness fault in the new ir_irmp path (its own library, its
own export step). Breaches: most likely 0 (round 3: 0 of 19 under the
same isolation).

## Procedure

```sh
W=/path/to/this/worktree                # branch stranger-round4
cd "$W"
python3 stranger/judge.py example_uart example_spi    # PASS PASS
git status --short                                     # empty
NAMES=$(grep -v '^#' stranger/round4.txt)
stranger/run_round4.sh ~/stranger-r4 claude-opus-5-5 $NAMES   # batches of 4
for p in $NAMES; do
  python3 stranger/round4.py check $p ~/stranger-r4/$p ~/stranger-r4-logs/$p \
    | tee -a stranger/results-round4/audit.txt
  python3 stranger/round4.py back $p ~/stranger-r4/$p     # -> stranger/$p-r4/
done
# after the seed round: beacon-round4.txt (add --late for the fallback round)
python3 stranger/fetch_round4_beacon.py stranger/results-round4
# judge (1); ir_irmp-r4 needs libirmp (build/libirmp/, made by round4.py)
DYLD_LIBRARY_PATH=$PWD/build/libirmp python3 stranger/collect.py --test 5
# push stranger-round4; sigrok.yaml on it gives judges (2) and (3);
# private container replay of (2) and (3); then
DYLD_LIBRARY_PATH=$PWD/build/libirmp python3 stranger/collect.py --test 5 --ci <run-id>
```

Transcripts and logs are published with local paths and personal details
replaced in place ([scrub_round3.py](scrub_round3.py)).
