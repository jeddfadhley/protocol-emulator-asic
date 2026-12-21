# DUPLEX round: deviations log

Every departure from [DUPLEX-PREREG.md](DUPLEX-PREREG.md) and from the rounds
it copies ([SQUISH-PREREG.md](SQUISH-PREREG.md), [INVENTED-PREREG.md](INVENTED-PREREG.md)),
per phase. Entries written before the seal are part of what the seal covers.

## Why the round exists

A mock judge's review (21 Dec) found that every invented protocol so far was
one-way: no turnaround, no acknowledgement. This round was set up to test
that, with the SQUISH round's method.

## Envelope and inventor, before the seal

- The invented round's envelope forbids shared lines and replies. This
  round's envelope ([duplex/kit/ENVELOPE.md](duplex/kit/ENVELOPE.md)) asks
  for them: two devices, a reply that depends on a check, a reply window
  (earliest at least 1 us, at least 2 us wide, the numbers the inventor's
  choice), rules for a damaged request and a missing reply, 1 to 3 wires,
  shared open-drain allowed, at most 64 payload bits per request and 32 per
  reply. Time limits as the invented round (500 ns between edges, RATE_TOL at
  least 2 %, jitter at least 40 ns). The organiser, who knows the chip, wrote
  it; the 1 us and 2 us minimums were set without tuning to a chip feature.
- One inventor, one protocol, no draw and no novelty reviewer (the invented
  round drew 30 of 36 and had a novelty review). The inventor names the
  nearest known protocols in its NOTES.md.
- The inventor wrote SPEC.md and NOTES.md, and by its own choice a model
  (`model.py`: codec, session simulator, decoder) and a second decoder of its
  own (`check.py`); all four are in [inv-duplex/inventor/](inv-duplex/inventor/).
  It did not write ref.py to a kit template as the invented round's
  inventors did: the kit has no two-way template. Session 00:53-01:00 UTC,
  7 minutes, no resume; audit [results/audit-inventor-dx.txt](inv-duplex/results/audit-inventor-dx.txt):
  nothing outside its folder.
- SPEC.md is the inventor's file, byte for byte. Nothing was clarified or
  changed by the organiser.

## Reference and harness, before the seal

- `ref.py` copies the inventor's codec and decoder from `model.py` unchanged
  (`decode` there is `decode_runs` here; `decode(samples)` turns samples into
  runs first). So the two judging decoders have different authors: the
  inventor (Claude) and the second decoder (GPT).
- The organiser wrote the rest of `ref.py`: test scripts, a live asker and a
  live answerer (bench devices that read the wire every clock), the encoder
  (the two run against each other), 11 broken sessions. The devices read
  runs by the spec's device rule (nearest class within 30, marks within 65,
  a burst ends after 600 high).
- **What the answerer hands its host** is not in the spec. The task sheet
  sets it: every good request it said YES to, with its try number.
- **How a request gets damaged.** Answer task: the reference asker sends one
  digit changed. Ask task: the chip's own burst is good, so the damage is
  noise on the wire: the reference answerer holds LINE low from 40 samples
  into the last data run until 60 samples after that run's nominal end
  (scaled by the asker's measured rate), which makes the last run one class
  longer; only messages where that still gives a well-formed burst get a
  "bad" try. The ask task sheet tells the programmer this ("How requests get
  damaged in this test"), because under the spec a NO to an undamaged
  request cannot happen. First version of the reference asker took the
  held-low tail for an early reply; it now takes E from the wire, as the
  spec defines it.
- Not in any verdict run (they would make the capture invalid): malformed
  requests, early, late or invalid replies, stray bursts.
- Ask task host rule: a read limit of 4B + 16 per message was added (the
  send rule of earlier rounds counts writes only; an asker's host must read
  the outcome).
- All wires are on `uio[k]` for both tasks (earlier receive tasks used
  `ui_in[k]`): the wire is shared. The other device only pulls low; the
  bench's pull-up gives 1.
- The kit's agreement check compares each decoder's exchanges with
  `ref.expected(script)` instead of the messages, and adds both tasks' live
  sessions; on broken and damaged sessions the two decoders must also return
  the same exchanges. The envelope's idle check is 1,000 samples at 1 at both
  ends.
- Timing corners (`ref.Timing`): nominal (exact, reply at 2500 samples, gaps
  3000 and 10000); fast (both devices 2.5 % fast and every run 5 samples
  shorter, reply at 1000, gaps 2000 and 8000); slow (2.5 % slow, every run 5
  longer, reply at 5000, gaps 16000); split (asker fast, answerer slow, the
  rest random). Random: rate uniform within 2.5 % per device, each edge
  within 5 samples, reply uniform in 1000..5000, gaps mostly within 4000 of
  the minimum.
- Harness dry run before the seal: the judge's path (`dxjudge.scenario`) was
  run on the model with stand-in hand-ins that are not chip programs (the
  reference devices attached to the bench from the hand-in), both tasks, at
  random timing and two corners: all PASS. No chip program for TALLYHOP
  existed before the programmers' sessions.
- GPT sessions as the SQUISH round: `codex exec` in its macOS
  workspace-write sandbox, fresh `CODEX_HOME`, gpt-6.3-astra, effort high,
  web search and tools off, no network for commands; reads audited, not
  blocked. Claude sessions: `claude -p` 2.1.353, claude-opus-5-5, macOS
  sandbox with reads denied outside the own folder.

## Second decoder and agreement, before the seal

- 21 Dec 01:08-01:13 UTC: the GPT second decoder (Codex 0.177.3) wrote
  `dec2.py` in one session, 11 shell commands, no resume, nothing flagged
  ([results/audit-decoder2-dx.txt](inv-duplex/results/audit-decoder2-dx.txt); its
  "removed: SPEC.md" line is the audit skipping the session's own folder, as
  in SQUISH; the six `os.listdir` entries are Python's own site-packages).
- Agreement: AGREE on the first run, no change to any file
  ([inv-duplex/agree.txt](inv-duplex/agree.txt)): 106 kit cases and 1,008
  random messages in 84 sessions. An extra fuzz outside the record (300
  damaged copies on 12 seeds) found the two decoders' exchanges and problem
  lists identical in every case.

## After the seal

- The seal push (`9b3eb541`, 01:18:16 UTC) created branch `inv-duplex` in the
  private repository `pemu-builds`. Eight branch-create workflows started
  and all ended as skipped; nothing ran. Every commit carries `[skip ci]`.
- Programmers (two queues, at most two sessions at once, answer then ask in
  each; Claude in one queue, GPT in the other; the order was the
  organiser's choice), 21 Dec, all ended by themselves, no resume, none near
  the 3 h limit:

  | session | start (UTC) | end | wall |
  |---|---|---|---|
  | duplex-answer-claude (`claude -p`, claude-opus-5-5) | 01:18:36 | 01:34:33 | 16 min |
  | duplex-answer-gpt (Codex, gpt-6.3-astra, high) | 01:18:36 | 01:27:43 | 9 min |
  | duplex-ask-gpt | 01:27:43 | 01:36:29 | 9 min |
  | duplex-ask-claude | 01:34:34 | 01:44:34 | 10 min |

- Audits: as in SQUISH, the reviewer's and the second decoder's audits list
  their own folders' read-only inputs as "removed". The GPT programmers'
  flagged Python entries are listings of Python's own `site-packages` and
  runs of the kit's runner. One Claude tool result names Claude Code's own
  tool-output file under `~/.claude/projects/`; no command read it.
- The reviewer (Codex, 01:45:05-01:46:32 UTC) found no host help and no
  breach. Its sandbox was made from commit `5e4c0ed9` (hand-ins, audits).
- Hand-ins and the review pushed to `pemu-builds` at 01:46:45 UTC
  (`f37540ef`). Seed: drand quicknet round 35005612, published 02:30:00 UTC
  (the first multiple of 15 minutes at least 30 minutes after that push).

## Judging

- Model verdicts (02:30-02:36 UTC), controls (02:36) and the RTL rerun
  (02:36-02:38) ran on this Mac from one script started before the seed.
  The RTL rerun used `test/wire_rtl.py` with local Verilator 5.052, two
  simulations at once; src/ and sw/pemu/model.py were checked equal to
  `05ab6850` ([results/rtl/lock.txt](inv-duplex/results/rtl/lock.txt)).
- **Gate level: not run.** The pre-registration allows it only under an
  hour. The four RTL runs took 3.9 million clocks; at the SQUISH round's
  gate-level speed (1.77 million clocks in 38 minutes, two at once) three
  corners would take about four hours.
- The controls kept each verdict run's capture as run lengths
  (`results/<hand-in>.capture.json`) and damaged that, instead of running the
  hand-in a second time as `squish.py` does. Same capture, same seed.
- No harness file changed after the seal: `duplex.py`, `dxjudge.py`,
  `dxcommon.py`, `ref.py`, `dec2.py` and the task sheets equal
  [SHA256SUMS-seal](inv-duplex/SHA256SUMS-seal).
- The total-passes prediction (2, range 1 to 3) was missed on the high side:
  4 of 4 passed.
