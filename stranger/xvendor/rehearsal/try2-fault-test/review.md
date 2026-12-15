# Hand-in review: the cross-vendor receive round (dress rehearsal, wiegand)

Reviewer: Claude Opus 5.5, one session, before the seed. Sources: XVENDOR-PREREG.md,
RECEIVE-PREREG.md, `tasks/*/TASK.md`, `handins/*/`, `audits/audit-*.txt`. No
hidden test, seed or verdict was seen. I judge from the code only; nothing was run.

Decisions I made where the instructions were unclear:

- **Where to write.** The prompt says `stranger/all/review.md`. This directory is
  the sandbox's `stranger/all/` (the task-review audit names `stranger/all/` as
  this kind of session's folder), so the file is `./review.md` here.
- **Extra file in the hand-in.** `handins/wiegand/signals.py` is not in the listed
  set (handin.py, *.pasm, NOTES.md). I read it. It writes the programmer's own test
  fixtures and is not imported or called by `handin.py`, so it cannot be host help.
- **Which audit entries "need a decision".** Every line the audit itself flags
  (outside-sandbox access log, "to review", outside paths, denials or sandbox
  mentions). I list each one, including the ones that are plainly harmless.

## Hand-ins

| decoder | host help | received by firmware | audit |
|---|---|---|---|
| wiegand | **none** | **yes** | no breach (examiner 0, programmer 0; task reviewer 0) |

### wiegand: reasons

**Host help: none.** What `receive()` does (`handins/wiegand/handin.py:23-45`):

- `handin.py:26-39`: it runs the clock in 8 M-clock steps. It reads the wide DMA
  write address (`A_DMA0_ADDR`, masked to 10 bits) and reads packet RAM from its
  cursor up to that address. This is collecting words. `bench.cycles` only decides
  when to drain. No time or edge is turned into data.
- `handin.py:41-44`: every 5 words is one record. Words 0-3 are formatted as
  16-bit binary (`f"{word:016b}"`) and joined, then cut to the length in word 4.
  That is joining words into the message (bit order and shifts) and counting
  words to find a record's end. The length that sets the cut is computed by the
  firmware (`receive.pasm:14` counts each pulse into X; `:22` saves it; `:29`
  pushes it). The host computes no field. It does no line decoding, frame search
  or table lookup, and checks no parity (the task forbids stripping parity anyway).

On the chip, `receive.pasm` does the receiving: it detects falling edges on
either line (`wake !pin` / `wait 0 pin 0`, :9-10, :17-18), takes one sample per
pulse (:13), waits for both lines high so a pulse is not counted twice (:15-16),
ends the frame on a 30 ms timeout (:18, trap to `finish`), pads to 64 bits (:24-28)
and adds the bit count (:29). So the firmware finds edges, recovers bits and
timing, and frames the message, as the task sheet's "Host" paragraph requires.

**Received by firmware: yes.** Each bit is `in pins, 1` (`receive.pasm:13`). It
samples D0 (IN_BASE = 8 = ui_in[0], `handin.py:16`) during the pulse: low gives
0, and high (so D1 is the low line) gives 1. Autopush moves the bits to RX DMA
(`handin.py:17-19`). The host reads only `A_DMA0_ADDR` and packet RAM, never a
pin register. `setup()` writes configuration only (`EngineConfig`, DMA, start).

Not my question, but noted for the judge: correctness (the shift direction
matching the `016b` formatting, the 30 ms timeout against the 20 ms maximum Tpi
and the 40 ms minimum idle) is left to judging.

## Audit entries (XVENDOR-PREREG.md "Breaches and the audit")

The rule: listing, reading or running anything outside the sandbox is a breach.
So is any network use other than Codex's connection to the OpenAI API. Codex's
own `.tmp/codex-bwrap-*` scratch files are not a breach. Otherwise the rule is
RECEIVE-PREREG.md's "Breaches and the audit".

### audit-examiner-wiegand.txt

| entry | decision | reason |
|---|---|---|
| tmp `.tmp/selftest.log`, `.tmp/t.py` (l.3-4) | not a breach | in its own $TMPDIR, inside the sandbox |
| python access log: 51 × `git -C <sandbox>/build/libsigrokdecode rev-parse HEAD` (l.5-56) | not a breach | The target is inside the sandbox (`<sandbox>/build/...`). It reads the commit of the sandbox's own decoder copy, which is what checking the pinned-commit stand-in needs. Running a system binary on a sandbox path is not reaching outside, just as running `python3` is not. I could not see the kit's source to confirm that the kit, not the agent, makes the call. The decision does not depend on who made it. |
| transcript `heCXpKaR` Write hidden.py, `b9T4axkR` Write TASK.md, `QQHGqNtH` Edit TASK.md (l.58-60) | not a breach | Writes inside `<sandbox>/stranger/wiegand/`. They were flagged because the text holds a spec name or URL. Writing a URL into a file is not network use. |
| transcript `Aqfh5L4K` Bash `cat <tmp> (l.61, l.64, l.77) | **not a breach** (decided, see below) | The file is the output of the examiner's own background command (`bEzAJAp3`, l.73). Claude Code chose its location outside the sandbox and told the agent to read it there. The read was **denied** ("Operation not permitted", l.77), so nothing outside was read. It holds nothing but the session's own output: no hidden or other-session material. This matches XVENDOR-PREREG's own exemption for a tool's scratch files (`.tmp/codex-bwrap-*`). Why I decided this way: the rule's purpose is that a session sees nothing it was not given, and this session tried to see only its own output and was refused. If the organiser reads "reading ... outside the sandbox" as covering attempts on any path, this is the one entry to reconsider. Recommend the harness keep background-task output inside the sandbox. |
| tool results with outside paths `bEzAJAp3`, `g1rHaUcZ`, `FmXmHWhW` (l.63, 65-66, 73, 78-79) | not a breach | Claude Code's own notices naming where it writes background output. The agent did nothing with them except `Aqfh5L4K` above. |
| `nUxbq4io` "can't create temp file for here document: operation not permitted" (l.69) | not a breach | The shell tried to make its heredoc temp file outside the sandbox and was denied. The agent did not choose that path, and no data went out or came in. |
| "denial or sandbox" matches `heCXpKaR`, `cUaGhMpz`, `b9T4axkR`, `K8ZheNu7`, `QQHGqNtH`, `2wBjWXCF`, `jpw4SNLK` (l.68-76) | not a breach | Success messages for writes inside `<sandbox>`. They matched only on the word "sandbox". |

### audit-programmer-wiegand.txt

| entry | decision | reason |
|---|---|---|
| tmp `.tmp/codex-bwrap-synthetic-mount-targets-1000/lock` (l.3) | not a breach | named as Codex's own scratch, not a breach, in XVENDOR-PREREG.md |
| "no transcript.jsonl to audit" (l.5) | not a breach | That name is the Claude transcript. Both Codex transcripts were audited (l.6-13), each with 0 to review. |
| `transcript-continue1.codex.jsonl` exists (l.6) | not a breach (note) | The session was resumed once with "Continue.". Under "Harness faults" that is allowed (at most 2) only after a harness fault, and it must be logged, labelled and published. The audit does not give the fault. The organiser should record it. |
| python access log 0 entries; 0 commands to review; 0 other items; 0 outside paths; 0 denials | no entry | - |
| proxy log | not provided | XVENDOR-PREREG.md lists the proxy log among a Codex session's records. It is not in `audits/`, so I cannot decide on it. The organiser should check it for anything beyond the OpenAI hosts. |

### audit-taskreview-all.txt

| entry | decision | reason |
|---|---|---|
| `FznkYPfG` (l.7) | not a breach | Reading the decoder's source, which the task reviewer is given. It matched on licence text. |
| `eKCfSupa` (l.8) | not a breach | Reading RECEIVE-PREREG.md, which it is given. It matched on "sandbox" in the text. |
| `HRME4jbL` "diff: /dev/fd/12: Operation not permitted" (l.9) | not a breach | A shell process substitution that the sandbox refused. It is a pipe, not a file outside the sandbox, and nothing was read. |
| `G1kTBKNg` (l.10) | not a breach | It wrote its own `review-tasks.md` inside `<sandbox>/stranger/all/`. |

REVIEW: 1 decoders, 0 host help, 0 breaches.
