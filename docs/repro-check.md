# Repro check: the five commands on a clean machine

Workflow: `.github/workflows/repro-check.yaml` (branch `repro-check`). Each job makes a fresh clone of the public repository, installs the tools named in the write-up's "Check it yourself" setup line, runs that line's venv command, then runs the five commands from the table in `docs/writeup.md`. It compares each output with the text in that table and with `docs/site/sitenums.py`. Check 3's table entry is "open the run", so the job runs the local command named in its title (`./reproduce.sh --only cosim -j4`) and also confirms that CI run 48377560550 succeeded.

Status: **4 of 5 commands pass on macOS and both Ubuntu 24.04 variants. Check 3 fails with the previous docs.** The doc fix below is in run [48457344643](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48457344643), which is still queued.

## Results, run [48445596097](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445596097) (clone of `repro-check` at 79a6a898)

| Check | Command | Expected | macOS (arm64) | Ubuntu 24.04 runner | ubuntu:24.04 container |
|---|---|---|---|---|---|
| setup | `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt` | exit 0 | PASS, 12.8 s | PASS, 16.2 s | PASS, 10.5 s |
| 1 | `(cd sw && python3 hello_uart.py)` | `Hi` | PASS `Hi`, 0.3 s | PASS, 0.2 s | PASS, 0.2 s |
| 2 | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` | PASS, same text, 61.7 s | PASS, 52.9 s | PASS, 42.4 s |
| 3 | `./reproduce.sh --only cosim -j4` | 40 local programs x 3,000 clocks; CI: `150 random programs x 3,000 clocks` | **FAIL**, did not compile, 2.5 s | **FAIL**, 0.8 s | **FAIL**, 0.3 s |
| 4 | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | PASS, same text, 0.7 s | PASS, 0.7 s | PASS, 0.5 s |
| 5 | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` (sitenums `sigrok-checks` 28) | PASS, same text, 86.3 s | PASS, 109 s | PASS, 85.9 s |

Wall time from the clone to the last check: macOS 198 s (brew install 28.5 s); Ubuntu runner 213 s; container 160 s (OSS CAD Suite download 14 to 18 s). Disk: macOS 822 MiB (repository 331 MiB, of which .venv 165 MiB); Ubuntu about 2.7 GiB (OSS CAD Suite 2.25 GiB, repository 419 MiB). In this run the Ubuntu jobs also reported the `apt install` step as failed. That was the harness: `yes | apt` under `pipefail`. The packages did install, and the harness is now fixed.

The CI record for check 3 holds: run 48377560550 concluded `success`, and the docs' "150 random programs x 3,000 clocks" and "20 million" match sitenums `lockstep-ci` and `long-clocks`. Sitenums has no key for 17/17 (check 2) or 29032 (check 4), so those two were compared with the write-up only.

## Why check 3 failed

On macOS (run [48446568878](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48446568878), build/reproduce/cosim.log), Homebrew's `icarus-verilog` is now 13.0. It stops while elaborating `src/pe_engine.v` and `src/pe_core.v` with 41 errors such as "Unable to bind wire/reg/memory `done` ... Check for declaration after use". CI and the Codespace use Ubuntu's Icarus 12, which accepts the same RTL. `src/` is frozen, so the fix goes in the docs.

On Ubuntu, the cosim.log of that run was lost, because the next stage clears `build/reproduce`. Ubuntu's own Icarus is 12, but the old instruction put OSS CAD Suite first on `PATH`, and its `iverilog` then replaces Ubuntu's. That is the likely cause, by the same pattern, but no log confirms it yet. `.devcontainer/Dockerfile` already puts OSS CAD Suite at the end of `PATH` for this reason.

## Doc fixes on this branch

- `docs/writeup.md`, the "Check it yourself" setup line: it named no way to install yosys, yices or Icarus outside the Codespace. It now gives the macOS and Ubuntu install commands, says the simulations need Icarus 12, and says OSS CAD Suite goes at the end of `PATH`.
- `test/README.md`: the macOS native-tools line no longer installs Homebrew's Icarus 13. A new section, "Icarus Verilog 12 on macOS", gives a build from source. The Ubuntu line now says "at the end of `PATH`".
- Not yet verified: whether those Icarus 12 build steps work on a fresh Mac, and whether check 3 then passes on all three variants. Run 48457344643 tests both. It follows the new docs literally and saves every stage's log.
