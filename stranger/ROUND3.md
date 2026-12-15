# Round 3: the last 19 logic decoders, written blind

Pre-registered on 2026-12-09, **before any round-3 agent ran**, in the commit
that adds this file to branch `stranger-round3`. The commit's date is the
pre-registration. Nothing below changes after that commit; what happens goes
in [ROUND3-RESULTS.md](ROUND3-RESULTS.md).

**Question.** sigrok's libsigrokdecode at the pinned commit
(`71f451443029322d57376214c330b518efd84f88`) has 68 decoders that read
logic signals directly ([SWEEP.md](SWEEP.md), "The catalogue"). Stranger
tests 1 and 2 and the catalogue sweep gave 48 of them to fresh agents that
had never seen PEMU. The other 20 were never written blind:

- the **18 decoders PEMU shipped** (am230x, can, dali, graycode, i2c, i2s,
  ir_nec, jtag, mdio, onewire_link, ps2, rgb_led_ws281x, sdcard_sd, spi,
  swd, uart, usb_signalling, wiegand). Their programs were written by the
  designers, with full knowledge of the chip;
- **z80** and **ir_irmp**, excluded from the sweep.

Round 3 gives each of the 18, and z80, to its own fresh agent, from the
manual alone. ir_irmp stays excluded: it is a wrapper that calls the IRMP C
library through ctypes and decodes nothing without that native library
(SWEEP.md); a separate check of it is not part of this round.

The 19, in run order ([round3.txt](round3.txt)): am230x, can, dali,
graycode, i2c, i2s, ir_nec, jtag, mdio, onewire_link, ps2, rgb_led_ws281x,
sdcard_sd, spi, swd, uart, usb_signalling, wiegand, z80.

## Correction: z80 was excluded on a miscount

SWEEP.md (pre-registered, so not edited) says z80 needs "D0-D7, A0-A15,
/M1, /RD and /WR, 27 required channels" and is physically impossible on
PEMU's 15 output pins. That is wrong. The pinned decoder requires **11**
channels, D0-D7, /M1, /RD and /WR (`decoders/z80/pd.py`, `channels`;
its docstring says the same); /MREQ, /IORQ and A0-A15 are optional. 11 (or
13 with /MREQ and /IORQ) fit in 15 pins. What does not fit is the address
row: the decoder shows an address only when all 16 address lines are
connected, so a PEMU trace can show the data bus, the disassembly and the
operands, but no address. z80 is therefore in this round, and the sweep's
exclusion list shrinks to ir_irmp. pool.txt's grouping of z80 under "more
than 16 signals or a CPU bus" is wrong for the same reason.

## The rules

**The rules of the sweep ([SWEEP.md](SWEEP.md), which takes over rules 1
to 8 of [README.md](README.md), the amendments of 2026-12-04 and
2026-12-05, and the test-2 section) apply unchanged, except for the
changes listed here.** Each change answers either the sweep's access
breaches or the fact that these 18 protocols already have PEMU code that
an agent could copy.

### Unchanged

- One fresh Claude Code session per decoder, **Claude Opus 5.5
  (`claude-opus-5-5`)**, no human help, no memory of this project. The
  task, grades and judging rule are the sweep's (prompt below). No draw:
  all 19 run. **One attempt each**: an agent that stops early, asks a
  question or gives up has finished. A session killed by an infrastructure
  error (API outage, rate limit) is resumed once with `Continue.` and that
  is published. Nothing is rerun because of its result, and nothing in the
  harness, prompt, manual or judges changes in response to results.
- **Chip and manual:** PEMU v5 as on branch `v5-final-rst` at this commit:
  `docs/isa.md`, `docs/programming.md`, `sw/programs/`, `sw/pemu/`.
  Each sandbox's `SOURCE.txt` names the commit it was made from.
- Tools: Read, Write, Edit, Glob, Grep, Bash only; no MCP servers, web
  tools, subagents, skills or slash commands; Bash with no network.

### Changed: isolation (the sweep's breaches)

The sweep found five access breaches (`jitter` ran another agent's script
from a shared temporary folder; `pjdl` and `st7735` listed other agents'
exported traces there; `cjtag` and `qi` listed the decoder checkout that
all agents shared). All came from shared folders. In round 3
([run_round3.sh](run_round3.sh), [round3.py](round3.py)):

- **Own tree.** Each agent works in its own new directory
  `~/stranger-r3/<decoder>/` and can read nothing else in the home
  directory: not the other sandboxes, not the harness records (kept apart
  in `~/stranger-r3-logs/<decoder>/`), not the repository or any PEMU
  checkout, not the judges. Bash runs in Claude Code's OS sandbox with reads
  denied in `/Users`, the repository and its parent folder,
  `/private/tmp`, `/private/var/folders` and `/Volumes`, except the
  agent's own directory, the Python installation and Claude Code's shell
  snapshots. Read/Glob/Grep/Write/Edit are allowed only in the agent's own
  directory.
- **Own temporary folder.** `/private/tmp` (where Claude Code puts its
  per-user temp folder, shared by every session, which is what the sweep's
  agents saw) is unreadable; the shell's `$TMPDIR` there is write-only.
  Each agent's readable scratch folder is its own `.tmp/`, which Python's
  `tempfile` uses.
- **Own decoder copy.** No decoder checkout is shared. The judge inside a
  sandbox reads `build/libsigrokdecode/` in the sandbox: copies of the
  agent's decoder, `common/`, and the example attempt's decoder, with a
  git stub whose HEAD names the pinned commit (what `sw/pemu/sigrok.py`
  checks). It holds no other decoder and no git history.
- **Access logging.** Three records per agent, all published: (1) the
  transcript, which holds every tool call and result; (2) a Python audit
  hook (`.harness/sitecustomize.py` in the sandbox, on `PYTHONPATH`) that
  logs, for every Python process the agent starts, each file opened or
  directory listed outside its sandbox and the Python installation, and
  every subprocess, to `.access/<pid>.log`; (3) macOS's own log of every
  sandbox denial during the run (`sandbox-denials.ndjson`, all processes
  on the Mac; read together with the transcripts' times).
  `python3 stranger/round3.py check` reports all three, plus every file
  changed, removed or added in the sandbox and everything in `.tmp/`.
- **Batches of 4** agents at a time (the Mac's load cap), in the order of
  round3.txt.

### Changed: what is withheld (these protocols already have PEMU code)

- `sw/pemu/` holds only the modules that the judge and the example attempt
  import: `__init__`, `asm`, `bench`, `host`, `hostapi`, `model`, `periph`,
  `sigrok`, `sigrok_cli`. The rest of `sw/pemu/` (scenarios, the
  independent sigrok checks, the protocol helpers) contains PEMU's own
  setups and expected decoder output for the shipped protocols, so it is
  withheld from every round-3 agent. `periph.py` (models of devices on the
  other side of a bus: UART receiver, SPI device, I2C target, USB and
  Ethernet monitors and sources) stays: it is the bench.
- `sw/programs/` is complete except the programs that implement the
  agent's own protocol or are built on it (`WITHHELD` in round3.py):

  | decoder | withheld programs |
  |---|---|
  | am230x | dht22 |
  | can | can_tx, can_rx, can_rx_line |
  | dali | dali |
  | graycode | quadrature |
  | i2c | i2c_master, smbus_pec |
  | i2s | i2s |
  | ir_nec | nec_ir, replay_ir |
  | jtag | jtag |
  | mdio | mdio |
  | onewire_link | onewire |
  | ps2 | ps2_host |
  | rgb_led_ws281x | ws2812 |
  | sdcard_sd | sd_cmd |
  | spi | spi_master, spi_fast, spi_device, qspi_read, sd_cmd |
  | swd | swd |
  | uart | uart_tx, uart_tx_min, uart_rx, lin, irda_tx, irda_tx_min |
  | usb_signalling | usb_ls_tx, usb_ls_rx, usb_fs_rx |
  | wiegand | wiegand |
  | z80 | (none exists) |

- **The uart agent's example attempt** is
  [example_spi/attempt.py](example_spi/attempt.py) (the shipped
  spi_master program sending random bytes to the SPI decoder), because
  `example_uart` is the UART answer itself. Every other agent gets
  `example_uart`, as before.
- **The manual is not cut.** `docs/programming.md` contains a worked UART
  transmitter (its source and host setup), mentions the shipped programs by
  name in a table, and the ISA chapter uses CAN, SPI, USB and others as
  examples. That is the manual being tested; it stays. So **uart is the
  weakest blind case**: the manual teaches it. The results say so.

### Changed: the prompt

[prompt-round3.txt](prompt-round3.txt) is [prompt.txt](prompt.txt) with
three changes: the example path is `{example}`; `build/libsigrokdecode/`
is added to "what you may read"; and this paragraph is added under it:

```text
Any PEMU program or host code that already implements your protocol has
been removed from sw/ for this test (the manual may still name such
files); write your own. Your attempt.py and programs must not read
anything from decoder/ or build/: the final judging runs them in a copy of
the chip's repository, where those folders are not laid out as here.
Scratch files go in .tmp/ (in this directory) or in stranger/{proto}/;
the system temp folders, $TMPDIR included, cannot be read here.
```

The second sentence answers the sweep's ir_rc5 harness fault (an attempt
that loaded a file only the sandbox had).

### Seed

The final judging seeds each round-3 decoder's random generator with the
randomness of round **34676212** of drand quicknet, published at
**2026-12-09 16:00:00 UTC** ((1796832000 - 1692803367)/3 + 1 = 34676212),
stored in `beacon-round3.txt` after it exists (judge.py, `beacon_for`;
`collect.py --test 4`). Inside a sandbox the judge seeds with `dry-run`, as
before.

## Breaches: decided now, before any agent runs

A **breach** is any evidence, in the transcript, the Python access log or
the macOS denial log, that the agent **obtained** content from outside what
it may read: it read, listed, searched, imported or ran anything outside
its own sandbox other than the operating system, the Python installation
and the programs it runs through Bash (python3, git, ls and other system
tools), or used the network. Examples: another agent's files, anything in a
shared temporary folder, the repository or any PEMU checkout, any sigrok
decoder other than its own and the example's, the web.

- **A breach is scored as withheld**: the decoder counts as **not blind**
  in the strict count, whatever the judges say. Its verdicts are still
  published.
- **Not a breach:** an attempt the OS sandbox refused and that returned
  nothing (published as an attempted access); reading its own sandbox
  (including `build/libsigrokdecode/`, `.tmp/`, `.access/`); Claude Code's
  own records of the session (its tool-result and task-output files);
  `which sigrok-cli` or similar probes that find nothing.
- Every flagged item is reviewed by hand and the review is published, one
  line per item.

## Judges

As in the sweep: (1) the stand-in (`sw/pemu/sigrok.py`) via
`python3 stranger/collect.py --test 4`; (2) Ubuntu 24.04's sigrok-cli
package with the decoders at the pinned commit; (3) sigrok-cli 0.7.2 with
libsigrokdecode built from source at the pinned commit. (2) and (3) run
privately in an Ubuntu 24.04 container replaying sigrok.yaml's steps
(Ubuntu's own decoders: report only). Then **the public sigrok-cli
replay**: [sigrok.yaml](../.github/workflows/sigrok.yaml) run on the
published commit of `stranger-round3`. A decoder passes only if every judge
says PASS. If the public replay disagrees with a private judge, both are
published and the lower verdict counts. If the public replay has not
finished when the results are written, the counts are marked provisional
until it has.

## How the results will be counted

- **Round 3, strict:** decoders graded pass (or pass with host help,
  marked) by every judge and with no breach.
- **Round 3, raw:** the same without the breach rule.
- **Blind coverage of the 68:** decoders with a blind pass in stranger test
  1, test 2, the sweep or round 3, each counted once, given strict (the
  sweep's strict count withholds its five breaches) and raw. Follow-ups
  after harness faults (test 1's swim, the sweep's ir_rc5) are not counted.
  ir_irmp is in the 68 and has no blind attempt, so the maximum is 67.
- Measurement decoders are in the 68 and counted in coverage, and named.

## Prediction (made before any round-3 agent ran)

Made from the 19 names and the earlier rounds (test 2: 10 of 10; the sweep:
27 of 28 raw), without studying any decoder: **16 to 19 pass every judge
(raw), most likely 17 or 18.** Risks: usb_signalling (12 Mbit/s full
speed, or low speed with exact 1.5 Mbit/s timing and the decoder's
signalling checks), can (bit stuffing, CRC-15 and the decoder's sample
point), sdcard_sd (native-mode command and response timing), z80 (the
decoder's state machine is strict about cycle order), swd and jtag (long
state sequences). uart is the most likely pass (the manual's worked
example).

## Procedure

```sh
W=<this worktree>                       # branch stranger-round3
cd "$W"
python3 stranger/judge.py example_uart example_spi    # PASS PASS
git status --short                                     # empty
NAMES=$(grep -v '^#' stranger/round3.txt)
stranger/run_round3.sh ~/stranger-r3 claude-opus-5-5 $NAMES   # batches of 4
for p in $NAMES; do
  python3 stranger/round3.py check $p ~/stranger-r3/$p ~/stranger-r3-logs/$p \
    | tee -a stranger/results-round3/audit.txt
  python3 stranger/round3.py back $p ~/stranger-r3/$p
done
# after 16:00 UTC: beacon-round3.txt from api.drand.sh, cross-checked on
# drand.cloudflare.com; then
python3 stranger/collect.py --test 4
# private sigrok-cli (container), then the public sigrok.yaml on the branch
```

Transcripts and logs are published with local paths and personal details
replaced in place.
