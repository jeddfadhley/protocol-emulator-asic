# Independent task-writer round: deviations log

Every departure from [INDEP-PREREG.md](INDEP-PREREG.md) and from the rounds
it copies ([INVENTED-PREREG.md](INVENTED-PREREG.md), [SQUISH-PREREG.md](SQUISH-PREREG.md)),
per step. Entries written before a seal are part of what that seal covers.

## Why the round exists

A mock judge's review (21 Dec, item 1) asked for a round where neither the
tasks nor the judges are Claude's. The owner approved it the same day, GPT
use included.

## Design choices that differ from the invented round (before the first seal)

- Roles moved to the other vendor: GPT plans, writes the protocols and the
  hidden tests, writes the second decoders, reviews novelty and host help.
  Claude programs. No GPT programmer arm.
- No families file. A GPT planner session writes ten concepts and chooses
  each one's direction (five send, five receive); the invented round drew
  the directions from a beacon and gave the inventors organiser-written
  families.
- No draw and no reserve: every eligible protocol enters.
- A GPT-written judge (`inv-indep/judge/gptjudge.py`) gives the verdict from
  a record of the run. In the invented round the organiser's `invjudge.py`
  compared the decoders' output with the messages and applied the host
  limits. That rule is still computed (`glue_verdict`) and shown beside the
  GPT verdict.
- The bench glue is new (`indep/indepjudge.py`, 21 Dec): `invjudge.scenario`
  with the comparison taken out and the record put in. `txcommon.py`,
  `rxcommon.py` and `invcommon.py` are the invented round's files, unchanged.
- GPT sessions run as in the SQUISH round: `codex exec` in its macOS
  workspace-write sandbox, not the invented round's Docker container. Reads
  outside the folder are forbidden by the prompt and audited, not blocked.
- The RTL rerun runs on this Mac under Verilator, one at a time, not on
  GitHub: both home runners were busy with other jobs.
- The novelty reviewer also gets the earlier invented specs (30 entered,
  SQUISH, the kit's practice protocol) to compare with.

## S0: the judge, before the first seal

- 21 Dec 12:02:58-12:09:05 UTC: the judge-writer (Codex 0.177.3,
  gpt-6.3-astra, high) wrote `gptjudge.py`, its notes and its own tests in
  one session, 13 shell commands, no resume
  ([audit](inv-indep/results/audit-judgewriter-judge.txt)). The audit lists
  the two practice records as "changed": the driver writes the sandbox's own
  path into them when it makes the sandbox. Nothing else is flagged; the
  nine `os.listdir` entries are Python's own site-packages.
- Judge check: JUDGE OK on the first run, 44 of 44 cases
  ([judgecheck.txt](inv-indep/judge/judgecheck.txt)); no resume, no change
  to the file.
- The GPT judge is stricter than the invented round's rule in places it
  chose itself (its [NOTES.md](inv-indep/judge/NOTES.md)): it wants 8 to 16
  messages, a send capture of at least 100,000 clocks inside the run, the
  send calls named in order, and exact JSON types (`true` is not 1). The
  glue rule has none of these. They are left as the judge wrote them.
- Because of the judge's 100,000-clock rule, the controls that hand it a
  bare signal as a send capture (broken senders, the reference signal) add
  100,000 clocks at the signal's last value (`indep.py`, `as_capture`).
  Changed before the seal and before any protocol existed.

## S1: the plan

- 21 Dec 12:13:13-12:20:47 UTC: the planner wrote `PLAN.txt` and its notes
  in one session, 10 commands, no resume, nothing flagged
  ([audit](inv-indep/results/audit-planner-plan.txt)). The script read ten
  lines, five send and five receive, as asked. `inv-indep/plan/PLAN.txt` is
  the planner's file, unchanged.
- Harness dry run after the first seal, off the record: while the writers
  ran, the kit's two practice hand-ins (`invented/example`) went through
  the RTL path (`test/wire_rtl.py`, Verilator, the GPT judge on the RTL
  run's record): both PASS, in lockstep (53,368 and 148,359 clocks). No
  harness file changed.

## S2: the writers

- 21 Dec 12:21-12:43 UTC: five writer sessions, two at a time, 7 to 8
  minutes each, no resume. All ten selftests: SELFTEST OK. The two audit
  items "to review" (w1, w3) are the sessions writing their own `ref.py`
  with a shell here-document inside their folder.
- Other jobs on the Mac pushed the load average above 12 several times
  (up to 44); the driver held each new session until it fell.

## Change of programmer vendor (after the first seal, before the second, before any programmer started)

**The programmers are GPT sessions, not Claude sessions.** On 21 Dec about
12:55 UTC the owner asked for Claude usage to be kept to a minimum (15 % of
the plan left) and for every programmer session not yet started to run on
GPT. None had started: no task sheet existed yet. So all programmers are
fresh Codex sessions (`codex exec`, gpt-6.3-astra, effort high, macOS
workspace-write sandbox, no network, fresh `CODEX_HOME`), each separate
from the planner, writer, decoder, judge and reviewer sessions, with the
programmer prompts and files of the pre-registration unchanged. Hand-ins
are named `<pid>-gpt`.

What this changes:
- The pre-registered question was about Claude programmers. This round now
  shows GPT programmers on GPT-written tasks with a GPT-written judge:
  nothing in the loop but the harness is Claude's. It no longer tests
  whether Claude programmers pass tasks Claude did not write.
- The pre-registration ruled out a GPT programmer arm as "the same closed
  loop on the other side". That is what this round now is, and the result
  must be read that way.
- The prediction (80 %, 50 to 100 %) was made for Claude programmers. It is
  kept and compared; the earlier GPT rate was 23 of 30.
- The sandbox differs: a GPT programmer's reads outside its folder are
  forbidden by the prompt and audited, not blocked.
- `indep.py`: two lines changed (the programmer's vendor and the hand-in
  name). No other harness file changed.

## S3 to S5: second decoders, novelty, tasks

- 12:44-12:57 UTC: five second-decoder sessions, no resume. Agreement:
  AGREE for all ten on the first run (76 or 79 cases each), so no repair
  and no drop. The audits' "2 removed" lines are each session's own
  read-only `SPEC.md` files, skipped by the audit as in SQUISH.
- 12:57-13:01 UTC: novelty review, one session: ten NOVEL
  ([novelty.md](inv-indep/novelty.md)).
- Ten protocols entered. Second seal: commit `830a4e83`, pushed 13:01:43 UTC,
  with `inv-indep/SHA256SUMS-tasks`.
- The planner chose plain signalling (clocked cells, Manchester, 8N1) with
  the difficulty in how the data is laid out. No protocol has a duration
  under 1 us nominal. The envelope would have allowed 500 ns.

## S6 and S7: programmers and review

- 13:01:43-13:49:06 UTC: ten GPT programmer sessions (see "Change of
  programmer vendor"), two at a time, 4 to 18 minutes each, none resumed,
  none near the 3 h limit. Every one claimed "pass".
- Audits: no file changed or added outside a session's folder. Flagged
  commands (g06: 48, g10: 9, others 0 to 5) are here-documents and
  `../../sw` paths inside the sandbox; the one "outside path" output (g10)
  is a Python traceback naming the interpreter's own library. No
  transcript names the repository, `ref.py`, `dec2.py` or the judge.
- 13:49-13:51 UTC: the reviewer, one GPT session, two minutes: no host
  help, no breach, for all ten ([review.md](inv-indep/results/review.md)).
  It is the same vendor as the programmers.
- All five receive hand-ins use the signal length the host is given
  (`info["clocks"]`) to tell the firmware when the signal has ended. The
  reviewer did not count this as host help. The SQUISH round's GPT receiver
  did the same and the mock judge questioned it.
- Hand-ins and review pushed 13:51:08 UTC (`10a5dbcb`). Seed: drand quicknet
  round 35020012, published 14:30:00 UTC.

## S8: judging

- Model verdicts 14:30-14:33 UTC, controls 14:33, RTL rerun 14:33-14:38
  (local Verilator 5.052, one at a time), all from one script started
  before the second seal. `src/` and `sw/pemu/model.py` equal `05ab6850`.
- The RTL run's JSON files hold the whole record, so each is larger than in
  earlier rounds.
- No harness file changed after the second seal
  (`inv-indep/SHA256SUMS-tasks` lists the hashes).
- The pass prediction was met at the top of its range, but it was made for
  Claude programmers. The host-help prediction (1) was missed low (0).
