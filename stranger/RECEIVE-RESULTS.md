# Receive round: results

Pre-registration: [RECEIVE-PREREG.md](RECEIVE-PREREG.md). This file records
what happened. **Status: complete. 8 of 8 drawn decoders pass under the pre-registered rule** (prediction: 3 of 8, range 1 to 5). Every verdict, deviation and limit is below.

## Record

| when (UTC) | what | commit / reference |
|---|---|---|
| 2026-12-10 16:30 | harness pushed (not the pre-registration) | `9220b874` |
| 2026-12-10 16:32:31 | **pre-registration pushed**, 57 minutes before the draw's round | `71baeea0` |
| 2026-12-10 17:30:22 | the draw (drand quicknet 34706812, four relays agree): microwire, usb_power_delivery, tlc5620, sae_j1850_vpw, st7735, ir_rc5, maple_bus, sda2506; the unattended driver started | `7ee8dae3` |
| 2026-12-10 17:33 to 17:49 | examiner phase: 8 sessions, all ended normally (no `Continue.`); organiser selftest: 8 SELFTEST OK of 8 | `8ab5bc63` |
| 2026-12-10 18:00 to 18:02 | task-sheet reviewer session: 8 sheets, 0 invalid; **seal pushed** | `299e4ac8` |
| 2026-12-10 18:02 | programmer phase started (after the seal was on origin) | driver.log |
| 2026-12-10 18:25 | the example on the RTL (receive.yaml job `kit`, run 48596507922 on `4ae28f7d`, queued on GitHub from 16:44): kit tests 30 passed; the example hand-in over SPI on Verilator: **PASS**, 12/12 messages, 72 host reads (limit 304), cocotb test PASS (lockstep with the model and the decoder's verdict on the RTL trace). The job itself ended red for the reason in deviation 3 | run 48596507922 |
| 2026-12-10 18:58:00 to 19:11:53 | everything paused by the owner (deviation 4) | `~/stranger-rx-driver/pause.log` |
| 2026-12-10 18:02 to 19:57 | programmer phase: 8 sessions, all ended normally (no `Continue.`; st7735 ended 19:16:24 and ir_rc5 19:57:42, both including the pause); all 8 hand-ins claim "pass" (st7735 with a stated limit); hand-ins pushed | `0b16d534` |
| 2026-12-10 19:57 to 20:01 | hand-in reviewer session: 8 decoders, 0 host help, 0 breaches; pushed 17 h 58 min before the seed | `4073eaa4` |
| 2026-12-11 14:00:00 | the seed: drand quicknet 34731412, `5ce11dc5...f0347615`, the same on four relays ([beacon-receive.txt](beacon-receive.txt), `results-receive/beacon-receive-*.json`); the first round applied (the review was pushed before it) | `43ed1cf7` |
| 2026-12-11 14:54:49 | model verdicts and corners on the Mac ([model-verdicts.txt](results-receive/model-verdicts.txt), `results-receive/<decoder>.model.json`); pushed, which started the RTL reruns and both sigrok-cli builds | `43ed1cf7` |
| 2026-12-11 | GitHub run [48807536113](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48807536113) (receive.yaml on `43ed1cf7`): kit, 8 RTL jobs, signal export, sigrok-cli (Ubuntu 24.04 package) and sigrok-cli 0.7.2 with libsigrokdecode built at `71f45144`; every job green. The RTL jobs check that `src/` and `sw/pemu/model.py` equal the lock commit `05ab6850` (all 8: identical) | run 48807536113 |
| 2026-12-12 | this file: verdicts, deviation 5, session records, transcripts ([transcripts-receive/](transcripts-receive/)) and the agent-tagged sandbox denials (`results-receive/sandbox-denials-<role>.ndjson`) | this commit |

## Deviations from the pre-registration

Every difference between RECEIVE-PREREG.md and what was done, as it happens.

| # | when (UTC) | what the pre-registration says | what happened | effect on the result |
|---|---|---|---|---|
| 1 | 2026-12-10 16:40, before the draw | "Nothing in this file changes" (the file did not change); the harness was frozen by the pre-registration push | one harness fix after the push, before the draw's randomness existed and before any session: `receive.py` now leaves the organiser's example (`example_uart_rx`) out of the two reviewers' sandboxes and the leak scan, so that the reviewers get the 8 drawn decoders only, as the pre-registration's roles table says | none on any verdict; without it the reviewers would also have been shown the example |
| 2 | 2026-12-10 16:50, before the draw | as 1 | a second harness fix before the draw and before any session: `Playback.attach` (rxcommon.py) now puts the signal's first value on the pins from clock 0. Before, a signal line that idles low showed one clock of high at clock 0 (the bench starts input lines high), which a decoder could read as a pulse. Test added (`test_playback_idle_low_lines_show_no_pulse_at_clock_0`) | none on any verdict; it removes a possible false "no valid test" for idle-low signals |
| 3 | 2026-12-10 19:15, after the seal, before any hand-in was copied back and before the seed | the harness was frozen by the pre-registration push | a fix to the CI workflow only (`.github/workflows/receive.yaml`): the per-hand-in counts file (`<decoder>.rx.json`) was written into the folder whose `*.json` files `test/stranger_rtl.py --table` reads, so the table step raised (KeyError) after the RTL test itself had passed, and the `kit` job ended red. The counts now go to `out/rx/`. No file that any session gets, and nothing in the kit or the judge, changed | none on any verdict; without it the RTL jobs' summary tables would have failed |
| 4 | 2026-12-10 18:58:00 to 19:11:53 | sessions run unattended; "pause and resume with receive_pause.sh (each use is published)" | the owner paused everything on the Mac for 13 min 53 s. The driver and its sessions were stopped with `stranger/receive_pause.sh pause` (SIGSTOP) and continued with `resume` (SIGCONT); four simulator processes the script's process search missed (pids 55478, 55490, 57160, 57429: `run_receive.py` runs started by the ir_rc5 programmer) were stopped five seconds later and continued by hand at the same moment as the rest. Two programmer sessions were running and were frozen for that time: **st7735** and **ir_rc5** (both started 18:33:52). maple_bus and sda2506 had already ended (18:44:25, 18:47:49), as had the first four. No session was restarted, given input, or changed; the exact lines are in `~/stranger-rx-driver/pause.log` | the two sessions' wall times include the pause. If either ends without a successful final result, the one `Continue.` of the pre-registration applies and is published as for any infrastructure error |
| 5 | 2026-12-10 19:51:01 to 2026-12-11 12:50:31 | as 4 | four further uses of `receive_pause.sh`, found in `~/stranger-rx-driver/pause.log` while closing the round and not recorded here until now: **19:51:01 to 19:57:27** (6 min 26 s; the ir_rc5 programmer session, still running, was frozen, so it was paused twice in all; it ended normally at 19:57:42); **20:00:20 to 20:01:17** (57 s; the hand-in reviewer session was frozen; it ended normally at 20:01:17); **20:02:46 to 20:03:21** (35 s; only the driver, waiting for the seed); **2026-12-11 09:58:18 to 12:50:31** (2 h 52 min; only the driver, waiting for the seed, which was published at 14:00). No session was restarted, given input or changed | none on any verdict: a frozen session gets nothing and loses nothing but wall time. The ir_rc5 programmer's wall time (83.8 min) includes 20 min 19 s of pauses, st7735's (42.5 min) 13 min 53 s, the reviewer's (3.5 min) 57 s |

## Verdicts

Seed: drand quicknet round 34731412, randomness
`5ce11dc50aa7439f0f669e6ee3224344afea5a63df84dfba2b1e6f41f0347615`
(four relays agree). Every message and every timing draw below comes from
`random.Random("<decoder>-rx:<that randomness>")`, which no session saw.

### The counted result

**8 of 8 pass** under the pre-registered rule: for each drawn decoder the
hidden test is valid, the one hand-in returned exactly the messages sent and
kept the host rule on the model and on the RTL, the RTL equalled the model on
every clock, the signal was proven by the stand-in and by both sigrok-cli
builds, the reviewer found no host help and the audit found no breach.

The prediction, written before the draw, was **3 of 8 (range 1 to 5)**. The
result is outside the predicted range. None of the predicted losses happened:
0 examiner or generator faults, 0 receivers that lost messages on the hidden
timing, 0 that lost data on the RTL's slow SPI host, 0 "pass with host help",
0 "does not fit", 0 breaches. Raw count (breaches included) is the same, 8 of 8.

### Per decoder

Model: `receive.py judge` on the Mac at the seed ([model-verdicts.txt](results-receive/model-verdicts.txt));
"verdict" is the judged signal, the corners are reported only. RTL and
sigrok-cli: [run 48807536113](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48807536113),
artefacts `receive-rtl-<decoder>` (the `.rtl.json` and `rx/<decoder>.rx.json`),
`receive-sigrok-apt` and `receive-sigrok-source`. Reads and writes are host
accesses during `receive()` against the pre-registered limits (4 W + 64 and
W + 16). All signals at 50 MHz, one sample per clock.

| decoder | messages | model verdict | model corners (reported) | RTL (Verilator, host over SPI) | RTL = model | signal: stand-in / sigrok-cli apt / sigrok-cli source | host help, audit (review.md) | attempts | firmware (assembled) | grade |
|---|---|---|---|---|---|---|---|---|---|---|
| microwire | 12 | PASS 12/12, reads 149/388, writes 0/97 | fast, slow: 12/12 each | PASS 12/12, reads 147/388, writes 0/97; decoder on the RTL trace 220/220 texts, 0 warnings | yes, 1,400,001 clocks, 294 reads | PASS / PASS / PASS | none; routine entries only | 1 (no `Continue.`) | 24 words, 1 engine | **pass** |
| usb_power_delivery | 14 | PASS 14/14, reads 105/840, writes 1/210 | fast, slow: 14/14 each | PASS 14/14, reads 105/840, writes 1/210; 430/430 texts, 0 warnings | yes, 771,407 clocks, 107 reads | PASS / PASS / PASS | none (the host names the firmware's SOP index: formatting, reviewer's ruling); routine | 1 | 444 words, 1 engine (346 instruction words, the rest unreachable page padding, per its NOTES.md) | **pass** |
| tlc5620 | 12 | PASS 12/12, reads 13/352, writes 1/88 | fast, slow, narrow_high, narrow_low: 12/12 each | PASS 12/12, reads 13/352, writes 1/88; 12/12 texts, 0 warnings | yes, 95,345 clocks, 26 reads | PASS / PASS / PASS | none; routine | 1 | 8 words, 1 engine | **pass** |
| sae_j1850_vpw | 12 | PASS 12/12, reads 199/608, writes 0/152 | fast, slow, narrow, skew: 12/12 each | PASS 12/12, reads 198/608, writes 0/152; 100/100 texts, 0 warnings | yes, 4,325,691 clocks, 396 reads | PASS / PASS / PASS | none; a denied `cat` of its own task output (P2, not a breach) | 1 (see note 2) | 59 words, 1 engine | **pass** |
| st7735 | 12 | PASS 12/12, reads 324/1,268, writes 37/317 | fast, slow, narrow_high, narrow_low: 12/12 each | PASS 12/12, reads 222/1,268, writes 34/317; 241/241 texts, 0 warnings | yes, 148,555 clocks, 340 reads | PASS / PASS / PASS | none (the host cuts the byte stream at positions engine 1 pushed); in-sandbox entries only | 1 | 64 + 192 words, 2 engines (generated by its `gen_pasm.py`) | **pass** |
| ir_rc5 | 7 (note 1) | PASS 7/7, reads 8/232, writes 1/58 | fast, slow, fast_wide, slow_narrow: 7/7 each | PASS 7/7, reads 8/232, writes 1/58; 14/14 texts, 0 warnings | yes, 36,752,617 clocks, 16 reads | PASS / PASS / PASS | none; `.out` inside the sandbox, a denied `cat` of its own task output, notice paths (P1 to P3, not breaches) | 1 | 36 words, 1 engine | **pass** |
| maple_bus | 12 | PASS 12/12, reads 1,049/6,432, writes 0/1,608 | fast, slow: 12/12 each | PASS 12/12, reads 1,049/6,432, writes 0/1,608; 1,496/1,496 texts, 0 warnings | yes, 571,983 clocks, 1,588 reads | PASS / PASS / PASS | none; routine | 1 | 30 words, 1 engine | **pass** |
| sda2506 | 12 | PASS 12/12, reads 42/372, writes 0/93 | fast, slow: 12/12 each | PASS 12/12, reads 42/372, writes 0/93; 35/35 texts, 0 warnings | yes, 3,737,145 clocks, 84 reads | PASS / PASS / PASS | none (the host names the op from bits the firmware sampled: formatting, reviewer's ruling); routine | 1 | 28 words, 1 engine | **pass** |

No host-rule problem, no listen-only violation ("disturbed" 0) and no clock
limit was hit in any model run, corner or RTL run. Every RTL job ran on
`43ed1cf7`, with `src/` and `sw/pemu/model.py` identical to the lock commit
`05ab6850` (each job's `lock.txt`). Every RTL read count differs a little from
the model's where the host polls by time (the SPI host is slower); the
returned messages are the same.

The organiser's example (`example_uart_rx`, not drawn, not counted) passed
again in the same run: model, RTL and both sigrok-cli builds.

**Notes (facts, not deviations by the organiser).**

1. **ir_rc5 has 7 messages, not 8 to 16.** The pre-registration says 8-16;
   the examiner prompt it links says "about 8-16" and, before lowering the
   50 MHz clock, "fewer (at least 4) or shorter messages". RC-5 frames repeat
   every 64 bit times, so 7 frames at the slow corner fill 39.4 M of the
   40 M clock budget (the examiner's NOTES.md). The selftest passed and the
   task-sheet reviewer found the sheet valid, which is the pre-registered
   test of validity. The ir_rc5 result is on 7 messages.
2. **sae_j1850_vpw's programmer session gave three results.** After its first
   final answer, two of its own background commands finished; Claude Code
   resumed the same session on each notice (no user message, no input from
   anyone), and the agent finished its NOTES.md. This is one session and one
   hand-in, not a `Continue.`.
3. **Audit item T1 (the task-sheet reviewer read its own spill file).** The
   hand-in reviewer asked the organiser to rule. The pre-registration takes
   its breach rules from ROUND3.md, which lists "Claude Code's own records of
   the session (its tool-result and task-output files)" as not a breach. The
   file held RECEIVE-PREREG.md, already in that sandbox. Ruling: not a breach,
   by that rule; the same for the hand-in reviewer's own spill-file reads.
4. **st7735's stated limit.** Its programmer wrote that with almost all
   3,084 possible parameter bytes at the 12.5 MHz minimum timing, the packet
   RAM fills faster than a 220-clock SPI host can drain it. The hidden signal
   did not reach that case; the limit is the programmer's, untested here.

### Sessions

18 sessions, model `claude-opus-5-5`, Claude Code 2.1.341, all ended
normally, none needed a `Continue.`. List-price cost is Claude Code's
`total_cost_usd`; tokens are input (cache reads and writes included) and
output summed over the session's results; wall time from the harness's
`times.txt` (pauses included, deviations 4 and 5). Transcripts, with local
paths and personal details replaced (`scrub_round3.py`), are in
[transcripts-receive/](transcripts-receive/).

| role | decoder | turns | input tokens | output tokens | cost (USD, list) | wall (min) |
|---|---|---|---|---|---|---|
| examiner | microwire | 19 | 572,111 | 34,228 | 1.30 | 6.5 |
| examiner | usb_power_delivery | 24 | 1,108,156 | 40,951 | 1.67 | 7.3 |
| examiner | tlc5620 | 22 | 746,357 | 30,352 | 1.25 | 4.7 |
| examiner | sae_j1850_vpw | 14 | 407,629 | 20,947 | 0.89 | 4.6 |
| examiner | st7735 | 24 | 933,273 | 32,908 | 1.39 | 5.6 |
| examiner | ir_rc5 | 18 | 638,564 | 23,907 | 1.05 | 8.3 |
| examiner | maple_bus | 17 | 548,259 | 27,104 | 1.07 | 4.5 |
| examiner | sda2506 | 15 | 412,047 | 24,916 | 1.00 | 5.4 |
| task-sheet reviewer | all 8 | 9 | 335,761 | 8,150 | 0.66 | 1.3 |
| programmer | microwire | 22 | 1,598,209 | 24,599 | 1.56 | 7.4 |
| programmer | usb_power_delivery | 31 | 3,144,453 | 63,957 | 3.05 | 17.4 |
| programmer | tlc5620 | 14 | 813,846 | 15,697 | 1.13 | 6.3 |
| programmer | sae_j1850_vpw | 27 (3 results, note 2) | 2,055,637 | 31,457 | 1.86 | 31.8 |
| programmer | st7735 | 38 | 5,778,152 | 134,254 | 5.60 | 42.5 |
| programmer | ir_rc5 | 46 | 3,253,408 | 33,319 | 2.18 | 83.8 |
| programmer | maple_bus | 22 | 1,504,036 | 29,563 | 1.68 | 10.6 |
| programmer | sda2506 | 23 | 1,576,803 | 22,214 | 1.47 | 13.9 |
| hand-in reviewer | all 8 | 27 | 2,512,682 | 15,645 | 1.96 | 3.5 |
| **total** | | | | | **30.75** | |

The pre-registration estimated $25 to $45.

**macOS sandbox log** (`results-receive/sandbox-denials-<role>.ndjson`: the
denials tagged by Claude Code as coming from an agent's command; untagged
denials of other processes on the Mac are not published): examiners 5,105,
programmers 298, hand-in reviewer 84, task-sheet reviewer 14. They are git's
reads of the user's global preferences (the stand-in's pin check), zsh's
here-document temp files and the proxy's CA file, the two own-task-output
reads above, one `du` sysctl read, and reads of a Round 5 session's task-output file. The log is
machine-wide and Round 5 ran on the same Mac at the same time; no receive
transcript names that file, so those entries are Round 5's. **No denial
names another receive sandbox, the repository or a decoder checkout.**

**Breaches: 0 of 18 sessions.**

## Limits

- **Same model family throughout.** The examiners, the programmers, both
  reviewers, the organiser's harness and the chip, manual and kit were all
  written by Claude models. A shared misreading of a protocol between the
  examiner's generator and the programmer's receiver is possible.
- **Receive is judged against our own hidden generators and sigrok's
  decoders.** Each signal was written by an examiner from the spec and the
  decoder's source, and proven only by sigrok's decoder (the stand-in and two
  sigrok-cli builds). A misreading that the examiner put in the generator and
  that sigrok shares or tolerates is invisible. No real device or real capture
  was played.
- **What "kit-only" hid, and what it did not.** The programmers did not get
  the decoder, the hidden test or its generator, the judge, sigrok, the
  example programs (the shipped `uart_rx.pasm` and the receive example
  included) or any earlier attempt. They did get the one-page task sheet
  (pins, settings, message format, what the sender puts on the wire and every
  tolerance, written by an examiner who had read the decoder), the manual, the
  assembler and model, and a runner that plays a signal they write and prints
  the host-rule counts, with a `--slow 220` stand-in for the SPI host. The
  protocols' public specifications may be in the model's training data.
- **One hand-in, but a free inner loop.** Each programmer could test its own
  firmware on its own signals as often as it liked inside the session; the
  hidden signal was played once, after the seed.
- **Ideal signals.** Logic levels with timing variation inside each
  protocol's tolerance, no noise, slow edges or glitches. Listen only: no
  replies, acknowledges or handshakes are judged.
- **A sample.** 8 protocols drawn from a pool of 38; ir_rc5 on 7 messages.
  The result is a count with its draw, not a rate for every protocol.
- **Simulation only**: the Python model and the RTL in Verilator, with the
  host over the SPI pins. Nothing here ran on the FPGA board or on silicon.
- **Host help is a judgement.** One reviewer session read every hand-in
  before the seed; its line (naming a firmware-chosen index is formatting, not
  decoding) is in [review.md](results-receive/review.md).
