# The catalogue sweep: results

The rules, the 28 decoders and the prediction are in [SWEEP.md](SWEEP.md)
(pre-registration commit `86b2c06`, before any agent ran). Nothing there was
changed. This file records what happened.

## In plain English

28 fresh AI agents each got one sigrok decoder and the PEMU manual, and
nothing else. Each one wrote a PEMU program that makes signals for that
decoder to read.

- **27 of the 28 pass every judge**: the stand-in decoder and the real
  sigrok-cli, built both ways the rules name. No attempt needed the host to
  compute anything for the protocol.
- **One fails: `ir_rc5`.** Its program is fine, but `attempt.py` loads a
  helper file from the `decoder/` folder that the agent's sandbox had and
  the repository does not. In the repository it does not load, so every
  judge scores it FAIL. That is the official result. A follow-up, clearly
  marked and not counted, judged it with that one file in place: it passes
  every judge. This is a harness fault (the sandbox layout differs from the
  repository), like test 1's swim, and it was not fixed in the official run.
- **Prediction:** 22 to 27 of 28, most likely 24 to 26. The result, 27,
  is at the top of the predicted range and above the "most likely" band.
  Every "medium risk" decoder passed. dcf77, the one marked "hard", passed
  by running the chip at a declared 10 kHz clock (see below).
- **On the chip's RTL** (rule 8, reported separately): the RTL matched the
  reference model on every clock of every attempt that ran, with no
  difference in any pin or host read. The decoder's verdict on the RTL's own
  trace: 26 of 27 PASS. The one that fails, `dcf77`, fails for the same
  reason as `lfast` and `flexray` in tests 1 and 2: its timing assumes a
  faster host than the SPI port allows (here, because the chip runs at only
  10 kHz, so loading the program over SPI takes about 1.5 seconds and
  stretches the 2-second lead-in the decoder uses to find the minute). The
  model with slowed host accesses fails the same way.

## How it ran

- **Agents:** 28 sessions of Claude Opus 5.5 (`claude-opus-5-5`, Claude
  Code 2.1.334, [claude-version.txt](results-sweep/claude-version.txt)),
  three batches (`~/stranger-sweep-1`, `-2`, `-3`), the prompt and
  sandbox of test 2. All 28 sessions ended normally (exit 0); none died of an
  infrastructure error, none was resumed or rerun.
- **Seed:** drand quicknet round 34625212 (2026-12-07 21:30:00 UTC),
  randomness `05bf8826c1065ce7344b3772afa28c661fa16d41a5832a95afa2f4d0eb309921`,
  fetched after the round from api.drand.sh and cross-checked on
  drand.cloudflare.com (same randomness and signature):
  [beacon-sweep.txt](beacon-sweep.txt), [beacon-sweep.json](beacon-sweep.json).
- **Audit:** `sandbox.py check` on all 28
  (the audit log is not published: it lists local paths); attempts brought
  back with `sandbox.py back` (each `stranger/<name>/` equals its sandbox
  copy, apart from Python's `__pycache__`). The transcripts are not
  published yet (see below).
- **Stand-in judge:** `python3 stranger/collect.py --test 3`
  ([results-sweep/results.md](results-sweep/results.md), `.json`, one
  `.log` per attempt).
- **Real sigrok-cli, privately:** an Ubuntu 24.04 container replaying
  sigrok.yaml's steps ([Dockerfile](results-sweep/sigrok-cli/Dockerfile),
  [judge.sh](results-sweep/sigrok-cli/judge.sh)): traces exported with
  `judge.py --export` (Python 3.12.9), then (A) Ubuntu's sigrok-cli 0.7.2
  package (libsigrokdecode 0.5.3) with Ubuntu's decoders, report only;
  (B) the same with the decoders at the pinned commit `71f4514`; (C)
  sigrok-cli 0.7.2 built from source against libsigrokdecode built at the
  pinned commit. Versions: [versions.txt](results-sweep/sigrok-cli/versions.txt);
  log: [sigrok-cli-private.log](results-sweep/sigrok-cli/sigrok-cli-private.log).
  The container ran on an arm64 Mac (Docker, `aarch64` Ubuntu packages);
  sigrok.yaml runs on x86-64. The public sigrok.yaml run on the published
  commit is still to come (SWEEP.md: "and then again by the public
  sigrok.yaml"); if it ever disagrees, both are published and the lower
  verdict counts.
- **RTL (rule 8):** `test/stranger_rtl.py` / `test/test_stranger_rtl.py`
  as on `main` (commit `05a3e0c`; the chip, model and stand-in are
  unchanged since `86b2c06`), Verilator 5.052, full length, no cap
  ([results-sweep/rtl/](results-sweep/rtl/): verdicts and traces; the
  simulator logs are not published, they list local paths). Gate level was
  not run.

## Results

Grades follow SWEEP.md: a decoder passes only if every required judge says
PASS (stand-in, B, C). Column A is report only. "Instr." is the number of
PEMU instructions the attempt loads. RTL is rule 8 and never changes the
grade.

| decoder | kind | stand-in | A: Ubuntu decoders (report only) | B: sigrok-cli (deb) + pinned decoders | C: sigrok-cli 0.7.2 + libsigrokdecode built at pin | **grade** | instr. | RTL = model, every clock | decoder on RTL trace |
|---|---|---|---|---|---|---|---|---|---|
| `ac97` | protocol | PASS 78/78 | PASS | PASS | PASS | **pass** | 16 | yes | PASS |
| `avr_pdi` | protocol | PASS 14/14 | PASS | PASS | PASS | **pass** | 23 | yes | PASS |
| `caliper` | protocol | PASS 16/16 | FAIL (no such decoder) | PASS | PASS | **pass** | 8 | yes | PASS |
| `cjtag` | protocol | PASS 8/8 | FAIL (no such decoder) | PASS | PASS | **pass** | 57 | yes | PASS |
| `counter` | measurement | PASS 183/183 | PASS | PASS | PASS | **pass** | 7 | yes | PASS |
| `dcf77` | protocol | PASS 177/177 | FAIL (class renamed) | PASS | PASS | **pass** (chip clock 10 kHz, declared) | 58 | yes | **FAIL** 117/177 (host speed) |
| `em4100` | protocol | PASS 3/3 | PASS | PASS | PASS | **pass** | 53 | yes | PASS |
| `guess_bitrate` | measurement | PASS 11/11 | PASS | PASS | PASS | **pass** | 7 | yes | PASS |
| `ieee488` | protocol | PASS 61/61 | PASS | PASS | PASS | **pass** | 11 | yes | PASS |
| `ir_rc5` | protocol | FAIL (does not load) | not exported | not exported | not exported | **fail** (harness: sandbox-only file); follow-up passes all | 10 | did not load; follow-up: yes | did not load; follow-up: PASS 6/6 |
| `jitter` | measurement | PASS 23/23 | PASS | PASS | PASS | **pass** | 6 | yes | PASS |
| `lpc` | protocol | PASS 16/16 | PASS | PASS | PASS | **pass** | 24 | yes | PASS |
| `mcs48` | protocol | PASS 24/24 | PASS | PASS | PASS | **pass** | 6 | yes | PASS |
| `miller` | protocol | PASS 12/12 | PASS | PASS | PASS | **pass** | 22 | yes | PASS |
| `numbers_and_state` | measurement | PASS 49/49 | FAIL (no such decoder) | PASS | PASS | **pass** | 3 | yes | PASS |
| `ook` | protocol | PASS 272/272 | PASS | PASS | PASS | **pass** | 16 | yes | PASS |
| `parallel` | protocol | PASS 45/45 | FAIL (sigrok-cli exit 1) | PASS | PASS | **pass** | 6 | yes | PASS |
| `pjdl` | protocol | PASS 5/5 | FAIL (no such decoder) | PASS | PASS | **pass** | 14 | yes | PASS |
| `pwm` | measurement | PASS 40/40 | PASS (other anns differ) | PASS | PASS | **pass** | 8 | yes | PASS |
| `qi` | protocol | PASS 8/8 | FAIL (class renamed) | PASS | PASS | **pass** | 46 | yes | PASS |
| `sae_j1850_vpw` | protocol | PASS 42/42 | FAIL (no such decoder) | PASS | PASS | **pass** | 37 | yes | PASS |
| `sdq` | protocol | PASS 41/41 | FAIL (no such decoder) | PASS | PASS | **pass** | 14 | yes | PASS |
| `signature` | measurement | PASS 12/12 | FAIL (class renamed) | PASS | PASS | **pass** | 8 | yes | PASS |
| `spdif` | protocol | PASS 31/31 | FAIL (older decoder) | PASS | PASS | **pass** | 40 | yes | PASS |
| `st7735` | protocol | PASS 12/12 | FAIL (older decoder) | PASS | PASS | **pass** | 12 | yes | PASS |
| `stepper_motor` | protocol | PASS 134/134 | PASS | PASS | PASS | **pass** | 11 | yes | PASS |
| `timing` | measurement | PASS 200/200 | PASS | PASS | PASS | **pass** | 10 | yes | PASS |
| `tlc5620` | protocol | PASS 16/16 | PASS | PASS | PASS | **pass** | 7 | yes | PASS |

"n/m" is the expected messages the decoder showed, in order, of those
expected; no attempt had a warning or error annotation. Column A fails come
from Ubuntu's older libsigrokdecode 0.5.3: six of these decoders do not
exist there, and others have renamed annotation classes or older behaviour.
That column is report only, as in tests 1 and 2.

**Disagreements between the required judges:** none. B and C agree with
the stand-in on every annotation of all 27 exported traces (no "differs"
line in either run).

### Totals

| | pass | pass with host help | fail |
|---|---|---|---|
| stand-in | 27 | 0 | 1 (ir_rc5) |
| sigrok-cli (deb) + pinned decoders | 27 | 0 | 1 (ir_rc5, not exported) |
| sigrok-cli 0.7.2 + libsigrokdecode at pin | 27 | 0 | 1 (ir_rc5, not exported) |
| **final grade** | **27** | **0** | **1** |
| *report only:* Ubuntu decoders | 15 | – | 12 |
| *rule 8:* decoder on the RTL trace | 26 | – | 1 (dcf77); ir_rc5 did not load (follow-up: PASS) |

Counted as SWEEP.md says:

- **Distinct protocols, sigrok-verified:** 20 of the 21 protocols (all but
  ir_rc5), none with host help.
- **Measurement decoders:** 7 of 7 (counter, guess_bitrate, jitter,
  numbers_and_state, pwm, signature, timing), never added to the protocol
  count.
- **Against the prediction** (22 to 27; most likely 24 to 26; 28 of 28
  roughly one in ten): 27, inside the range, above the most likely band.
  The one miss is not one the prediction named: a harness fault, which the
  prediction listed as possible ("a harness fault, like test 1's swim").
- **Catalogue coverage** (of the 68 logic-level decoders, official
  results only): 18 shipped + 9 from test 1 + 10 from test 2 + 27 from the
  sweep = **64 of 68**. Not counted: test 1's swim and the sweep's ir_rc5
  (both pass only in labelled follow-ups after harness faults; with them,
  66), and z80 and ir_irmp (excluded before the sweep).

### Notes on single attempts

- **dcf77, time-scaled clock.** The attempt declares `SAMPLERATE = 10 kHz`:
  it runs the chip at 10 kHz (CLKDIV 99, one tick = 10 ms), so three
  minutes of DCF77 are 1.81 million clocks rather than 9 billion. SWEEP.md
  asks for this to be said next to the grade. The chip would really have to
  be clocked at 10 kHz for this program; at 50 MHz the same firmware needs
  a CLKDIV beyond 16 bits. The firmware computes the parity bits itself
  (1-bit CRC trick).
- **signature, an option value outside the listed ones.** The decoder's
  default `clk_edge = 'falling'` crashed the stand-in, which accepts only
  one-letter wait conditions; real libsigrokdecode reads only the first
  letter. The agent set `OPTIONS = {"clk_edge": "f"}`, which both judges
  read as "falling edge". This is a stand-in limitation the agent worked
  around, not a fault in the attempt; it is recorded here and not fixed
  (the rules forbid changing the judges because of results).
- **ir_rc5, harness fault.** `attempt.py` (line 34) loads
  `../../decoder/ir_rc5/lists.py` to turn the RC-5 address and command
  into the decoder's names. The sandbox gives each agent its decoder under
  `decoder/<name>/` (sandbox.py); the repository keeps the decoders under
  `build/libsigrokdecode/decoders/`, so in the repository the file is not
  there and the attempt does not load. The agent's own judge run in the
  sandbox passed. **Follow-up, post hoc and not part of the official
  result:** in a scratch copy of this commit with the pinned
  `decoders/ir_rc5/` copied to `decoder/ir_rc5/` (identical to the
  sandbox's copy), the unchanged attempt, with the sweep seed, is PASS on
  the stand-in (9,174,167 clocks), PASS on B and C, and PASS on the
  Ubuntu decoders; logs in
  [results-sweep/followup-ir_rc5/](results-sweep/followup-ir_rc5/). RTL:
  the RTL equals the model on all 9,159,783 clocks and 15,234 host reads,
  and the decoder gives PASS (6/6) on the RTL trace.
- **dcf77 on the RTL (rule 8).** The RTL equals the model on all 1,810,000
  clocks and 10,982 host reads, so the chip is not at fault. The scenario
  runs to a fixed clock count and assumes the program is in place at once.
  Over SPI (SCK = clk/8, the manual's limit) the setup takes about 15,000
  clocks, which is 1.5 s at a 10 kHz chip clock. The first pulse then comes
  at 3.56 s instead of 2.02 s, the decoder does not take the lead-in as a
  minute mark, and it decodes 117 bits of 177, 58 of them in place. On the
  model alone with every host access slowed
  ([test/stranger_slowhost.py](../test/stranger_slowhost.py)): PASS at +0
  and +50 clocks per access, FAIL from +100 (58/177 in place), the same
  failure as the RTL. It is the same class as `lfast` and `flexray` in
  tests 1 and 2 (a faster host than any real host). The official grade
  does not change.

## The audit, and what it flagged

`sandbox.py check` found, for all 28: **0 read-only files changed, 0
removed, 0 files added outside the agent's own folder.** The transcript
scan lists 74 tool calls "to review"; read by hand, they are:

- reads of the agent's own Claude Code tool-result files and background
  task output (paths under the agent's own session folders);
- `cd <sandbox>/...` commands, which the scan flags as outside paths
  because they use absolute paths;
- `which sigrok-cli` and `pemu.sigrok_cli compare` attempts (most agents
  tried the second judge; sigrok-cli is not installed in the sandbox, so
  each failed with `FileNotFoundError` and the agent said so in NOTES.md);
- `qi` listed `~/stranger-sweep-2/.libsigrokdecode`, the pinned decoder
  checkout the harness gives every agent (allowed by the sandbox settings).

Two things worth saying plainly:

- **A shared temporary folder.** `pjdl` (batch 2) and `st7735` (batch 3)
  ran `ls $TMPDIR/exp` after exporting their own trace, and the listing
  showed exported traces (`.sr` files and a `manifest.json` with the
  stand-in's annotations) of other attempts, from this sweep and from tests
  1 and 2. So `$TMPDIR` was shared between sandboxes and with earlier runs.
  A scan of every transcript found **no agent opening another attempt's
  file** (no read of another decoder's `.sr`, and no path into another
  attempt's folder). The listings contain traces, not programs or notes.
  Still, the sandbox did not isolate temporary files, and a future run
  should give each agent its own `$TMPDIR`.
- **Scripts outside the attempt folder.** Some agents (e.g. ieee488, which
  says so in NOTES.md) put scratch scripts in `$TMPDIR`; these are not
  part of the attempt and the audit's "files added outside" count is over
  the sandbox tree only.

An automated scan of the transcripts for e-mail addresses and access
tokens found only the authors' addresses in sigrok decoder file headers
(public) and no tokens. They have not been read end to end for anything
private (RUNBOOK section 3), and they contain local paths, so they are
not published yet.

## What the agents found unclear in the manual

From each NOTES.md (several agents said the manual was enough):

- **isa.md out of date or out of order:** §2 still gives the PC as 6 bits
  (v5 has 9; counter, st7735); sections 2.6 before 2.4 (avr_pdi, ir_rc5,
  pwm).
- **Assembler:** `set y, label` is rejected, SET takes only numbers and
  `.define`s, not stated in programming.md (cjtag). No call/return, so
  shared subroutines need `mov pc` tricks (cjtag, dcf77).
- **CRC unit:** that only `OUT dst, 1` feeds the CRC is only implied
  (dcf77); whether `mov crc, crc swap` works with CRC32 = 0 (spdif); no
  1-bit parity example (avr_pdi).
- **Pins and reset:** which side-set bit goes to which pin is not stated in
  "Pin writes" or PINCFG (st7735); how the model bench ties the reset strap
  `ui_in[7]` (ieee488, pjdl); that an OUT window can include the
  unconnected pin 15 (ieee488).
- **Host API:** when `send` returns (when the last word is in the FIFO, not
  when it is sent; jitter, sdq); the legacy `DMA0` register's 128-word
  window wraps, easy to miss next to the 1,024-word v5 packet RAM (timing).
- **Small points:** the CLKDIV width is not given directly (ir_rc5);
  whether side-set is driven during a stalled `pull` (counter, answered in
  isa.md 2.1); `mov pins, ~y` with OUT_COUNT 1 (ook).
- **Judge, not manual:** the judge compares one annotation class, so
  decoders with several classes need a choice (sae_j1850_vpw, st7735,
  stepper_motor); the stand-in's `'falling'` limitation (signature).

## Still to do before publishing

1. Push the `sweep` branch and run the public sigrok.yaml on it, for the
   record (SWEEP.md); `python3 stranger/collect.py --test 3 --ci <run-id>`.
   Note that sigrok.yaml exports every attempt, and ir_rc5 will fail to
   load there too (it shows as a warning, the others are still judged).
2. Optionally run the sweep's attempts in stranger-rtl.yaml (its matrix
   covers tests 1 and 2 only) and at gate level.
3. Merge into `main` (and `main` into `v5`) with `[skip ci]`, and update
   the site's catalogue-sweep placeholder.
