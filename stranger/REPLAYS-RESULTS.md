# Private container replays of the sigrok-cli judges (Rounds 3 and 4)

[ROUND3.md](ROUND3.md) and [ROUND4.md](ROUND4.md) ("Judges") say that
judges (2) and (3) "run privately in an Ubuntu 24.04 container replaying
sigrok.yaml's steps". Until now they had not run
([ROUND3-RESULTS.md](ROUND3-RESULTS.md), [ROUND4-RESULTS.md](ROUND4-RESULTS.md),
"Still to do"). They ran on 2026-12-10. This file reports them.

**Result: the private replays give the same verdict as the published
ones for every counted attempt: 28 agree, 0 differ.** That is the 19
round-3 attempts, the 8 round-4 attempts (including ir_irmp's harness
fault, which the replay reproduces), and the ir_irmp follow-up. The
report-only judge (Ubuntu's own decoders) also agrees on every attempt.

## What ran

- **Where:** private run 48444487290 of the private repository
  `pemu-builds` (branch `stranger-replays`, commit `35e5436`). It ran on
  the owner's PC as a self-hosted runner, with Docker 29.1.3 under WSL2
  (x86_64, 14 cores). The run, its logs and its artifacts are not public.
  The logs are kept on that branch (commit `3fd0968`,
  `stranger-replays/results/`).
- **Image:** `ubuntu:24.04`, pinned by digest
  `sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391`
  (amd64, created 2026-11-23). The same digest was used for every
  container (`docker image inspect` in each job's `host.txt`).
- **Method:** for each commit, three fresh containers, one per job of that
  commit's own `.github/workflows/sigrok.yaml`: `export`, then `apt`, then
  `source`. A driver reads the workflow file at that commit and runs its
  `run:` steps in order, as Actions does: `bash -eo pipefail`, the `if:`
  conditions, and step outputs. The commit is fetched from the public
  repository (`git fetch --depth 1`). The traces are made again inside
  the container. The public run's traces are not used.
- **Pinned versions** (from the logs):
  - judge (2): Ubuntu's `sigrok-cli 0.7.2-1build2`, `libsigrokdecode4
    0.5.3-4build3` and `libsigrok4t64 0.5.2-5.1build2`, with the decoders
    at the pinned commit `71f451443029322d57376214c330b518efd84f88`. These
    are the same package versions as the public runs'
    `sigrok-apt-versions` artifact.
  - judge (3): sigrok-cli 0.7.2 (tag `sigrok-cli-0.7.2`) built against
    libsigrokdecode built at the pinned commit. Both are reported as
    `sigrok-cli 0.7.2` and `libsigrokdecode 0.6.0-git-71f4514`. libirmp
    is installed by that build.

| commit | what | public run | private job |
|---|---|---|---|
| `e1db2da` | Round 3 (official) | [48287347261](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48287347261) | 48444487290, `replay (e1db2da…)` |
| `aaf311b` | Round 4 (official) | [48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499) | 48444487290, `replay (aaf311b…)` |
| `ca510af` | Round 4 ir_irmp follow-up (not counted) | [48418378555](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418378555) | 48444487290, `replay (ca510af…)` |

Seeds: the Round 3 export fetched drand round 34676212 again and got
randomness `30255df0…5ab97` from all four relays, the same as
`beacon-round3.txt`. The Round 4 commits fetched round 34682212.

## Verdicts

(2) is Ubuntu's sigrok-cli with the pinned decoders. (3) is sigrok-cli
0.7.2 with libsigrokdecode built at the pinned commit. A verdict is the
`Stranger verdicts` line of `pemu.sigrok_cli compare`, which needs both
the stand-in (re-run in the export container) and sigrok-cli to say PASS.

### Round 3 (commit `e1db2da`)

| decoder | (2) published | (2) private | (3) published | (3) private | agree |
|---|---|---|---|---|---|
| am230x | PASS | PASS | PASS | PASS | yes |
| can | PASS | PASS | PASS | PASS | yes |
| dali | PASS | PASS | PASS | PASS | yes |
| graycode | PASS | PASS | PASS | PASS | yes |
| i2c | PASS | PASS | PASS | PASS | yes |
| i2s | PASS | PASS | PASS | PASS | yes |
| ir_nec | PASS | PASS | PASS | PASS | yes |
| jtag | PASS | PASS | PASS | PASS | yes |
| mdio | PASS | PASS | PASS | PASS | yes |
| onewire_link | PASS | PASS | PASS | PASS | yes |
| ps2 | PASS | PASS | PASS | PASS | yes |
| rgb_led_ws281x | PASS | PASS | PASS | PASS | yes |
| sdcard_sd | PASS | PASS | PASS | PASS | yes |
| spi | PASS | PASS | PASS | PASS | yes |
| swd | PASS | PASS | PASS | PASS | yes |
| uart | PASS | PASS | PASS | PASS | yes |
| usb_signalling | PASS | PASS | PASS | PASS | yes |
| wiegand | PASS | PASS | PASS | PASS | yes |
| z80 | PASS | PASS | PASS | PASS | yes |

### Round 4 (commit `aaf311b`) and the ir_irmp follow-up (commit `ca510af`)

| decoder | (2) published | (2) private | (3) published | (3) private | agree |
|---|---|---|---|---|---|
| jitter | PASS | PASS | PASS | PASS | yes |
| pjdl | PASS | PASS | PASS | PASS | yes |
| st7735 | PASS | PASS | PASS | PASS | yes |
| cjtag | PASS | PASS | PASS | PASS | yes |
| qi | PASS | PASS | PASS | PASS | yes |
| swim | PASS | PASS | PASS | PASS | yes |
| ir_rc5 | PASS | PASS | PASS | PASS | yes |
| ir_irmp (official, `aaf311b`) | n/a | n/a | not judged (0/0) | not judged (0/0) | yes |
| ir_irmp (follow-up, `ca510af`) | n/a | n/a | PASS (1/1) | PASS (1/1) | yes |

**ir_irmp, official commit:** the replay reproduces the harness fault in
ROUND4-RESULTS.md exactly. The export step's libirmp failed to load with
`undefined symbol: g_mutex_trylock`, nothing was exported, and judge (3)'s
ir_irmp step compared "0/0 decoder runs". So the private replay does not
change ir_irmp's official status: still **not counted**. At `ca510af` the
fixed step builds libirmp, the Linux stand-in passes (3,069,757 clocks,
the same as published), and sigrok-cli 0.7.2 with libirmp says PASS.

At `aaf311b` and `ca510af`, judges (2) and (3) also agree with the public
runs on the other 41 stranger attempts from earlier rounds (48 of 48
stranger runs identical between the stand-in and sigrok-cli, as
published). At `e1db2da` it is 41 of 41.

**Report-only judge (Ubuntu's own decoders):** every stranger verdict is
the same as in the public runs. In Round 3 that is 18 PASS and ps2 FAIL.
In Round 4 it is ir_rc5, jitter and swim PASS, and cjtag, pjdl, qi and
st7735 FAIL, for the reasons given in the results files.

**Traces:** the stranger traces made in the containers equal the public
runs' `sigrok-traces` artifacts. All 41 (Round 3), 48 (Round 4) and the
ir_irmp follow-up trace have the same sample data, metadata and stand-in
annotations. Only the zip timestamps differ.

## Deviations from the pre-registered method

The pre-registrations say only "privately in an Ubuntu 24.04 container
replaying sigrok.yaml's steps". The results files add that this "needs the
Mac's docker". The closest faithful version differs from that in these
ways:

1. **Machine.** The replays ran on the owner's PC (Docker under WSL2)
   through a private repository's self-hosted runner, not on the Mac. The
   Mac was overloaded, and the project's rules keep full judge runs off
   it. The run is private: the repository and its logs are not public.
2. **GitHub actions emulated, not run.** `actions/setup-python` became a
   venv of Ubuntu 24.04's own Python, 3.12.3. The public runs used
   CPython 3.12.16 from setup-python. This is the same minor version,
   which the workflow requires for graycode's float text. `actions/cache`
   was always a miss, so libsigrokdecode and sigrok-cli were built fresh
   in every `source` container. Artifacts were passed through a shared
   folder. The container starts from the bare image plus git, a compiler,
   pkg-config, sudo and Python (with python3-dev, venv and yaml), not
   GitHub's full runner image.
3. **Python packages** from `test/requirements.txt` were resolved on
   2026-12-10 (numpy 2.5.5, scipy 1.18.1; cocotb 2.0.1 and pytest 8.4.2
   are pinned). The traces came out identical anyway.
4. **Independent checks (outside this replay's scope).** With 14 CPUs,
   `export-independent` starts 14 worker processes. Several of them
   cloned the pinned decoders into `build/libsigrokdecode` at the same
   time ("destination path … already exists"). That made 3 to 5 of the
   33 independent checks (JTAG, SWD and PS/2 every time, plus MDIO and
   LIN in some jobs) export no trace. GitHub's 4-CPU runners did not hit
   this. It affects only `sw/pemu/independent.py`'s chip checks, not the
   stranger attempts: those were exported afterwards, one process at a
   time, and all of them were exported. Every independent check that was
   exported matched sigrok-cli (judges (2) and (3)). This is a latent race
   in `pemu.sigrok_cli export-independent` (parallel first-time fetch of
   the decoders), recorded here and not fixed.
5. **Timing.** The replays ran after the results were published, so they
   are not blind to the outcome. The driver and workflow were written
   before any replay output existed, and ran once. Nothing was changed
   or rerun after a result.

## Consequence for the counts

None. Round 3 stays 19 of 19 (strict and raw). Round 4 stays 7 of 8
(strict and raw), with ir_irmp not counted. Blind coverage stays 67 of 68
strict and raw, and 68 of 68 only with the labelled follow-up. The
"private container replays" item in ROUND3-RESULTS.md and
ROUND4-RESULTS.md ("Still to do") is now done. Those files are not edited
here.
