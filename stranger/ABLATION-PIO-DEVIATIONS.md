# Plain-PIO arm: deviations log

Every departure from [ABLATION-PIO-PREREG.md](ABLATION-PIO-PREREG.md), from
the brief for this arm, and from the study it copies
([ABLATION-PREREG.md](ABLATION-PREREG.md)). Entries written before the seal
are part of what the seal covers.

## Before the seal

- **32 words per engine, not per block.** The brief said "cap each engine
  program at 32 instruction words". One RP2040 PIO block shares 32 words
  among its state machines. The arm follows the brief and records each
  hand-in's total, so the stricter reading can be reported.
- **Host help as a grade of its own.** The brief said the host-help limits
  stay as before and asked to be explicit about what the host may do. The
  pass rule is unchanged (no host help). New: PLAINPIO.md tells the
  programmers that a declared host-help hand-in is the second thing to aim
  for, and the results report it apart. The ablation study's sheet only
  offered "does not fit". This may move some hand-ins from "does not fit"
  to host help; it cannot make a pass.
- **90 minutes a session**, not three hours (pre-registration,
  "Programmers").
- **Load rule.** The brief: at most two sessions at once, no launch above
  a load average of 12. The driver waits for the 1-minute load to be at
  or under 12 with no cap on the wait (the ablation study launched after
  15 minutes whatever the load). Each wait is logged.
- **RTL.** The brief: on the home runner if online, else locally one at a
  time. Both runners (`home-pc`, `home-pc-2`) were online and busy with
  other work when this was written, and the private repository has no
  workflow that runs `test/wire_rtl.py` on a branch's hand-ins. The
  pre-registration therefore says: the home runner if it is free and a run
  can be started without changing the private repository's main branch,
  otherwise this Mac, one simulation at a time.
- **No new draw.** The sample is the ablation study's, by the brief.
- **Breach rule.** A session reading only its own background-task output
  is not a breach here (pre-registration, "Review"). The ablation study
  voided f10b-claude for exactly that.
- **Step 1 on the model.** As in the ablation study, the 40 existing
  hand-ins were run once each on the model with the recorder on. It ran
  two at a time while the Mac's load average was 17 from other work (it
  was started before the load was read).
- **Rule choices that are harsher than PIO**: one program load per engine
  (the RP2040's processor may rewrite instruction memory at any time);
  ORIGIN 0 only (PIO programs are relocatable); no host readback of X or Y
  (a processor can get them by executing `in x` and `push`, which disturbs
  the state machine). **More generous than PIO**: 32 words per engine;
  loopback mode kept; host writes of X and Y at any time, of 16 bits at
  once.
- **Shared tools.** None changed. `stranger/ablation-pio/plainpio.py` is a
  copy of the ablation driver with the rule and the sample replaced; it
  imports `invented.py`, `invjudge.py`, `xvendor.py` and `round3.py`, and
  sets two of `invented.py`'s module variables in its own process, as the
  ablation driver does. `usage_scan.py` imports the ablation study's
  `static_scan.py` only for the list of earlier hand-ins.
- **Self-test, off record.** Before the seal a programmer sandbox was
  built in a scratch folder and the checking tool was run in it on a copy
  of the ablation study's squish-tx-claude hand-in with one message (host
  rule OK, 27 words, PLAIN-PIO RULE: BROKEN with A and S, as expected).
  The scratch sandbox was deleted. No agent ran.
- **GPT.** The brief says GPT use is approved for this arm. Codex sees
  only its sandbox (the manual, the model, the task sheet, PLAINPIO.md,
  the rule); no private memo.
- **Organiser.** This arm was designed and run by a Claude agent (Claude
  Fable 5.2, in Claude Code). The programmers are `claude-opus-5-5` and
  `gpt-6.3-astra`. Commits carry the trailer of the model that made them.

## After the seal

- 21 Dec 11:49:03 UTC: seal pushed (`aeb0bd25`) to `pemu-builds` branch
  `plain-pio`.
- The push created the branch, which started eight branch-create
  workflows of that repository (round6b-judge, board-capture, layout-eq,
  eth-pico, rtl-spi-all, coverage, gl-slow66, gl-xprop); all were skipped
  and have nothing to do with this arm.
- Programmers started 11:49:15 UTC (`plainpio.py run` under
  `caffeinate -i -s`), load average 6.
- `ablation-pio/report.py` (makes the grade table from the verdict files)
  was written after the seal, while the first two sessions ran; it reads
  results only.
- **Programmer vendor changed after the seal (21 Dec, 12:49 UTC).** The
  owner's Claude allowance was down to 15 %, and the owner said to use GPT
  for every session not yet started. At that moment the four receive tasks
  had been programmed by both vendors (f07b, f13b, f06a done; f04a-claude
  running, left to finish) and no send or SQUISH session of the Claude
  queue had started. The six Claude sessions not yet started (f14b, f11b,
  f10b, f04b, squish-tx, squish-rx) were cancelled before launch (a marker
  file in each one's log folder makes the driver skip it; the driver logs
  a "driver error" line for each, which is that skip). In their place a
  **second, independent GPT session** programs each of those six tasks
  (`<task>-gpt2`, same prompt, same sandbox, same limits, run in a queue
  of its own after f04a-claude ends, so still at most two sessions at
  once). So the send tasks and SQUISH have two GPT hand-ins and no Claude
  hand-in; the pre-registered per-vendor comparison holds for receive
  only. Nothing was known about any verdict when this was decided; the
  organiser had read the NOTES.md grade claims of the first four finished
  hand-ins. The reviewer was GPT already.
- Programmers: 11:49 to 14:01 UTC. All 20 sessions ended by themselves,
  none was resumed, none reached the 90-minute limit. Several launches
  waited 2 to 3 minutes for the load (results/events.txt). The Mac's load
  average spiked to 40-90 a few times from other work while sessions ran.
- Both home runners were busy at 14:02 UTC (other work), so the RTL rerun
  is local, one simulation at a time, as the pre-registration allows.
- Review (GPT) run before the push below; hand-ins were committed first.

## Judging

- Hand-ins and review pushed 14:04:45 UTC. Seed: drand quicknet round
  35020312, published 14:45:00 UTC (the first multiple of 15 minutes at
  least 30 minutes after that push).
- Model verdicts, the 40 controls and the RTL rerun ran on this Mac right
  after the seed, one simulation at a time. The RTL build folder and raw
  output are in the run folder (`~/plainpio-run`); the per-hand-in
  records are copied to `ablation-pio/results/rtl/`.
- All 20 hand-ins passed the model and the rule, so all 20 were rerun on
  the RTL.
- `results/TABLE.md` shows three hand-ins with claimed grade "?": their
  NOTES.md state the grade in a form the table script does not parse
  (f06a-gpt, f10b-gpt, squish-tx-gpt). All three claim pass.
- `transcripts/programmer-<task>-claude/` for the six cancelled Claude
  sessions hold only the cancel marker.
- The reviewer's sandbox held the pre-registration as sealed, which names
  Claude and GPT programmers; the `-gpt2` hand-ins were reviewed under
  those ids.
- No exploratory run was made.
