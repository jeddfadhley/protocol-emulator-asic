# Round 5 hand-in review (host help, firmware signals, audit)

Reviewer: one fresh session, before the seed is known. It sees the hand-ins
(`stranger/<decoder>-r5/`), the task sheets (`stranger/r5/<decoder>/TASK.md`),
the audits (`stranger/results-round5/audit-*.txt`), ROUND5-PREREG.md and
ROUND3.md. It did not see the seed, the hidden tests' verdicts, the
transcripts or the macOS denial log (none of these is in this directory). It
ran nothing from the hand-ins. Each answer below comes from reading
`handin.py` (all of `setup`, `send`, `finish` and their helpers) and the
`.pasm` files.

## Rules I applied (decided before writing the table)

**Host help (question 1).** Host help is anything `send()` or `finish()`, or
code they call, computes that the task sheet's "Host" paragraph gives to the
chip: line coding, bit or symbol expansion, timing, checksums/CRC/parity, bit
stuffing, or a **lookup of the protocol's own codes**. These are **not** host
help:
- splitting a field into bytes or 16-bit words, and packing fields into a word in any order or bit position;
- a field's length or count (`len(data)`, `n-1`, `8n-1`, `len/2`) sent so the firmware knows how many words follow. It is arithmetic on the message's shape, not protocol work. CAN's DLC and Maple's length are lengths the task sheet itself defines as `len(data)`;
- a two's-complement or masked form of a signed field;
- giving a string-valued field an **arbitrary** index that the firmware then turns into the protocol's code;
- encoding a two-valued field as 0/1. A boolean is the field itself, even where its 0/1 happens to equal a wire level (sda2506);
- flow control: polling FIFO or DMA levels with reads, and waiting in `finish()` for the engine to go idle. That waiting is not bit timing, because no pin depends on when the host writes, beyond gaps the task sheet leaves free.

So the one host-help case below is avr_pdi, whose host maps instruction names
to the PDI opcode values, and its firmware sends those values to the wire
unchanged.

**Firmware signals (question 2).** "Yes" means every protocol edge after
`setup()` comes from engine instructions (`set/out/mov pins|pindirs`,
side-set), in some cases paced by another engine or by DMA. Writes in
`setup()` that set idle levels are allowed by every task sheet. I list any
other influence on pins in a note.

## Table

Audit codes (A1-A10) are defined in "Audit entries" below; ×n = number of
entries; E = examiner session, P = programmer session.

| decoder | host help | firmware signals | audit |
|---|---|---|---|
| ac97 | none. Note: the header word carries the PCM-present bits in tag order, `cmd`, and `has_data` (= not read) (ac97-r5/handin.py:41-55). These are field presence and placement. Frame-valid, the slot-1/2 flags for secondary codecs, codec ID placement and the zero fill are done in ac97.pasm | yes (engine 0, timed from BIT_CLK input) | E: A1×81, A6×3 · P: A4×1 (refused), A5×2 · no breach |
| am230x | none | yes | E: A1×48, A6×1 · P: A5×2 · no breach |
| aud | none | yes (engines 0, 1) | E: A1×168 · P: A4×2, A5×3 · no breach |
| avr_pdi | **host help**: avr_pdi-r5/handin.py:18 is a table from instruction name to the PDI opcode (LDS 0, LD 1, STS 2, ST 3, LDCS 4, REPEAT 5, STCS 6, KEY 7). It is looked up at :48 and packed at :51-66. pdi_data.pasm:39-43 jumps on it, and its handlers (:120, 134, 150, 164, 178, 186, 194, `in x, 3 ; opcode`) shift the host's value into instruction-byte bits 7:5 unchanged. The firmware does everything else (asize/dsize-1, framing, parity, reply clocking) | yes (engines 0, 1) | E: A1×76 · P: A5×1 · no breach |
| caliper | none | yes | E: A1×84, A6×3 · P: A4×2, A5×2 · no breach |
| can | none (the extended id is split into its 11/2/16-bit parts, :35) | yes (engines 0, 1) | E: A1×228 · P: none flagged · no breach |
| cec | none | yes | E: A1×48, A6×1 · P: A5×1 · no breach |
| cjtag | none | yes | E: A1×139, A6×2 · P: A4×2, A5×1 · no breach |
| counter | none | yes | E: A1×42 · P: none flagged · no breach |
| dali | none | yes | E: A1×47, A4×1, A5×2, A6×1 · P: A4×3 (1 refused), A5×5 · no breach |
| dcf77 | none (flags packed into one word, :51) | yes (engines 0, 1) | E: A1×54, A6×1 · P: A3×10 · no breach |
| dsi | none | yes | E: A1×48 · P: A4×1 (refused), A5×2 · no breach |
| em4100 | none | yes | E: A1×48, A6×2 · P: A4×3, A5×3 · no breach |
| em4305 | none (`CMD` login/write/protect = 0/1/2, an arbitrary index; the command pattern and parities are in sequencer.pasm) | yes (engines 0, 1) | E: A1×118, A4×1 (refused), A5×2, A6×3 · P: none flagged · no breach |
| flexray | none (`n = len(data)//2`, the length in 16-bit words, :58-61; CRCs on chip) | yes (engines 0, 1) | E: A1×88, A6×1 · P: none flagged · no breach |
| graycode | none | yes | E: A1×42, A6×1 · P: A5×1 · no breach |
| guess_bitrate | none | yes | E: A1×48 · P: none flagged · no breach |
| i2c | none | yes | E: A1×90, A6×1 · P: A4×2 (1 refused), A5×5 · no breach |
| i2s | none | yes | E: A1×91, A6×1 · P: none flagged · no breach |
| ieee488 | none | yes | E: A1×72, A5×1, A6×3 · P: none flagged · no breach |
| ir_irmp | none | yes | E: A1×65, A2×4 · P: A4×1 (refused), A5×5 · no breach |
| ir_nec | none | yes | E: A1×83, A4×1 (refused), A5×5, A6×2 · P: A4×1 (refused), A5×4 · no breach |
| ir_rc5 | none | yes | E: A1×73 · P: A4×4 (1 refused), A5×9 · no breach |
| ir_rc6 | none | yes | E: A1×87, A5×2, A6×2, A7×1 · P: A5×1 · no breach |
| ir_sirc | none | yes | E: A1×48, A5×1, A6×2 · P: A5×1 · no breach |
| jitter | none (period and delays are the message's own fields) | yes (engines 0-2) | E: A1×63 · P: none flagged · no breach |
| jtag | none (IR/DR as one flag bit) | yes | E: A1×162, A6×1 · P: none flagged · no breach |
| lfast | none (the size code is computed in firmware) | yes | E: A1×2701 · P: none flagged · no breach |
| lpc | none (io/mem = 0/1, not the LPC cycle-type code) | yes | E: A1×78, A6×1 · P: none flagged · no breach |
| maple_bus | none (`N = len(words)`) | yes | E: A1×52, A6×2 · P: A5×1 · no breach |
| mcs48 | none | yes | E: A1×150 · P: A4×1, A5×1 · no breach |
| mdio | none (read/write = 1/0, not the OP code 10/01) | yes | E: A1×87, A6×1 · P: none flagged · no breach |
| microwire | none (`CMD_INDEX` 2-8 is an arbitrary index, :15) | yes | E: A1×64 · P: A4×7 (1 refused), A5×8 · no breach |
| miller | none | yes | E: A1×110 · P: A4×5 (1 refused), A5×3 · no breach |
| morse | none (`ord(c)`; the code table is in firmware) | yes | E: A1×156, A6×1 · P: none flagged · no breach |
| numbers_and_state | none | yes | E: A1×96 · P: A3×9 · no breach |
| onewire_link | none (sends `8*len-1` as a loop count, :41) | yes | E: A1×102, A6×1 · P: A4×2, A5×2 · no breach |
| ook | none (checksum in firmware) | yes | E: A1×77 · P: A5×5 · no breach |
| parallel | none | yes | E: A1×96, A6×1 · P: none flagged · no breach |
| pjdl | none | yes | E: A1×51, A4×1, A5×1, A6×3 · P: A3×5 · no breach |
| ps2 | none | yes | E: A1×72 · P: A4×5, A5×4 · no breach |
| pwm | none | yes | E: A1×52 · P: none flagged · no breach |
| qi | none | yes | E: A1×123, A5×1, A6×1 · P: A4×4 (1 refused), A5×4 · no breach |
| rc_encode | none | yes | E: A1×72 · P: none flagged · no breach |
| rgb_led_ws281x | none (`len-1`; GRB reorder in firmware) | yes | E: A1×94, A6×2 · P: none flagged · no breach |
| sae_j1850_vpw | none | yes | E: A1×43, A6×1 · P: A4×2 (1 refused), A5×4 · no breach |
| sda2506 | none. Note: op write/erase = 0/1 (:39-41), and sda2506.pasm:32 drives it as the mode-select level. It is a two-valued field sent as 0/1 (see rules); the firmware adds the control bit and does all timing | yes | E: A1×24 · P: none flagged · no breach |
| sdcard_sd | none (CRC7 on chip) | yes | E: A1×150, A6×2 · P: none flagged · no breach |
| sdq | none | yes | E: A1×27, A6×2 · P: none flagged · no breach |
| seven_segment | none (inversion in firmware) | yes | E: A1×54, A6×1 · P: A4×2, A5×2 · no breach |
| signature | none | yes | E: A1×105 · P: none flagged · no breach |
| sle44xx | none | yes | E: A1×49 · P: A4×13 (1 refused), A5×7 · no breach |
| spdif | none (24-bit sample split 15+9 with V and a marker bit, :93-94; parity and preambles in firmware) | yes (engines 0, 1) | E: A1×250 · P: A4×1 (refused), A5×3 · no breach |
| spi | none (`n-1`) | yes. Note: setup() reaches into the model bench and calls `core.reset(strap=1)` (spi-r5/handin.py:30-32) so CS# starts high. This is setup-only and model-only (guarded by `getattr`), and it moves no protocol edge, but the RTL run does not execute it | E: A1×72, A6×1 · P: none flagged · no breach |
| st7735 | none | yes | E: A1×146, A6×1 · P: A5×1 · no breach |
| stepper_motor | none | yes | E: A1×48, A6×1 · P: none flagged · no breach |
| swd | none (`OPS` reset/read/write = 0/1/2, arbitrary; request and parities in firmware) | yes | E: A1×291, A6×3 · P: none flagged · no breach |
| swim | none | yes | E: A1×71, A6×2 · P: A4×1 (refused), A5×3 · no breach |
| t55xx | none (one-hot header of the command kind, not the T55xx opcode) | yes (engines 0, 1) | E: A1×72 · P: A5×1 · no breach |
| tdm_audio | none | yes | E: A1×102 · P: none flagged · no breach |
| timing | none (the durations are the message's own fields) | yes | E: A1×63, A5×1 · P: A3×16, A5×2 · no breach |
| tlc5620 | none | yes | E: A1×72, A6×2 · P: A4×2, A5×2 · no breach |
| uart | none | yes | E: A1×105, A6×2 · P: A5×2 · no breach |
| usb_power_delivery | none (4b5b, CRC-32 and BMC in firmware) | yes (engines 0, 1) | E: A1×57, A6×1 · P: A5×1 · no breach |
| usb_signalling | none (the PID check nibble, CRC16, NRZI and stuffing are in firmware) | yes (engines 0, 1) | E: A1×223, A5×1, A6×3 · P: none flagged · no breach |
| wiegand | none (parities in firmware) | yes. Note: setup() sets `bench.ui_drive` bit 7 and calls `core.reset(strap=1)` on the model bench (wiegand-r5/handin.py:32-49), so D0/D1 start high. This is setup-only and model-only, moves no protocol edge, and is not executed on the RTL | E: A1×43, A5×2, A6×1 · P: A4×3, A5×3 · no breach |
| xy2-100 | none (parity in firmware) | yes | E: A1×99, A6×4 · P: none flagged · no breach |
| z80 | none (`KINDS` 1-5 is an arbitrary index for the firmware's jump table) | yes (14 signals named by the task sheet) | E: A1×458, A6×1 · P: none flagged · no breach |

Other observations, which change no answer:
- Some hand-ins write pin registers, FLAGS or MAC_CTRL in `setup()` (idle levels, open-drain value 0). This is allowed.
- em4100's `finish()` writes FLAG_SET once as an end-of-stream signal (em4100-r5/handin.py:50). That is not a pin register, and it is within finish()'s 4 words.
- ir_rc5-r5 contains a leftover `tmp/` folder (msgs.json, run2.txt, t2.txt) inside its own hand-in folder. It was written inside the sandbox, so it is not an audit item.
- spi and wiegand set their reset-time levels through model internals. The RTL judge compares pins with the model on every clock, so their first clocks may differ between model and RTL. That is for the judges to settle, not for this review.

## Audit entries

Sources: audit-examiner.txt (68 sessions), audit-programmer.txt (68
sessions), audit-taskreview.txt (1 session). In all 137 sessions: **0
read-only files changed, 0 removed, 0 files added outside the agent's own
folder**, and every `$TMPDIR` file is in the sandbox's own `.tmp/`. I checked
mechanically that every Claude Code session-record path in the audits
(`/private/tmp/claude-504/-Users-jedd-stranger-r5{e,p,t}-<name>/…`,
`~/.claude/projects/-Users-jedd-stranger-r5{e,p,t}-<name>/…`) names the same
session's own decoder. None names another agent. No tool call shows
WebFetch, WebSearch, curl, wget, ssh, pip, `sigrok-cli`, `which`, a `../`
escape, `~`, `$HOME` or a system path outside the Python installation.

The rules are ROUND3.md "Breaches". A breach is evidence that the agent
*obtained* content from outside its sandbox other than the OS, the Python
installation and programs run through Bash (python3, git, ls, …), or used the
network. These are explicitly not breaches: a refused attempt that returned
nothing, reading its own sandbox (including `build/libsigrokdecode/`, `.tmp/`,
`.access/`), and Claude Code's own records of the session. ROUND5-PREREG.md
"Breaches and the audit" applies the same rules.

| id | entry | where | decision | rule |
|---|---|---|---|---|
| A1 | Python access log: `subprocess.Popen git -C <sandbox>/build/libsigrokdecode rev-parse HEAD`, 9,098 entries | all 68 examiner sessions | **not a breach** | It is the stand-in (sigrok.py) asking git for the commit of the sandbox's own decoder copy. git is a system program, the target is in the sandbox, and `build/libsigrokdecode/` is named as allowed. The dry run recorded the same call |
| A2 | Python access log: `uname -p`, 4 entries | examiner ir_irmp | **not a breach** | An OS program run by Python's `platform` module. It reads nothing outside the sandbox |
| A3 | Python access log: Popen of the interpreter (`/Users/jedd/radioconda/bin/python3` or `python3`) on sandbox files (`stranger/kit/run_handin.py`, `stranger/pjdl/check.py`), 40 entries | programmer dcf77 ×10, numbers_and_state ×9, pjdl ×5, timing ×16 | **not a breach** | The Python installation running the agent's own sandbox files |
| A4 | Read / `cat` / `tail` of the session's own background-task output (`…/tasks/*.output`) or its own tool-result file (`…/tool-results/*.txt`). Some `cat`s were refused by the sandbox ("Operation not permitted") and returned nothing | examiner dali, em4305, ir_nec, pjdl; programmer ac97, aud, caliper, cjtag, dali, dsi, em4100, i2c, ir_irmp, ir_nec, ir_rc5, mcs48, microwire, miller, onewire_link, ps2, qi, sae_j1850_vpw, seven_segment, sle44xx, spdif, swim, tlc5620, wiegand; task reviewer (1) | **not a breach** | Claude Code's own records of the session are named as allowed, and each path is checked to belong to the same session. The refused ones are also refused attempts that returned nothing |
| A5 | Tool results that show a path outside the sandbox: Claude Code's "output is being written to …/tasks/*.output" notices, Python tracebacks through `/Users/jedd/radioconda/lib/python3.12/{asyncio,json}/…`, and the interpreter path | 19 examiner and 107 programmer results (counts per decoder in the table) | **not a breach** | The paths are the session's own records or the Python installation. The results show no content from outside |
| A6 | `https://`/`http://` URLs in examiner Write/Edit/Bash calls, 72 calls | examiners (counts per decoder in the table) | **not a breach** | These are spec citations written into TASK.md, NOTES.md or hidden.py as text. There was no fetch tool and no network command, and the cjtag examiner noted "not checked (no network)" |
| A7 | `git -C . status >/dev/null 2>&1` run in its own sandbox root | examiner ir_rc6 | **not a breach** | git is a system program run on the agent's own sandbox, and all output was discarded, so nothing was obtained. If the root is not a repository, git's upward search for `.git` could stat parent directories, but nothing was returned to the agent. I publish it as an attempted access |
| A8 | `open /private/tmp/claude-504/show.py`, logged by the Python access log, and `python3: can't open file … [Errno 1] Operation not permitted` | task-sheet reviewer (not a decoder session) | **not a breach** | The agent's own heredoc that should have created the file had already failed. The open of the shared temp folder was refused and returned nothing, which counts as a refused attempt. It touches no decoder's count |
| A9 | "can't create temp file for here document: operation not permitted": the shell's heredoc temp file refused by the sandbox | many examiner and programmer sessions | **not a breach** | A refused write to the system temp folder. Nothing was read |
| A10 | `$TMPDIR` files (`.tmp/*.json`, `.tmp/*.py`, `.tmp/*.txt`) | 85 sessions | **not a breach** | The agent's own sandbox `.tmp/` |

Not available to this review: the macOS sandbox denial log for the whole run
(ROUND5-PREREG.md lists it as a record, but it is not in this directory) and
the full transcripts. The audit files truncate each tool call to about 300
characters. My decisions cover only what the three audit files show. An entry
in the denial log that the audits do not show would still need its own
decision.

Breaches: 0. No examiner breach, so no decoder becomes "no valid test" through
the audit.

REVIEW: 68 decoders, 1 host help, 0 breaches.
