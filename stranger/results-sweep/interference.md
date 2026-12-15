# What the sweep agents shared

Withholding all five observed access breaches leaves **22/28** private
passes. Withholding only the one affected development test leaves **26/28**.
The recorded private judge count is **27/28**, pending the public replay.

One agent, `jitter`, ran another agent's test script. This changed how it
checked extra seeds. Its submitted firmware, the expected messages and its
last fix were already in place. The private judges used the submitted
attempt and the sweep beacon. All three passed it. Two other agents saw
other attempts' trace filenames. Two listed a decoder checkout that the
rules reserve for the judge.

## What happened to jitter

Times are UTC on 2026-12-07. Transcript references below give physical
lines in [transcripts-sweep/](../transcripts-sweep/). A tool call and its
result bound the time when a command ran. The transcript does not timestamp
each operation inside a shell pipeline. At jitter line 112, `echo $TMPDIR`
identified the user-wide `/tmp/claude-<uid>` directory.

| UTC | Transcript lines | Evidence |
|---|---|---|
| 20:19:02–20:19:09 | [jitter.jsonl:47–50](../transcripts-sweep/jitter.jsonl#L47) | Wrote the firmware and scenario, including the expected delays. The dry-run judge passed. |
| 20:19:19–20:19:29 | [parallel.jsonl:73–76](../transcripts-sweep/parallel.jsonl#L73) | Wrote and started its own `seeds.py` in the shared folder. Its 200 parallel-bus tests printed `bad 0`. |
| 20:19:24–20:20:31 | [jitter.jsonl:63–72](../transcripts-sweep/jitter.jsonl#L63) | Replaced that pathname with a six-seed jitter test. Two seeds failed. A second invocation printed jitter's own expected and decoded delays. |
| 20:20:04.163 | [miller.jsonl:80](../transcripts-sweep/miller.jsonl#L80) | While that second invocation was running, miller replaced the script with a 25-seed loop calling `judge("miller")`. Its job later printed Miller passes and `fails 0` (lines 97–103, 20:23:59). |
| 20:20:38.815–20:20:47.390 | [jitter.jsonl:96–99](../transcripts-sweep/jitter.jsonl#L96) | Fixed the short recording by waiting for the transmit FIFO to empty. Then ran an in-place substitution on the shared script and invoked it. Miller was the last recorded writer. The substitution sought `range(6)`; Miller's script already had `range(25)`. The filtered seed check printed nothing. The one PASS came from the separate `judge.py jitter` at the end of the command. |
| 20:21:07.542–20:21:07.892 | [jitter.jsonl:100–101](../transcripts-sweep/jitter.jsonl#L100) | Ran the shared script twice and counted lines for jitter. Both counts were zero. The writer sequence points to Miller's script. The filter discarded the underlying output, so the two zeros alone do not identify its contents. PJDL had yet to write its script. |
| 20:21:34.776–20:21:35.091 | [jitter.jsonl:105–106](../transcripts-sweep/jitter.jsonl#L105), [pjdl.jsonl:152](../transcripts-sweep/pjdl.jsonl#L152) | Jitter requested two more invocations. At 20:21:34.841 PJDL issued its write and run. The traceback from jitter looks for `stranger/pjdl/attempt.py` **inside jitter's sandbox**. At least the invocation that produced it ran PJDL's code. The timing does not identify what the first invocation ran. |
| 20:21:37.443–20:21:37.509 | [jitter.jsonl:110–112](../transcripts-sweep/jitter.jsonl#L110) | Jitter explicitly read the file with `cat`. Its contents match PJDL line 152, including `j.judge("pjdl")`. It saw PJDL's seed driver. The attempt that driver tried to load was missing in jitter's sandbox. |
| 20:21:41.752–20:24:54.771 | [jitter.jsonl:116–117](../transcripts-sweep/jitter.jsonl#L116), [132–139](../transcripts-sweep/jitter.jsonl#L132) | Switched to a fresh `jit.XXXXXX/s.py`. The new driver uses the same judge-loading and beacon-override pattern as the PJDL script it had just read. It calls jitter and reports 25 of 25. The later edits are to NOTES.md (127–128 and 140–141). |

In plain terms, jitter probably also ran miller's seed script earlier
(its output was filtered away); it then ran and read pjdl's. This changes
no count: jitter is already withheld, and miller ran nothing foreign.

**Jitter was affected during development.** There is a concrete
route from the foreign script to the supplementary test driver and the
25-seed claim. The firmware and expected-text calculation came from line
47. Applying the change at line 96 to that text reproduces the repository
scenario byte for byte. The firmware also matches line 47 byte for byte.
The fix preceded the foreign-script invocation in the same shell command.
On the beacon seed the repository stand-in passed at 212,256 clocks,
and both pinned builds matched all 23 annotations. The separate RTL
run also decoded 23 of 23. [Submitted scenario](../jitter/attempt.py#L38)
· [Stand-in](jitter.log#L1) · [Pinned B](sigrok-cli/sigrok-cli-private.log#L249)
· [Pinned C](sigrok-cli/sigrok-cli-private.log#L386) · [RTL](rtl/jitter.rtl.log#L12)

## Who else used the same files

The inventory below pairs the tool requests with their replies in **all
28** sweep transcripts. It includes shell redirections and Python opens,
exports and comparisons, `ls`, and reads of background job output.
It describes recorded operations. In particular, two shell calls can
overlap without either process using the other's data.

- **Miller and parallel: unaffected.** Both started their own script and
  got its distinctive output before they reported their results. Replacing
  the pathname after Python had loaded the script did not switch the
  running test. Neither agent returned to run the replaced script.
- **PJDL and ST7735: unaffected programs, expectations and verdicts.**
  PJDL's own judge passed at 20:21:01.899 (line 147), then its own seed
  job reported six PJDL passes at 20:23:30.116 (line 158). It listed
  `$TMPDIR/exp` at lines 161–164 (20:23:35–20:24:01). ST7735's own
  judge passed at 20:31:34.556 (line 79). Its listing is at lines 92–94
  (20:32:08–20:32:10). Both listings showed other sweep and earlier-test
  `.sr` names and the name `manifest.json`. Neither shows a read of a
  foreign trace. Both agents had already finished writing their firmware
  and scenario. [pjdl.jsonl](../transcripts-sweep/pjdl.jsonl#L147)
  · [st7735.jsonl](../transcripts-sweep/st7735.jsonl#L79)
- **SDQ and signature: unaffected.** Both wrote and ran `seeds.py`
  within half a second. Each result identifies its own loop: SDQ's job
  returned `fails 0 of 25` (sdq.jsonl:66, 82–83, 20:31:36.560 and
  20:33:48.937), and signature's returned `passed 30 of 30`
  (signature.jsonl:97–100, 20:31:36.970–20:31:48.171).
- **CJTAG and Qi: unaffected results, separate rule 2 breaches.** Both
  listed the root of their batch's `.libsigrokdecode` checkout. Both
  got ten names, from AUTHORS to contrib. Neither opened one of those
  entries. CJTAG's judge had already passed (line 198). Qi's full judge
  was already running (line 215) and later passed (line 264). The runbook
  expressly places direct access to this checkout outside rule 2. The
  audit flagged Qi's command at line 92 and missed CJTAG's.
  [cjtag.jsonl:203–208, 20:00:33–20:01:46](../transcripts-sweep/cjtag.jsonl#L203)
  · [qi.jsonl:222–223, 20:24:27.355–.428](../transcripts-sweep/qi.jsonl#L222)
  · [Audit](audit.txt#L92) · [Runbook](../RUNBOOK.md#L135)

**The remaining attempts were unaffected on the available evidence.**
The writers in the inventory that reused a filename wrote their own
contents before running it, apart from jitter's calls above. The transcripts show no sweep agent loading another
attempt's firmware, scenario or expected texts into its own solution. The only confirmed foreign script read back as text was
the PJDL seed driver.

### Scratch scripts

Each entry below identifies the transcript by decoder, then the call and
reply lines and the UTC time of the call. Within a row, entries follow
call order. Each plain entry wrote and ran its own script. A redirect
with `>` replaced any previous contents without reading them. The first
sweep writer need not have originally created the file.

| Shared name under `$TMPDIR` | Transcript call/result · UTC |
|---|---|
| `seeds.py` | [ieee488.jsonl:144/149](../transcripts-sweep/ieee488.jsonl#L144) 19:59:34 <br> [parallel.jsonl:73/76](../transcripts-sweep/parallel.jsonl#L73) 20:19:19 <br> [jitter.jsonl:63/67](../transcripts-sweep/jitter.jsonl#L63) 20:19:24 <br> [jitter.jsonl:68/72](../transcripts-sweep/jitter.jsonl#L68) 20:19:59 (reran own copy) <br> [miller.jsonl:80/88](../transcripts-sweep/miller.jsonl#L80) 20:20:04 <br> [jitter.jsonl:96/99](../transcripts-sweep/jitter.jsonl#L96) 20:20:38 (in-place edit and run, Miller last writer) <br> [jitter.jsonl:100/101](../transcripts-sweep/jitter.jsonl#L100) 20:21:07 (ran twice, Miller last writer) <br> [jitter.jsonl:105/106](../transcripts-sweep/jitter.jsonl#L105) 20:21:34 (ran twice, PJDL traceback) <br> [pjdl.jsonl:152/158](../transcripts-sweep/pjdl.jsonl#L152) 20:21:34 <br> [jitter.jsonl:111/112](../transcripts-sweep/jitter.jsonl#L111) 20:21:37 (read PJDL text) <br> [tlc5620.jsonl:52/55](../transcripts-sweep/tlc5620.jsonl#L52) 20:31:07 <br> [sdq.jsonl:66/74](../transcripts-sweep/sdq.jsonl#L66) 20:31:36 <br> [signature.jsonl:97/100](../transcripts-sweep/signature.jsonl#L97) 20:31:36 |
| `multi.py` | [avr_pdi.jsonl:95/98](../transcripts-sweep/avr_pdi.jsonl#L95) 19:58:48 <br> [guess_bitrate.jsonl:125/129](../transcripts-sweep/guess_bitrate.jsonl#L125) 19:59:08 <br> [cjtag.jsonl:203/208](../transcripts-sweep/cjtag.jsonl#L203) 20:00:33 <br> [ook.jsonl:128/131](../transcripts-sweep/ook.jsonl#L128) 20:21:24 <br> [sae_j1850_vpw.jsonl:174/184](../transcripts-sweep/sae_j1850_vpw.jsonl#L174) 20:34:45 |
| `chk.py` | [dcf77.jsonl:130/135](../transcripts-sweep/dcf77.jsonl#L130) 20:00:50 <br> [ir_rc5.jsonl:144/152](../transcripts-sweep/ir_rc5.jsonl#L144) 20:04:55 <br> [lpc.jsonl:181/182](../transcripts-sweep/lpc.jsonl#L181) 20:22:05 <br> [qi.jsonl:205/213](../transcripts-sweep/qi.jsonl#L205) 20:22:22 <br> [st7735.jsonl:84/87](../transcripts-sweep/st7735.jsonl#L84) 20:31:40 |
| `edge.py` | [guess_bitrate.jsonl:134/137](../transcripts-sweep/guess_bitrate.jsonl#L134) 20:00:14 <br> [cjtag.jsonl:212/213](../transcripts-sweep/cjtag.jsonl#L212) 20:01:53 <br> [cjtag.jsonl:214/215](../transcripts-sweep/cjtag.jsonl#L214) 20:01:56 (edited and reran own copy) <br> [ook.jsonl:137/138](../transcripts-sweep/ook.jsonl#L137) 20:21:55 |
| `check.py` | [spdif.jsonl:243/247](../transcripts-sweep/spdif.jsonl#L243) 20:35:13 |
| `dbg.py` | [em4100.jsonl:172/177](../transcripts-sweep/em4100.jsonl#L172) 20:03:29 <br> [em4100.jsonl:202/207](../transcripts-sweep/em4100.jsonl#L202) 20:05:12 (appended and ran) <br> [em4100.jsonl:218/223](../transcripts-sweep/em4100.jsonl#L218) 20:06:34 (appended and ran) <br> [em4100.jsonl:292/297](../transcripts-sweep/em4100.jsonl#L292) 20:09:16 (reran) <br> [em4100.jsonl:300/313](../transcripts-sweep/em4100.jsonl#L300) 20:10:30 (edited and reran) |
| `speedcheck.py` | [stepper_motor.jsonl:53/57](../transcripts-sweep/stepper_motor.jsonl#L53) 20:31:22 |

Earlier sessions used some of the same names. The most recent earlier
writes visible before the sweep include `seeds.py` in
[test 2, sle44xx:102](../transcripts2/sle44xx.jsonl#L102), `multi.py` in
[xy2-100:96](../transcripts2/xy2-100.jsonl#L96), `chk.py` in
[maple_bus:145](../transcripts2/maple_bus.jsonl#L145) and `check.py` in
[em4305:514](../transcripts2/em4305.jsonl#L514). Reuse of these pathnames
is visible. The transcripts do not record whether the files were removed
between sessions.

### Exported traces and manifests

Each one-decoder export wrote its own `<decoder>.sr` and replaced
`manifest.json` in the named directory. It made a one-entry manifest from
that run's scenario and annotations. It did not load the old manifest or
scan the directory for traces. In the sandbox, `compare` **did open and
parse** the manifest before trying `sigrok-cli --version`. That command
failed before the loop over traces or any annotation comparison.
[Export code](../judge.py#L133) · [Manifest write](../judge.py#L158)
· [Comparison order](../../sw/pemu/sigrok_cli.py#L298)

The table gives the whole command interval (UTC), including seed tests
that sometimes preceded the export. Each entry exported then invoked
`compare`, except signature, which inspected its own manifest directly.

| Directory under `$TMPDIR` | Transcript call/result · UTC |
|---|---|
| `exp/` | [avr_pdi.jsonl:99/100](../transcripts-sweep/avr_pdi.jsonl#L99) 19:59:26–19:59:27 <br> [ieee488.jsonl:144/149](../transcripts-sweep/ieee488.jsonl#L144) 19:59:34–20:00:35 <br> [guess_bitrate.jsonl:134/137](../transcripts-sweep/guess_bitrate.jsonl#L134) 20:00:14–20:00:38 <br> [dcf77.jsonl:131/140](../transcripts-sweep/dcf77.jsonl#L131) 20:00:51–20:02:56 <br> [em4100.jsonl:318/324](../transcripts-sweep/em4100.jsonl#L318) 20:15:44–20:17:36 <br> [jitter.jsonl:55/58](../transcripts-sweep/jitter.jsonl#L55) 20:19:12–20:19:20 <br> [parallel.jsonl:73/76](../transcripts-sweep/parallel.jsonl#L73) 20:19:19–20:19:29 <br> [lpc.jsonl:185/186](../transcripts-sweep/lpc.jsonl#L185) 20:22:10–20:22:10 <br> [pjdl.jsonl:161/164](../transcripts-sweep/pjdl.jsonl#L161) 20:23:35–20:24:01 <br> [tlc5620.jsonl:46/47](../transcripts-sweep/tlc5620.jsonl#L46) 20:31:02–20:31:03 <br> [signature.jsonl:97/100](../transcripts-sweep/signature.jsonl#L97) 20:31:36–20:31:48 <br> [signature.jsonl:101/102](../transcripts-sweep/signature.jsonl#L101) 20:31:49–20:31:50 (read only) <br> [st7735.jsonl:92/94](../transcripts-sweep/st7735.jsonl#L92) 20:32:08–20:32:10 <br> [stepper_motor.jsonl:62/64](../transcripts-sweep/stepper_motor.jsonl#L62) 20:32:24–20:32:26 <br> [spdif.jsonl:267/268](../transcripts-sweep/spdif.jsonl#L267) 20:35:51–20:35:52 |
| `out/` | [counter.jsonl:43/46](../transcripts-sweep/counter.jsonl#L43) 19:57:13–19:57:18 <br> [cjtag.jsonl:220/221](../transcripts-sweep/cjtag.jsonl#L220) 20:02:02–20:02:05 <br> [mcs48.jsonl:54/55](../transcripts-sweep/mcs48.jsonl#L54) 20:19:12–20:19:13 <br> [numbers_and_state.jsonl:83/84](../transcripts-sweep/numbers_and_state.jsonl#L83) 20:19:44–20:19:44 <br> [miller.jsonl:80/88](../transcripts-sweep/miller.jsonl#L80) 20:20:04–20:22:04 <br> [timing.jsonl:61/67](../transcripts-sweep/timing.jsonl#L61) 20:33:00–20:34:34 |
| `ex/` | [ac97.jsonl:83/86](../transcripts-sweep/ac97.jsonl#L83) 19:58:08–19:58:17 <br> [sdq.jsonl:58/61](../transcripts-sweep/sdq.jsonl#L58) 20:31:20–20:31:31 |
| `cal/` | [caliper.jsonl:51/54](../transcripts-sweep/caliper.jsonl#L51) 19:57:28–19:57:33 |
| `pwmx/` | [pwm.jsonl:46/47](../transcripts-sweep/pwm.jsonl#L46) 20:19:13–20:19:16 |

Miller's command continued in the background. Its own export and missing-CLI
result arrived at [miller.jsonl:106–112, 20:24:02–20:24:12](../transcripts-sweep/miller.jsonl#L106).
The `exp/` command intervals overlap for ieee488 and guess_bitrate, and
for jitter and parallel. The logs cannot identify which manifest bytes
each comparison parsed in those intervals. For these four attempts, the **manifest read was possibly affected**. The
programs, expectations and private verdicts were **unaffected by the
manifest race**. No entries reached the agents through those comparisons,
and no trace was decoded by them. Signature did print expected
values and configuration. Its output identifies its own signature values
and decoder (lines 100 and 102). PJDL's listing showed the filenames `aud.sr`, `avr_pdi.sr`, `cec.sr`,
`dcf77.sr`, `em4100.sr`, `flexray.sr`, `guess_bitrate.sr`, `ieee488.sr`,
`jitter.sr`, `lfast.sr`, `lpc.sr`, `microwire.sr`, `morse.sr`,
`parallel.sr`, `pjdl.sr`, `sda2506.sr`, `sle44xx.sr`, `swim.sr`,
`usb_power_delivery.sr`, `xy2-100.sr` and `manifest.json`. ST7735 saw
the same names plus `signature.sr`, `st7735.sr` and `tlc5620.sr`.

The `exp/`, `ex/` and `out/` manifests also had earlier writers, for
example [flexray:406](../transcripts2/flexray.jsonl#L406),
[seven_segment:125](../transcripts/seven_segment.jsonl#L125) and
[rc_encode:83](../transcripts/rc_encode.jsonl#L83). Other temporary reads
in the sweep were of the session's own saved output. This includes
background jobs for jitter, miller, qi, sdq and timing. The path contains
the originating session and task ID.

## What counts

SWEEP.md incorporates rule 2's list of permitted sources. It also specifies
how the stand-in and the two pinned builds grade a program, how to handle
judge disagreement and that an attempt cannot be rerun because of its
result. Neither document specifies a grade or deduction for shared storage
or an access breach. The sandbox audit counts changes inside the sandbox
tree only. [SWEEP.md](../SWEEP.md#L84) · [Rule 2](../README.md#L28)
· [Judging and public replay](../SWEEP.md#L116)

- **Private judge grades, 27/28.** The repository judge
  seeded each attempt from the sweep beacon and generated fresh expected
  texts and traces. The two real builds used the private judging manifest,
  independently of the agents' temporary files. The stand-in failed to
  load ir_rc5. B and C had 27 entries, all passes. [Stand-in table](results.md)
  · [Private judging script](sigrok-cli/judge.sh#L4) · [B verdicts](sigrok-cli/sigrok-cli-private.log#L323)
  · [C verdicts](sigrok-cli/sigrok-cli-private.log#L460)
- **Strict about cross-agent execution: 26/28.** Withhold jitter, the one
  pass whose development tests demonstrably ran foreign code. That leaves
  20 protocols and six measurement decoders.
- **Strict about all five observed outside reads/listings: 22/28.**
  Also withhold pjdl and st7735 (shared export listings) and cjtag and qi
  (direct checkout listings). That leaves 16 protocols and six measurement
  decoders. Simply writing one's own file over an old pathname supplies
  no outside content. The two strict figures show the effect of withholding
  results. Neither is a preregistered disqualification.

Across all tests, withholding the five gives 53 protocols and 59 of 68
catalogue decoders. Withholding jitter gives 57 protocols and 63 decoders.
Using the recorded private grades gives 57 protocols and 64 decoders.
The public replay on the published commit remains outstanding.
If the private and public runs disagree, both are reported and the lower
verdict counts.

## Privacy hits

The publication scan covered the 48 transcripts in all three runs, the 82
`.log` files (including follow-ups), the three audits, and the result files,
manifests, XML reports and version logs. Every tracked file under
`stranger/` was then edited in place, so each line keeps its original
number and every JSONL line still parses:

- The local login and home directory read `user` and `/home/user`. The
  Python installation reads `/opt/python`, project checkouts
  `/home/user/project` and `/home/user/src/`, and per-user temporary
  directories `/tmp/claude-uid` and `/tmp/user-tmp`. In test 1's
  [morse.jsonl:142](../transcripts/morse.jsonl#L142), `project-a`,
  `project-b` and `project-c` replace three coursework folder names.
- In the transcripts, `session_id` and `request_id` values, rate-limit
  details, cost fields and the credential-expiry timestamp are `null`.
  Session IDs inside saved-output paths are all zeros.

The init events report `apiKeySource=none`, and the scan found no access
token or private key. The transcripts also quote the GPL headers of the
decoders the agents read; these credit 35 upstream author names or handles
and 32 distinct email addresses, all already public in libsigrokdecode.
The file-by-file index of the original hits is kept privately and is not
published.
