# The stranger test

**Question:** can someone who has never seen PEMU make it speak a protocol
nobody chose, using only the manual? Earlier generality tests (in
[docs/new-protocols.md](../docs/new-protocols.md)) were done by the people
who designed the chip, and judged by device models they also wrote. This one
removes both.

Note added 15 Dec 2026 (the question and rules below are left as committed):
"only the manual" in the question is shorthand. Rule 2 lists what an agent
could read: the manual, the example programs, the assembler and reference
model, the judge with its example attempt, and the sigrok decoder's source.
In rule 4, "the designers' own code takes no part in the verdict" holds for
the decoder only: the model that makes the trace, `judge.py` and the first
decoder runner are ours, sigrok-cli repeats the decode (amendments below),
and the grade and its reason are set by hand.

These rules were committed **before** the protocols were drawn. They will not
change after the draw; anything we learn goes in the results, not here.

Local machine paths in recorded transcripts were replaced with placeholders on 9 Dec 2026; no other content changed.

Note added 28 Dec 2026: the ablation, plain-PIO, TALLYHOP and independent-writer records are dated 21 December and were written in a private repository before they were published here. Some of their lines still call them private.

Round 3 (2026-12-09) gave the 19 decoders never written blind to fresh agents: 19 of 19 pass, 0 breaches; blind coverage of sigrok's 68 logic decoders is 60 strict, 65 raw. Rules in [ROUND3.md](ROUND3.md), results in [ROUND3-RESULTS.md](ROUND3-RESULTS.md).

Round 4 (2026-12-09) gave the last 8 decoders to fresh agents: 7 of 8 pass every judge, 0 breaches (sigrok run 48389448499); ir_irmp was not judged by sigrok-cli because of a harness fault, and passed with host help in a follow-up judged after the fix (run 48418378555), not counted in Round 4. Rules in [ROUND4.md](ROUND4.md), results in [ROUND4-RESULTS.md](ROUND4-RESULTS.md). Blind coverage under the pre-registered rules is **67 of 68**: 60 counted by the end of Round 3 (test 1: 9, test 2: 10, the sweep: 22, Round 3: 19, each at its first attempt) and 7 in Round 4; with ir_irmp's labelled follow-up, every one of sigrok's 68 logic decoders has a blind transmitter that sigrok accepts. All were judged on the reference model. The public sigrok-cli runs are 48380874842 (the 60) and 48389448499 (Round 4). The private container replays of judges (2) and (3), pre-registered in ROUND3.md and ROUND4.md, ran on 10 Dec and agree with them: 28 agree, 0 differ ([REPLAYS-RESULTS.md](REPLAYS-RESULTS.md)).

Round 5 (judged 14-15 Dec 2026) gave all 68 decoders to fresh agents: 65 of 68 pass every judge with no host help and no breach ([ROUND5-RESULTS.md](ROUND5-RESULTS.md); controls: [ROUND5-CONTROLS-RESULTS.md](ROUND5-CONTROLS-RESULTS.md)). It was run after the 67-of-68 count and is not part of it. Rounds after Round 4: [docs/verification.md](../docs/verification.md#later-rounds).

## The draw

- **Pool** ([pool.txt](pool.txt)): every protocol decoder in sigrok, the
  open-source logic-analyser project, that reads logic signals directly,
  minus the ones PEMU already speaks, measurement tools, CPU buses and
  buses with more than 16 signals. 38 protocols.
- **Randomness:** round 34613812 of the drand "quicknet" public beacon
  (League of Entropy), published at 2026-12-07 12:00:00 UTC. Nobody can
  know or influence it in advance.
- **Method** ([draw.py](draw.py)): 10 protocols drawn without replacement
  with SHA-256 of the beacon value. Anyone can rerun it.

## The rules

1. **The strangers.** Each protocol goes to a fresh AI agent (Claude) with
   no memory of this project and no human help during the attempt.
2. **What it may read:** [docs/isa.md](../docs/isa.md),
   [docs/programming.md](../docs/programming.md), the example programs in
   `sw/programs/`, the assembler and reference model (`sw/pemu/`), the
   judge and the example attempt in this directory, and the sigrok decoder
   for its protocol. It may not change any of them, or the chip.
3. **The task:** write PEMU firmware that drives the protocol's sending side
   (the controller or transmitter), and an `attempt.py` in the format of
   [example_uart/attempt.py](example_uart/attempt.py), which sends messages
   made from the random generator the judge passes in. If the protocol
   needs replies from the other side, the agent writes that stimulus too,
   and it is published with the result.
4. **The judge** ([judge.py](judge.py)): the program runs on the reference
   model, which matches the chip's RTL on every clock. The pin trace goes,
   unmodified, to the **sigrok decoder** for the protocol. It **passes** if
   the decoder shows the test messages exactly, with no warning or error
   annotations. The designers' own code takes no part in the verdict.
5. **Budget:** one agent session per protocol. The agent's whole transcript
   is kept.
6. **Grades:** *pass*; *pass with host help* (the host computes something the
   protocol needs, such as a checksum, and says what); *partial* (some test
   messages decode); or *does not fit* (with the reason: speed, pins,
   memory, or an instruction the chip lacks).
7. **Everything is published:** every grade, failures included, with the
   instruction count and what the agent found hard in the manual.
8. **Afterwards:** passing programs are rerun on the RTL in simulation and
   on the FPGA board. Those results are reported separately.

## Amendment, 2026-12-04 (before the draw)

Rule 4 first named sigrok-cli 0.7.2 as packaged by Homebrew. Homebrew could
not build it on our Mac (a dependency fails to compile). The judge therefore
runs sigrok's decoders, unmodified and from the pinned commit above, through
[`sw/pemu/sigrok.py`](../sw/pemu/sigrok.py). That module implements the
decoder API, following libsigrokdecode's C source. It is checked against
protocols with known content in `sw/pemu/independent.py`. Rules 2 and 3
now name the judge's file format. Nothing else changed, and the draw had
not happened yet.

## Amendment, 2026-12-05 (before the draw)

A reviewer pointed out that the judge in the amendment above is our own
reimplementation of sigrok's decoder API. So every attempt is now judged
twice, on the same pin trace:

1. by the stand-in (`sw/pemu/sigrok.py`), exactly as before; and
2. by the real, unmodified **sigrok-cli** with the C libsigrokdecode, run
   in GitHub Actions on Linux ([sigrok.yaml](../.github/workflows/sigrok.yaml)).
   `judge.py --export` writes the trace as a sigrok session file (.sr)
   with the decoder setup and the expected texts; sigrok-cli decodes it
   twice, once with sigrok-cli 0.7.2 and libsigrokdecode built from source
   at the pinned commit, once with Ubuntu's sigrok-cli package and the
   pinned decoders.

The rule of rule 4 is applied to each. A protocol **passes only if every
judge says PASS**; if any of them says FAIL, the grade is the lower one,
and the disagreement is published with the result. In addition, any
difference between the annotations of the stand-in and of sigrok-cli is
published, even when the verdicts agree. Rule 4 is otherwise unchanged,
as are the pool, the draw, the beacon round and the other rules; this only
adds a judge.

## Results

Recorded per [RUNBOOK.md](RUNBOOK.md) step 5. The rules above are unchanged.

### The draw

drand quicknet round 34613812 (2026-12-07 12:00:00 UTC), randomness
`56798a78a3368b11a17cbb5dff7be263c3eaad9c5ea068a342e4e836d4a53a87`
([draw.txt](draw.txt), [beacon.json](beacon.json)). The ten protocols:
swim, cec, aud, lfast, seven_segment, usb_power_delivery, morse,
rc_encode, sda2506, microwire.

### How it ran

- Official run on **v4** (branch `main`, sandboxes from commit `bf620ba`,
  sigrok decoders at `71f4514`). Model `claude-opus-5-5` (Claude Code
  2.1.334), one session per protocol, all ten started at 12:00:52 UTC and
  finished between 12:02:40 (microwire) and 12:14:39 UTC
  (usb_power_delivery).
- A first launch at 12:00 hit a zsh error and was relaunched; nothing had
  started.
- Audit ([results/audit.txt](results/audit.txt)): in all ten sandboxes, 0
  read-only files changed, 0 removed, 0 files added outside the
  protocol's own directory. Tool calls flagged for review are listed there.
- Transcripts: [transcripts/](transcripts/).

### The table (all judges, sigrok run 47821435900)

Seeded with the drand randomness `56798a78a3368b11a17cbb5dff7be263c3eaad9c5ea068a342e4e836d4a53a87`.

| protocol | judges | messages shown | other texts | warnings/errors | instructions loaded | .pasm (instructions) | clocks | NOTES.md |
|---|---|---|---|---|---|---|---|---|
| `aud` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 24/24 | 0 | 0 | 17 | aud_tx.pasm: 17 | 3407 | yes |
| `cec` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 4/4 | 0 | 0 | 24 | cec_tx.pasm: 24 | 38210043 | yes |
| `example_uart` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 12/12 | 0 | 0 | 6 | - | 3868 | no |
| `lfast` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 192/192 | 0 | 0 | 17 | lfast_tx.pasm: 17 | 19860 | yes |
| `microwire` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 288/288 | 0 | 0 | 5 | microwire_tx.pasm: 5 | 17181 | yes |
| `morse` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 18/18 | 0 | 0 | 22 | morse_tx.pasm: 22 | 167463 | yes |
| `ps2` | stand-in PASS; **not in the sigrok-cli run** | 16/16 | 0 | 0 | 13 | ps2_dev_tx.pasm: 13 | 732280 | yes |
| `rc_encode` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 10/10 | 0 | 0 | 16 | rc_tx.pasm: 16 | 53759 | yes |
| `sda2506` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 24/24 | 0 | 0 | 9 | sda2506_ctrl.pasm: 9 | 39257 | yes |
| `seven_segment` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 33/33 | 0 | 0 | 62 | seg7_hex.pasm: 62 | 1912 | yes |
| `swim` | FAIL: judge did not finish (exit 1); see swim.log | - | - | - | - | - | - | yes |
| `usb_power_delivery` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 8/8 | 0 | 0 | 21, 64 | pd_bmc.pasm: 21, pd_sym.pasm: 64 | 481418 | yes |

*judges*: PASS needs every judge to say PASS (amendment of 2026-12-05); the Ubuntu-decoders run is report only. *messages shown*: expected texts the stand-in's decoder showed, in order; *other texts*: the other texts of that class it showed. The grade and its reason are set by hand from NOTES.md and the transcript.

Attempts for protocols that were not drawn: ps2.

### Grades

| protocol | grade | why |
|---|---|---|
| swim | not judged | the stand-in judge crashes on its decoder (harness bug: `sw/pemu/sigrok.py` calls the decoder's `start()` before `metadata()`, and the SWIM decoder reads the sample rate in `start()`). The agent claims a pass; that claim is unverified. |
| cec | pass | all required judges PASS, 24 instructions |
| aud | pass | all required judges PASS, 17 instructions |
| lfast | pass | all required judges PASS, 17 instructions. The agent notes that about 0.55% of random frames cannot be read by the sigrok decoder whatever the sender does. |
| seven_segment | pass | all required judges PASS, 62 instructions |
| usb_power_delivery | pass with host help | all required judges PASS, 21 + 64 instructions on two engines; the host computes each message's CRC-32 (v4 has a 16-bit CRC unit only) |
| morse | pass with host help | all required judges PASS, 22 instructions; the host looks up each character's dot/dash pattern, all timing is firmware |
| rc_encode | pass | all required judges PASS, 16 instructions |
| sda2506 | pass | all required judges PASS, 9 instructions |
| microwire | pass | all required judges PASS, 5 instructions |

Stand-in judge: 9 of 10 PASS; swim not judged.

**Real sigrok-cli** ([sigrok run 47821435900](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47821435900),
branch `stranger-judge`, read with `python3 stranger/collect.py --ci 47821435900`):
aud, cec, lfast, microwire, morse, rc_encode, sda2506, seven_segment and
usb_power_delivery PASS on every required judge (the stand-in, Ubuntu's
sigrok-cli with the pinned decoders, and sigrok-cli 0.7.2 at the pinned
commit). **Official result: 9 of 10**, usb_power_delivery with host help
(the host computes the CRC-32). swim was not judged: the stand-in judge
crashes on its decoder (a harness bug), so that run's export leaves swim
out. The first sigrok run (47818922231, on `main`) judged nothing, because
the swim crash stopped its whole export.

Disagreements: none between the required judges. Ubuntu's older decoders
(report only, not counted) differ on some protocols; see the run's
report.

What the agents found unclear in the manual (from each `NOTES.md`):
whether an explicit `pull` works with autopull on (lfast, isa.md 2.4/3);
which side-set bit drives which pin (sda2506, isa.md 3); what a released
`uio` pin reads outside loopback (seven_segment, isa.md 1); no subroutines,
so tables cost two words per entry (usb_power_delivery, isa.md 2.1/4).
rc_encode found nothing missing. Each agent's full notes are in
`stranger/<protocol>/NOTES.md`.

### The same draw on v5 (separate run)

A second, separately labelled run gave the same ten protocols to fresh
agents with the v5 manual, on branch `v5-stranger` (`stranger/V5RUN.md`
there). **v5 run: 9 of 10 pass every required judge**, including the real
sigrok-cli ([sigrok run 47823815239](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47823815239) (commit `d564122c`)), and usb_power_delivery is a full pass with no
host help, because v5's CRC unit computes the CRC-32 on the chip (one
142-instruction program). swim again could not be judged (same harness
bug). The official result remains the v4 run above.

Rerunning the passing programs on the RTL and the FPGA (rule 8) is a
separate step: the RTL and gate-level reruns are reported below under
"Rule 8: reruns on the RTL"; the FPGA rerun is Round 6 ([ROUND6-BOARD-RESULTS.md](ROUND6-BOARD-RESULTS.md)).

## Follow-up, 2026-12-07: swim judged after fixing a harness bug

**Post hoc, and not part of test 1's official result.** The official
result above stays as it is: 9 of 10, swim *not judged*. This section only
records what happened when swim's two existing attempts were judged after
the harness bug was fixed. Nothing in either attempt was changed, and no
agent was rerun.

**The bug and the fix.** The stand-in (`sw/pemu/sigrok.py`) called each
decoder's `start()` and then `metadata()` (the samplerate). sigrok-cli 0.7.2
does it the other way round: on the session header it calls
`srd_session_metadata_set()` (which calls every decoder's `metadata()`,
session.c) and only then `srd_session_start()` (every decoder's `start()`,
instance.c `srd_inst_start()`), each passed on to stacked decoders. SWIM's
decoder reads `self.samplerate` in `start()`, so the stand-in crashed on it
whatever the trace. The stand-in now follows that order
(`_session_start()`), tested in `sw/tests/test_sigrok_session_order.py`
(which fails on the old code). Checked against the old stand-in: the 28
decoder runs of `pemu/independent.py` and the other ten attempts on `main`
(test 1's nine plus `example_uart`) give identical annotations, byte for
byte, before and after. judge.py now fails only the attempt whose decoder
raises, instead of stopping the whole export, and sigrok.yaml no longer
leaves swim out.

**The results** (seeded with test 1's beacon, as the official judging was):

| attempt | reference model | stand-in (fixed) | Ubuntu sigrok-cli, pinned decoders | sigrok-cli 0.7.2 at the pinned commit | Ubuntu decoders (report only) | instructions | clocks |
|---|---|---|---|---|---|---|---|
| official run (`stranger/swim/`, v4) | v4 (branch `stranger-judge` + the fix: `swim-followup-v4`) | PASS, 60/60 texts, 0 warnings | PASS | PASS | PASS | 16 + 25 (two engines) | 399,476 |
| v5 run (`v5-stranger`) | v5 (`swim-followup-v5`) | PASS, 58/58 texts, 0 warnings | PASS | PASS | PASS | 21 (one engine) | 81,521 |

sigrok runs: [47872502068](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47872502068) (commit `9f9c101e`)
(official attempt, v4) and
[47872508289](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47872508289) (commit `20cd439e`)
(v5 run). The official attempt also passes the fixed stand-in on today's
`main` (v5 model): same 399,476 clocks, PASS.

What this means, and what it does not: both swim attempts decode correctly
on every judge once the judge itself works, as both agents claimed in their
notes (each had found the bug and checked its trace with a private copy of
the corrected order). By the rules a grade needs a verdict at the time, so
**test 1's official score stays 9 of 10 with swim not judged**; read
post hoc, all ten of test 1's protocols decode on every required judge, in
both runs. Both agents' notes say the host computes nothing the protocol
signals (the parity comes from the CRC unit used as a 1-bit CRC), so the
grade they would have earned is *pass*; that is their claim and the
judges' verdicts, not an official grade.

## Stranger test 2, 2026-12-07

Pre-registered before the draw, in the commit that adds this section (tagged
`stranger-test-2-prereg`). **The rules of test 1 above (rules 1 to 8 and
both amendments) apply unchanged, except for the changes listed here.**
Nothing here changes test 1 or its results.

- **Chip and manual:** PEMU v5, the current `main`: `docs/isa.md`,
  `docs/programming.md`, `sw/programs/` and `sw/pemu/` exactly as of the
  pre-registration commit (tag `stranger-test-2-prereg`). The sandboxes are
  made from that commit, so later commits to `main` do not reach the agents.
- **Pool:** [pool.txt](pool.txt) minus the ten protocols drawn in test 1
  ([drawn1.txt](drawn1.txt)): 28 protocols, ac97, avr_pdi, caliper, cjtag,
  dcf77, dsi, em4100, em4305, flexray, ir_rc5, ir_rc6, ir_sirc, lpc,
  maple_bus, miller, ook, pjdl, qi, sae_j1850_vpw, sdq, sle44xx, spdif,
  st7735, stepper_motor, t55xx, tdm_audio, tlc5620, xy2-100. Ten are drawn.
- **Randomness:** round **34621612** of drand quicknet, published at
  **2026-12-07 18:30:00 UTC** (genesis 1692803367, period 3 s:
  (1796668200 - 1692803367)/3 + 1 = 34621612). This section is pushed at
  least 30 minutes before that round exists.
- **Method:** [draw.py](draw.py), unchanged except for two options:
  `python3 stranger/draw.py --round 34621612 --exclude-file stranger/drawn1.txt`.
  Without options it still draws test 1 exactly (checked by
  `sw/tests/test_stranger_draw.py`). Output: `draw2.txt`, `beacon2.txt`,
  `beacon2.json`; the judge seeds the ten drawn protocols with `beacon2.txt`.
- **Model:** Claude Opus 5.5 (`claude-opus-5-5`), as in test 1
  ([MODEL2.md](MODEL2.md)), same prompt ([prompt.txt](prompt.txt)), same
  tools and OS sandbox ([run_agents.sh](run_agents.sh)).
- **Judges:** the stand-in (`sw/pemu/sigrok.py`) with the harness fix of
  2026-12-07 (it now calls each decoder's `metadata()` before `start()`, as
  libsigrokdecode and sigrok-cli do; see the follow-up below), plus the real
  sigrok-cli through [sigrok.yaml](../.github/workflows/sigrok.yaml), both
  as in the amendment of 2026-12-05. All ten are judged; no attempt is left
  out of the sigrok-cli run. A decoder that raises fails only its own
  attempt (judge.py).
- **Results:** published in full, failures included, in a "Results of test
  2" section below this one. Test 1 and test 2 are reported side by side;
  neither replaces the other.
- **Prediction:** [PREDICTION2.md](PREDICTION2.md), made from the 28 before
  the draw.
- **Procedure:** [RUNBOOK.md](RUNBOOK.md), section "Test 2".

## Results of test 2

Recorded per [RUNBOOK.md](RUNBOOK.md), "Test 2", step 5. The rules above
are unchanged. Test 1's results above stay as they are; neither test
replaces the other.

### The draw

drand quicknet round 34621612 (2026-12-07 18:30:00 UTC), randomness
`8866fddfb76a6858af99c50bcb922f3554673eae2e35fe3753cf7e6de92f206f`, checked
on a second drand server ([draw2.txt](draw2.txt), [beacon2.json](beacon2.json)).
The ten protocols: sle44xx, em4305, ir_sirc, ir_rc6, tdm_audio, t55xx,
maple_bus, xy2-100, flexray, dsi.

### How it ran

- Chip and manual: **v5**, sandboxes made from the draw commit `24db797`
  on branch `stranger2`, whose manual and `sw/` are those of the
  pre-registration tag `stranger-test-2-prereg` (`34f42db`).
- Model `claude-opus-5-5` (every model call in the ten transcripts), one
  fresh session per protocol, no human help. All ten started at 18:30:39 to
  18:30:40 UTC and finished between 18:32:48 (xy2-100) and 18:48:42 UTC
  (ir_rc6). No session had to be resumed.
- Audit ([results2/audit.txt](results2/audit.txt)): in all ten sandboxes, 0
  read-only files changed, 0 removed, 0 files added outside the protocol's
  own directory. Tool calls flagged for review are listed there.
- Transcripts: [transcripts2/](transcripts2/). The judges' table and logs:
  [results2/results.md](results2/results.md).

### Grades

(all judges, [sigrok run 47897966685](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47897966685), read with `python3 stranger/collect.py --test 2 --ci 47897966685`)

| protocol | stand-in | real sigrok-cli | grade | why |
|---|---|---|---|---|
| sle44xx | PASS | PASS | **pass** | all required judges PASS; 9 instructions; the host computes nothing (NOTES.md) |
| em4305 | PASS | PASS | **pass** | all required judges PASS; 18 + 62 instructions on two engines; the host computes nothing (NOTES.md) |
| ir_sirc | PASS | PASS | **pass** | all required judges PASS; 15 instructions; the host computes nothing (NOTES.md) |
| ir_rc6 | PASS | PASS | **pass** | all required judges PASS; 22 instructions; the host computes nothing (NOTES.md) |
| tdm_audio | PASS | PASS | **pass** | all required judges PASS; 5 instructions; the host computes nothing (NOTES.md) |
| t55xx | PASS | PASS | **pass** | all required judges PASS; 26 instructions; the host computes nothing (NOTES.md) |
| maple_bus | PASS | PASS | **pass** | all required judges PASS; 42 instructions; the XOR checksum is made by the CRC unit; the host computes nothing (NOTES.md) |
| xy2-100 | PASS | PASS | **pass** | all required judges PASS; 12 instructions; the parity bit is made by the CRC unit; the host computes nothing (NOTES.md) |
| flexray | PASS | PASS | **pass** | all required judges PASS; 80 + 14 instructions on two engines; the 24-bit frame CRC and the 11-bit header CRC are both made on the chip; the host computes nothing (NOTES.md) |
| dsi | PASS | PASS | **pass** | all required judges PASS; 11 instructions; the host computes nothing (NOTES.md) |

**Stand-in judge: 10 of 10 PASS**, every expected message shown, no other
texts, no warnings ([results2/results.md](results2/results.md)). Every agent's
`NOTES.md` says the host only loads, configures and feeds data and computes
nothing the protocol needs; the transcripts agree. **Real sigrok-cli:** every attempt PASS on every required judge ([sigrok run 47897966685](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47897966685)). **Official result: 10 of 10 pass**, none with host help. On the chip's RTL, flexray does not pass: its host program refills the TX FIFO faster than the real SPI port allows (see [Rule 8: reruns on the RTL](#rule-8-reruns-on-the-rtl)); the official grade is unchanged under the published rules. Disagreements between the required judges: none. The required judges are the
stand-in, Ubuntu's sigrok-cli with the pinned decoders and sigrok-cli 0.7.2 at
the pinned commit. Ubuntu's older packaged decoders (report only, not counted)
say FAIL on sle44xx, ir_sirc and xy2-100 and PASS on the other seven; their
annotations differ from the pinned decoders on those three and on flexray (see
[results2/results.md](results2/results.md) and the run's report).

What the agents found unclear in the manual (from each `NOTES.md`): which
side-set bit drives which pin (tdm_audio, xy2-100; both assumed bit k drives
`SIDE_BASE + k`, which the passing traces confirm); that the CRC unit can make
an XOR checksum (polynomial x^8 + 1), which isa.md 2.3 does not mention
(maple_bus, em4305), or a parity bit as a 1-bit CRC (xy2-100); whether an explicit `pull`
restarts the output count (ir_sirc, isa.md 2.4); that the assembler rejects
a `jmp` to another page (flexray; programming.md does not say "use `ljmp`");
how a flag set by one engine and cleared by another in the same clock
interact (em4305, isa.md 3); the delay field's 4-bit limit with side-set
(sle44xx); and that `HostApi.send` gives up after 100,000 status reads, too
few for slow protocols, so four agents polled STATUS themselves (ir_sirc,
ir_rc6, t55xx, dsi).
Several agents (ir_rc6, t55xx) said the sigrok decoder, not the chip or
manual, was the hard part. Each agent's full notes are in
`stranger/<protocol>/NOTES.md`.

**Against the prediction** ([PREDICTION2.md](PREDICTION2.md), committed
before the draw: "7 to 10, most likely 8 or 9"): FlexRay, named there as
hard and most likely to need host help, passed with both CRCs made on the
chip (the 24-bit frame CRC by engine 0's CRC unit, the 11-bit header CRC by
engine 1's). maple_bus, named as medium risk, made its XOR checksum on the
chip with the CRC unit.

Rerunning the passing programs on the RTL and the FPGA (rule 8) is a
separate step: the RTL and gate-level reruns are reported below under
"Rule 8: reruns on the RTL"; the FPGA rerun is Round 6 ([ROUND6-BOARD-RESULTS.md](ROUND6-BOARD-RESULTS.md)).

## Rule 8: reruns on the RTL

**Separate from the official grades above, which do not change.** Rule 8
promised that passing programs would be rerun on the RTL in simulation and
on the FPGA board. Until 2026-12-07 evening only the reference model had
run them. This section reports the RTL and gate-level reruns; the FPGA
board rerun is Round 6 ([ROUND6-BOARD-RESULTS.md](ROUND6-BOARD-RESULTS.md)).

**How.** [test/test_stranger_rtl.py](../test/test_stranger_rtl.py) runs each
`attempt.py`, unchanged, on the full chip (`tb.v`) with the judge's random
generator and seed (`judge.py`'s `beacon_for`). Every host access, program
load included, goes over the SPI host port bit by bit at the fastest clock
the manual allows (SCK = clk/8), as on a board. The pins are recorded every
clock, exactly as the judge records them, and:

1. **Lockstep with the reference model** (RTL). The Python model is clocked
   beside the RTL, fed every clock with the same input pins and the same
   host bus operation that the RTL's SPI slave hands its core. Every clock,
   the RTL's output pins and output enables must equal the model's, and on
   every host read the read data must match. (The model has no SPI slave,
   so it is given the slave's output; a fault in the slave would show in the
   verdict below.) A self-test flips one model pin at a chosen clock
   (`STRANGER_SELFTEST`) and the check catches it at that clock.
2. **The verdict**: the stand-in sigrok decoder decodes the RTL's trace by
   judge.py's rule.
3. **Gate level**: the same attempt on the netlist of gds run
   [47723215536](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)
   (commit `9cb8030`, an earlier netlist: `src/` has changed since, the pad
   fix included, so this is not the submitted netlist, which is gds run
   48342849016), Icarus,
   functional cell models without delays, SRAM macros' vendor model. Its
   pins are compared with the RTL's trace clock for clock, and decoded.
   **Capped at 1,000,000 clocks**: attempts longer than that are compared
   and decoded on their first million clocks only (marked *prefix* below).

Run with `python3 test/stranger_rtl.py test1 test2` (Verilator; `--gates
--sim icarus --cap 1000000` for gate level). CI:
[stranger-rtl.yaml](../.github/workflows/stranger-rtl.yaml), one job per
attempt (test 1, test 2 and test 1's v5 run), weekly and on changes to the
chip, model or attempts; it fails if the RTL ever differs from the model,
the gate level from the RTL, or a verdict from
[rule8-verdicts.txt](rule8-verdicts.txt). The numbers
below are from the same harness run locally (Verilator 5.052, Icarus 12.0)
on commit `9710d38`; CI checks them against the same file, most recently
on `65634bd`, before the last pad fix
([48221258774](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48221258774)).

### Results

**The RTL equals the reference model on every clock of every attempt: 30
of 30** (test 1's ten, test 2's ten, test 1's v5 run's ten), 100.6 million
clocks compared in all, with no difference in any pin or any host read.
**The gate-level netlist equals the RTL on every clock compared: 30 of
30**, on that earlier netlist (23 attempts in full, 7 on their first million
clocks; in 5 of those 7 no message completes inside the cap). No chip or
model bug was found.

**The decoder's verdict on the chip's trace: 18 of 20 official attempts
PASS** (and 10 of 10 in the v5 run). The two that fail, test 1's `lfast` and
test 2's `flexray`, fail identically on the RTL, on the gate level and on
the model given the same host traffic. The cause is the host, not the chip:

- Both attempts feed the transmit FIFO from the host, one SPI write per
  FIFO word, while the protocol runs. The judge's model bench does a host
  write in 1 clock; over SPI a write takes about 200 clocks. lfast drains a
  16-bit word every 160 clocks (10 clocks per bit), FlexRay a byte every 50
  (two BSS bits plus 8 data bits at 5 clocks per bit), so a two-byte FIFO
  word every 100. Over SPI the FIFO runs dry in the middle of frames,
  and the decoder sees broken frames (lfast: 144 texts of 192, 58
  warnings; FlexRay: 610 texts where 296 were expected, none in place).
- Checked on the model alone, by padding each host access of the model
  bench with idle clocks: lfast passes up to +100 clocks per access and
  fails from +150; FlexRay passes at +50 and fails from +100
  ([test/stranger_slowhost.py](../test/stranger_slowhost.py)). The manual's limit is SCK = clk/8,
  so no SPI host can feed either attempt as written.
- The v5 run's lfast attempt (another agent, same protocol) passes on the
  chip; it makes no host reads at all.

So the stand-in judge of tests 1 and 2 was more generous than the chip on
one point: its host is about 200 times faster than any real host can be.
That does not change the official grades (the rules judged on the model),
but on the chip two of the twenty official passes do not hold up as
written. The receive-test draft ([RECEIVE-PLAN.md](RECEIVE-PLAN.md)) makes
the RTL rerun part of the verdict for this reason.

| attempt | RTL = model, every clock | decoder on the RTL trace | gate level = RTL | decoder on the gate-level trace | RTL clocks |
|---|---|---|---|---|---|
| test 1: `swim` | yes, 3,728 reads | PASS, 60/60 | yes, 412,865 clocks | PASS, 60/60 | 412,865 |
| test 1: `cec` | yes, 370,634 reads | PASS, 4/4 | yes, 1,000,007 clocks (prefix) | prefix: 0 of 4 texts in the cap, all right | 38,217,927 |
| test 1: `aud` | yes, 30 reads | PASS, 24/24 | yes, 22,807 clocks | PASS, 24/24 | 22,807 |
| test 1: `lfast` | yes, 68 reads | FAIL, 144/192, 58 warnings | yes, 36,403 clocks | FAIL, 144/192, 58 warnings | 36,403 |
| test 1: `seven_segment` | yes, 18 reads | PASS, 33/33 | yes, 24,563 clocks | PASS, 33/33 | 24,563 |
| test 1: `usb_power_delivery` | yes, 3,786 reads | PASS, 8/8 | yes, 505,379 clocks | PASS, 8/8 | 505,379 |
| test 1: `morse` | yes, 1,428 reads | PASS, 18/18 | yes, 175,131 clocks | PASS, 18/18 | 175,131 |
| test 1: `rc_encode` | yes, 342 reads | PASS, 10/10 | yes, 60,489 clocks | PASS, 10/10 | 60,489 |
| test 1: `sda2506` | yes, 250 reads | PASS, 24/24 | yes, 44,723 clocks | PASS, 24/24 | 44,723 |
| test 1: `microwire` | yes, 26 reads | PASS, 288/288 | yes, 23,423 clocks | PASS, 288/288 | 23,423 |
| test 2: `sle44xx` | yes, 2,576 reads | PASS, 12/12 | yes, 334,987 clocks | PASS, 12/12 | 334,987 |
| test 2: `em4305` | yes, 49,330 reads | PASS, 34/34 | yes, 1,000,007 clocks (prefix) | prefix: 4 of 34 texts in the cap, all right | 5,833,639 |
| test 2: `ir_sirc` | yes, 1,198 reads | PASS, 7/7 | yes, 1,008,563 clocks (prefix) | prefix: 0 of 7 texts in the cap, all right | 14,231,783 |
| test 2: `ir_rc6` | yes, 4,478 reads | PASS, 8/8 | yes, 1,002,939 clocks (prefix) | prefix: 0 of 8 texts in the cap, all right | 13,661,767 |
| test 2: `tdm_audio` | yes, 20 reads | PASS, 40/40 | yes, 14,711 clocks | PASS, 40/40 | 14,711 |
| test 2: `t55xx` | yes, 5,502 reads | PASS, 8/8 | yes, 1,001,527 clocks (prefix) | prefix: 0 of 8 texts in the cap, all right | 13,791,523 |
| test 2: `maple_bus` | yes, 46 reads | PASS, 24/24 | yes, 41,221 clocks | PASS, 24/24 | 41,221 |
| test 2: `xy2-100` | yes, 50 reads | PASS, 24/24 | yes, 23,735 clocks | PASS, 24/24 | 23,735 |
| test 2: `flexray` | yes, 110 reads | FAIL, 610/296 | yes, 77,887 clocks | FAIL, 610/296 | 77,887 |
| test 2: `dsi` | yes, 16 reads | PASS, 16/16 | yes, 1,005,051 clocks (prefix) | prefix: 0 of 16 texts in the cap, all right | 10,458,215 |
| test 1, v5 run: `swim` | yes, 620 reads | PASS, 58/58 | yes, 89,220 clocks | PASS, 58/58 | 89,220 |
| test 1, v5 run: `cec` | yes, 12,398 reads | PASS, 8/8 | yes, 1,000,007 clocks (prefix) | prefix: 5 of 8 texts in the cap, all right | 1,434,639 |
| test 1, v5 run: `aud` | yes, 48 reads | PASS, 40/40 | yes, 29,367 clocks | PASS, 40/40 | 29,367 |
| test 1, v5 run: `lfast` | yes, 0 reads | PASS, 181/181 | yes, 53,543 clocks | PASS, 181/181 | 53,543 |
| test 1, v5 run: `seven_segment` | yes, 178 reads | PASS, 58/58 | yes, 33,947 clocks | PASS, 58/58 | 33,947 |
| test 1, v5 run: `usb_power_delivery` | yes, 518 reads | PASS, 43/43 | yes, 755,459 clocks | PASS, 43/43 | 755,459 |
| test 1, v5 run: `morse` | yes, 384 reads | PASS, 8/8 | yes, 156,311 clocks | PASS, 8/8 | 156,311 |
| test 1, v5 run: `rc_encode` | yes, 0 reads | PASS, 12/12 | yes, 25,295 clocks | PASS, 12/12 | 25,295 |
| test 1, v5 run: `sda2506` | yes, 58 reads | PASS, 16/16 | yes, 20,401 clocks | PASS, 16/16 | 20,401 |
| test 1, v5 run: `microwire` | yes, 34 reads | PASS, 233/233 | yes, 27,539 clocks | PASS, 233/233 | 27,539 |

*RTL clocks* are more than the judge's: every host access takes about 200
clocks over SPI instead of 1. *Prefix*: the gate-level run stopped at the
cap; its pins equal the RTL's for every clock it ran, and the texts that
fit in it decoded correctly (for most of the long attempts none fits: the
first message ends after the first million clocks, so those gate-level
runs check pins, not texts). Per-attempt results (JSON, with the expected
texts) are in [results-rule8/](results-rule8/).
