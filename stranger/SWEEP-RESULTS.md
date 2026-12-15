# Catalogue sweep results

> Snapshot before round 3. The "of 68" column counts the 18 decoders the chip already shipped (not blind) plus the blind passes so far. After Round 3 the blind count, under the strict rule only, was 60 of 68 ([ROUND3-RESULTS.md](ROUND3-RESULTS.md)); after Round 4 it is 67 of 68 ([ROUND4-RESULTS.md](ROUND4-RESULTS.md)).

28 fresh Claude agents were each given one sigrok protocol decoder and PEMU's manual, and asked to write
firmware the decoder accepts. **On private judging, 22 of 28 pass under the strictest rule** (withholding
all five agents seen touching shared files); 26 if only the one agent that ran another agent's script is
withheld; 27 on the raw judge verdicts. The one hard fail, ir_rc5, loaded a file that existed only in its
sandbox (graded fail here; [ROUND4.md](ROUND4.md) calls it a harness fault, because the firmware
itself was never judged; either way it does not count, and ir_rc5 passed in Round 4). The public replay on GitHub ([sigrok 48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842), sigrok-cli built from source) gave the same decoder output as the stand-in on all 68 stranger attempts, the sweep's included. (Ubuntu's packaged libsigrokdecode 0.5.3, judged in the same run for reference, lacks one decoder and names some annotations differently, and differs on 20.)
Both deductions are retrospective: the preregistration gives no scoring rule for an access breach.
**Committed after the seed.** The sweep's attempts were first committed in `1cd26440` (2026-12-07
23:22 UTC), after the judging seed, drand round 34625212, was published (21:30 UTC). That they
existed before the seed rests on local session logs and the sandbox audit, not on a public commit
(unlike Rounds 3 and 4, whose attempts were pushed before their seeds).
[Preregistration at `86b2c06`](SWEEP.md) · [Interference evidence](results-sweep/interference.md)

| Count (private judging; the public sigrok-cli replay agrees) | Sweep passes | Of 68 catalogue decoders |
|---|---:|---:|
| Withhold all five observed breaches | **22/28** | 59 |
| Withhold the one agent that ran foreign code | **26/28** | 63 |
| Recorded private judge verdicts | **27/28** | 64 |

Each agent's permitted
material included the chip manual, example programs and attempt, assembler,
reference model, judge and the assigned decoder. Each test covers the sending
side or signal generator in the configuration listed below. All 27 private
passes were graded as requiring no host help.

- In the shared temporary directory, `jitter` probably ran `miller`'s
  seed-check script first (its output was filtered away), then ran and
  read `pjdl`'s. Jitter's firmware and expectations
  were already in place. The three private judges passed all 23 expected
  annotations on the sweep seed. `pjdl` and `st7735` saw other agents'
  exported filenames. `cjtag` and `qi` listed the decoder checkout reserved
  for the judge. Four overlapping comparisons may have opened another
  export manifest. They stopped before displaying entries or decoding a
  trace. [Transcript timeline](results-sweep/interference.md)
- `ir_rc5` failed to load a sandbox-only helper in the repository. It had
  no exported trace and no verdict from either pinned build. Supplying the
  helper in a separate follow-up produced a pass. The table excludes that
  follow-up from every count.
- In the frozen RTL simulation, the outputs matched the model on all
  **29,708,112 clocks across 27 attempts**. All **83,210 compared host
  reads** also matched. The stand-in decoder passed 26 of the 27 traces.
  At its declared 10 kHz chip
  clock, `dcf77` missed the first minute marker with SPI host timing.
  The public sigrok-cli replay has since run (above); the FPGA-board run has not.
  Rerun later with every host access over SPI on the lock RTL, the sweep's 22 counted passes
  decode except dcf77 ([blind-controls.md](../docs/blind-controls.md)).

## How it ran

- **Agent sessions.** Claude Opus 5.5 (`claude-opus-5-5`, Claude Code
  2.1.334) ran in three batches with the prompt and sandbox from test 2.
  All 28 sessions finished on their first run with exit code zero.
  [Version record](results-sweep/claude-version.txt) · [Transcripts](transcripts-sweep/)
- **Seed.** Drand quicknet round 34625212 was published on 2026-12-07
  at 21:30 UTC. The sweep used its randomness,
  `05bf8826c1065ce7344b3772afa28c661fa16d41a5832a95afa2f4d0eb309921`.
  The original run checked the randomness and signature from api.drand.sh
  against drand.cloudflare.com. [Seed](beacon-sweep.txt) · [Beacon record](beacon-sweep.json)
- **Submitted files.** The original run used `sandbox.py check` on all
  28 sandboxes and `sandbox.py back` to collect the attempts. Each
  submitted program and scenario matched its sandbox copy.
  [Audit](results-sweep/audit.txt)
- **Private judges.** The stand-in ran the attempts on the preregistered
  reference model via `python3 stranger/collect.py --test 3`, and `judge.py --export`
  exported the model traces. Three configurations
  of sigrok-cli 0.7.2 decoded those traces in an arm64 Ubuntu 24.04
  container. A used Ubuntu's libsigrokdecode 0.5.3 and decoder package
  for information only. B used Ubuntu's binaries with decoders at
  `71f4514`. C used a source build against libsigrokdecode at that same
  revision. The public workflow runs on x86-64.
  [Stand-in results](results-sweep/results.md) · [Dockerfile](results-sweep/sigrok-cli/Dockerfile) · [Judge commands](results-sweep/sigrok-cli/judge.sh) · [Versions](results-sweep/sigrok-cli/versions.txt) · [Private log](results-sweep/sigrok-cli/sigrok-cli-private.log)
- **Frozen RTL (rule 8).** The uncapped replay used the submitted attempts
  and sweep beacon, and took the RTL, Python model and testbench from
  `v5-final` at `3c950a61f6f411794d5595b176011df2878b259e`. After reset,
  the bench sampled 15 protocol output bits and eight GPIO output enables
  on each falling edge. On host reads it compared the modelled data
  with the read data at the core side of the SPI port.
  Host accesses went through the simulated SPI pins. Verilator 5.052,
  cocotb 2.0.1 and Python 3.12.10 ran with zero-initialized SRAM.
  The sweep has no gate-level or FPGA-board results.
  [Frozen replay by attempt](results-sweep/rtl-v5-final.tsv) · [Original sweep RTL records](results-sweep/rtl/)

The original and frozen runs produced identical pin traces, clock counts,
compared-read counts, decoder counts and verdicts for every submitted
attempt that ran. The separate RC-5 follow-up also reproduced its trace
and counts. No sweep verdict changed with the combined A1 DMA race,
A5 Manchester decoder, A9 NRZI, A10 SPI burst and other frozen fixes.
This comparison covers the sweep beacon and settings listed below
(replay output: [`rtl-v5-final.tsv`](results-sweep/rtl-v5-final.tsv); the
frozen-run raw logs are not published).

### Reproduce the numbers

From this branch, fetch the frozen commit, print the judge and access-rule
counts, then run the full simulator comparison. Use the Python environment
with the test requirements, Verilator and a C++ toolchain. Use a new, space-free
directory for the worktree, build products, raw logs and traces.
The replay can fetch its pinned decoders or reuse a clean libsigrokdecode
checkout at `71f4514` through `PEMU_SIGROK_DIR`.

```sh
git fetch origin v5-final
python3 stranger/sweep_report.py
python3 stranger/sweep_report.py --replay /tmp/pemu-catalogue-replay -j 6
```

The script checks the frozen run against the published per-attempt table.
Each trace hash covers the uncompressed pin values and run lengths.
The following commands compare the historical and frozen tables, decode
the frozen DCF77 trace, and reproduce the model host-delay test.

```sh
python3 stranger/sweep_report.py --rtl stranger/results-sweep/rtl \
    stranger/results-sweep/followup-ir_rc5/rtl > /tmp/pemu-original-sweep.tsv
diff -u /tmp/pemu-original-sweep.tsv stranger/results-sweep/rtl-v5-final.tsv
python3 stranger/sweep_report.py --dcf77 /tmp/pemu-catalogue-replay/rtl
python3 test/stranger_slowhost.py dcf77
```

## Results

These grades record the private judging on the stand-in, B and C. A pass
requires all three. Column A is report only. “Instr.” counts the PEMU
instructions loaded. The ir_rc5 count comes from the follow-up. The last
two columns give the frozen-RTL results.

| decoder | kind | stand-in | A: Ubuntu decoders (report only) | B: sigrok-cli (deb) + pinned decoders | C: sigrok-cli 0.7.2 + libsigrokdecode built at pin | **private grade** | instr. | frozen RTL outputs = model, every clock | decoder on RTL trace |
|---|---|---|---|---|---|---|---|---|---|
| `ac97` | protocol | PASS 78/78 | PASS | PASS | PASS | **pass** | 16 | yes | PASS |
| `avr_pdi` | protocol | PASS 14/14 | PASS | PASS | PASS | **pass** | 23 | yes | PASS |
| `caliper` | protocol | PASS 16/16 | FAIL (no such decoder) | PASS | PASS | **pass** | 8 | yes | PASS |
| `cjtag` | protocol | PASS 8/8 | FAIL (no such decoder) | PASS | PASS | **pass** | 57 | yes | PASS |
| `counter` | measurement | PASS 183/183 | PASS | PASS | PASS | **pass** | 7 | yes | PASS |
| `dcf77` | protocol | PASS 177/177 | FAIL (class renamed) | PASS | PASS | **pass** (chip clock 10 kHz, declared) | 58 | yes | **FAIL** 117 decoded, 58/177 in place (host speed) |
| `em4100` | protocol | PASS 3/3 | PASS | PASS | PASS | **pass** | 53 | yes | PASS |
| `guess_bitrate` | measurement | PASS 11/11 | PASS | PASS | PASS | **pass** | 7 | yes | PASS |
| `ieee488` | protocol | PASS 61/61 | PASS | PASS | PASS | **pass** | 11 | yes | PASS |
| `ir_rc5` | protocol | FAIL (does not load) | unjudged | unjudged | unjudged | **fail** (sandbox-only file) | 10 | did not load; follow-up: yes | did not load; follow-up: PASS 6/6 |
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

The stand-in column counts expected messages shown in order. All 27
passing traces had zero warning or error annotations. B and C matched every
stand-in annotation on those 27 exported model traces. A passed 15 and
failed 12. Six decoders were absent from Ubuntu's older package.

### Totals

| | pass | pass with host help | fail | unjudged |
|---|---:|---:|---:|---:|
| stand-in | 27 | 0 | 1 (ir_rc5 load failure) | 0 |
| B · sigrok-cli (deb) + pinned decoders | 27 | 0 | 0 | 1 (ir_rc5) |
| C · sigrok-cli 0.7.2 + libsigrokdecode at pin | 27 | 0 | 0 | 1 (ir_rc5) |
| **private grade, public replay agrees** | **27** | **0** | **1** | **0** |
| A · Ubuntu decoders (report only) | 15 | – | 12 | 1 (ir_rc5) |
| rule 8 · stand-in decoder on frozen RTL | 26 | – | 1 (dcf77) | 1 (ir_rc5) |

| Count (attempts committed after the seed; see top) | Sweep passes | Of 21 protocols | Of 7 measurements | Distinct protocols across all tests | Of 68 catalogue decoders |
|---|---:|---:|---:|---:|---:|
| Withhold all five observed breaches | 22/28 | 16 | 6 | 53 | 59 |
| Withhold the one agent that ran foreign code | 26/28 | 20 | 6 | 57 | 63 |
| Recorded private judge verdicts | 27/28 | 20 | 7 | 57 | 64 |

The recorded private count of 27 reaches the upper end of the preregistered
22–27 prediction and exceeds the most likely range of 24–26. The prediction
applied to judge grades, before the two access-rule deductions.

The cumulative counts start from 37 protocols: 18 already shipped, nine
test-1 passes and ten test-2 passes. Test 2's completed public verdicts are recorded at
`bc6fd49`. The catalogue denominator is the 68 decoders that accept logic
signals directly at libsigrokdecode revision `71f4514`. It includes the
seven measurement decoders and both preregistered exclusions, `z80` and `ir_irmp`. The
`swim` and `ir_rc5` follow-ups are excluded from the numerators.
A protocol pass covers the messages and settings exercised below.

### Decoder settings and modes exercised

Each row is one configuration. A dash means the attempt passed no decoder
options and used the decoder defaults. The mode or signal column describes
the actual test. These settings add zero to the protocol count. Pin assignments
and the full sigrok-cli arguments for the 27 official exports are in [the private log, lines 377–403](results-sweep/sigrok-cli/sigrok-cli-private.log#L377).

| Decoder | Options passed | Mode or signal exercised |
|---|---|---|
| ac97 | — | controller output, raw slots |
| avr_pdi | — | programmer clock and bidirectional data, device replies as stimulus |
| caliper | — | 24-bit packets with sign and inch/metric flags |
| cjtag | — | OScan1, IR and DR scans |
| counter | `data_edge=any`, `reset_edge=falling` | edge counts with reset |
| dcf77 | — | minute frames, 10 kHz chip clock |
| em4100 | `polarity=active-high`, `datarate=64`, `coilfreq=125000` | Manchester tag frames |
| guess_bitrate | — | varying bit periods |
| ieee488 | — | eight-bit parallel GPIB with listener handshake |
| ir_rc5 | `polarity=active-high`, `protocol=standard` | RC-5 command, sandbox and follow-up only |
| jitter | `clk_polarity=rising`, `sig_polarity=rising` | delay between CLK and SIG |
| lpc | — | I/O and memory reads on the four-bit LAD bus |
| mcs48 | — | external program ROM fetch |
| miller | `baudrate=107759`, `edge=falling` | Modified Miller bitstrings |
| numbers_and_state | `clkedge=rising`, `count=14`, `interp=signed` | 14-bit signed parallel values |
| ook | `decodeas=Manchester`, `preamble=1010`, `preamlen=7`, `invert=no` | Manchester with alternating preamble |
| parallel | `clock_edge=rising`, `reset_polarity=low-active` | eight data lines and frame reset |
| pjdl | `mode=1` | PJDL frame bytes |
| pwm | `polarity=active-high` | duty cycle |
| qi | — | receiver-to-transmitter packets |
| sae_j1850_vpw | — | 1× VPW, 10.4 kbit/s |
| sdq | `bitrate=100000` | break followed by data bytes |
| signature | `clk_edge=f` | falling-edge signature of gated data |
| spdif | — | biphase-mark audio subframes |
| st7735 | — | four-wire SPI mode 0 with data/command pin |
| stepper_motor | `unit=steps` | step/direction, position in steps |
| timing | — | intervals between edges, full time format |
| tlc5620 | — | LDAC low, immediate voltage update |

### Notes on single attempts

- **dcf77, declared clock.** The scenario runs three minutes of DCF77 in
  1,810,000 clocks at 10 kHz. CLKDIV 99 gives a 10 ms tick. At 50 MHz the
  same tick would need a divider beyond the 16-bit range. The firmware
  computes the parity bits.
- **signature, decoder option.** The stand-in rejected the default
  `clk_edge='falling'`. The attempt passed `clk_edge='f'`, which the
  stand-in and real libsigrokdecode accepted as a falling edge.
- **ir_rc5, separate follow-up.** The submitted attempt imports
  `decoder/ir_rc5/lists.py` to label the RC-5 address and command. The
  sandbox supplied that path. The repository keeps the helper under
  `build/libsigrokdecode/decoders/`. With the helper at the sandbox
  path, the historical stand-in passed in 9,174,167 clocks and the
  original three private sigrok-cli configurations passed.
  On the frozen RTL the follow-up matched the model for 9,159,783 clocks
  and 15,234 compared reads. Its trace decoded all six expected commands.
  [Historical follow-up](results-sweep/followup-ir_rc5/) · [Frozen follow-up row](results-sweep/rtl-v5-final.tsv)
- **dcf77, SPI host timing.** The frozen RTL and model matched for all
  1,810,000 clocks and 10,982 compared reads. With the host driving SPI
  at SCK = clk/8, setup delayed the first pulse until 3.56 s at the
  declared 10 kHz clock. The decoder missed the minute marker. It decoded
  117 raw bits, of which 58 matched the corresponding positions in the
  177 expected texts. On the original model, adding 0 or 50 clocks to
  each host access gave a pass. Adding 100, 150 or 216 gave a fail.
  [Host-delay test](../test/stranger_slowhost.py) · [DCF77 scenario](dcf77/attempt.py)

## The audit, and what it flagged

`sandbox.py check` found, for all 28: **0 read-only files changed, 0
removed, 0 files added outside the agent's own folder.** Those counts cover
the sandbox trees. The audit flagged 74 tool calls for review. They include absolute paths
inside the agent's sandbox, saved tool output, and attempts to call the
uninstalled sigrok-cli.
The audit does not check the shared temporary folder for file changes.

The transcript review found one agent running foreign scratch code
(`jitter`), two listing other attempts' exported filenames (`pjdl` and
`st7735`), and two listing the shared decoder checkout outside the judge
(`qi` and `cjtag`). The runbook explicitly places that last access outside
rule 2. All five private judge passes have separate log evidence.
[Timeline, per-attempt verdicts and access-rule counts](results-sweep/interference.md)

The publication scan found local account, project and session paths,
account metadata, and upstream decoder authors' credits in the transcripts
and logs. The published files replace the local paths and metadata in
place, so cited line numbers are unchanged. [Privacy hits](results-sweep/interference.md#privacy-hits)

## What the agents found unclear in the manual

These observations refer to the manual the agents received at `86b2c06`.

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

## Still to do

1. The owner decides whether the remaining metadata can be published and
   whether earlier Git history needs redaction.
2. Publish the reviewed sweep commit and dispatch the public `sigrok.yaml`
   on that revision. Record the run ID, check each exported attempt on both
   pinned jobs, and record the missing `ir_rc5` export. If a verdict differs,
   publish both and use the lower grade. Collect the public results in
   their own directory with
   `python3 stranger/collect.py --test 3 --ci <run-id> --out stranger/results-sweep/public`.
3. Run the passing programs on the FPGA board to complete rule 8.
4. Integrate the results and update the site's catalogue-sweep entry
   when the owner is ready to publish.
