# Repro check: the five commands on a clean machine

Note added 29 Dec 2026: the write-up’s table has changed since this run. The setup commands are now in [test/README.md](../test/README.md).

Workflow: `.github/workflows/repro-check.yaml` (branch `repro-check`). Each job:

1. makes a fresh clone of the public repository;
2. installs the tools named in the write-up's "Check it yourself" setup line, exactly as written;
3. runs that line's venv command;
4. runs the five commands from the table in `docs/writeup.md`;
5. compares each output with the table's "You should see" column and with `docs/site/sitenums.py`.

Check 3's table entry is "open the run". So the job runs the local command named in its title, `./reproduce.sh --only cosim -j4`, and also confirms that CI run 48377560550 concluded `success`.

The jobs ran in three environments: a bare `ubuntu:24.04` container, GitHub's `ubuntu-24.04` runner and GitHub's `macos-latest` runner (arm64, Homebrew). The container got only `sudo curl ca-certificates python3 tzdata git` first, which a desktop install already has. Every step's output is in the run's artifacts.

**The run shows red, and why.** Run 48473470266 concluded `failure`. Its two Ubuntu jobs are green: all five checks pass in the bare container and on the runner. Its macOS job ran checks 1, 2, 4 and 5, which pass, and skipped check 3, because Homebrew no longer ships Icarus Verilog 12 (item 2 below). The job's last step, "Compare with the docs and sitenums.py", counts that skip as a failure, so the job and the run end red. A later run, [48596931811](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48596931811), is green in all three jobs. There, the check macOS can't run counts as not applicable. The table below is run 48473470266's.

## Result: run [48473470266](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48473470266) (`repro-check` at 91782585)

| Check | Command | Expected | ubuntu:24.04 container | Ubuntu 24.04 runner | macOS runner |
|---|---|---|---|---|---|
| tools | from the setup line | exit 0 | `sudo apt install python3-venv python3-dev iverilog make` 8.3 s, OSS CAD Suite 17.0 s | 9.1 s, 14.4 s | `brew install python@3.12 yosys yices2` 24.8 s |
| setup | `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt` | exit 0 | PASS 11.9 s | PASS 10.9 s | PASS 12.4 s |
| 1 | `(cd sw && python3 hello_uart.py)` | `Hi` | PASS `Hi` 0.3 s | PASS 0.2 s | PASS 0.3 s |
| 2 | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` | PASS, same text, 53 s | PASS 42 s | PASS 71 s |
| 3 | `./reproduce.sh --only cosim -j4` | RTL equals model; CI: `150 random programs x 3,000 clocks` | PASS `37/37 co-simulations equal, 40 random programs x 3,000 clocks (CI: 150)` 18 min 49 s | PASS, same, 11 min 43 s | SKIP `needs iverilog`: as the docs now say, run check 3 in the Codespace on a Mac |
| 4 | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | PASS, same text, 0.9 s | PASS 0.5 s | PASS 0.9 s |
| 5 | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` | PASS, same text, 134 s | PASS 84 s | PASS 95 s |
| | **Total, clone to last check** | | **22 min 41 s**, 2.8 GiB | **14 min 43 s**, 2.6 GiB | **3 min 30 s** (four checks), 0.85 GiB |

Disk: the repository with its venv and build is about 465 MiB, and OSS CAD Suite unpacks to 2.25 GiB (Ubuntu only). The CI evidence for check 3 holds: run 48377560550 concluded `success`. The table's "150 random programs x 3,000 clocks" and "20 million" equal sitenums `lockstep-ci` and `long-clocks`. Check 5's 28/28 equals sitenums `sigrok-checks`. Sitenums has no key for 17/17 (check 2) or 29032 (check 4), so those two were compared with the write-up only. Check 3 locally took 12 to 19 minutes against the write-up's "15 min"; the four-core runners took that long.

## What failed with the docs as they were on main (4263dd36), and the fixes

Runs [48444412293](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48444412293) (commit `93c07987`, cancelled), [48445596097](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445596097) (commit `ba8c3556`), [48446568878](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48446568878) (commit `9fedd954`) and [48457344643](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48457344643) (commit `fd95287e`). Checks 1, 2, 4 and 5 passed in every run. All fixes are to docs only: `src/` is unchanged.

1. **The write-up's setup line named no way to get yosys and yices outside the Codespace.** On a new machine, check 2 would print SKIP. Fix: the line now gives the macOS and Ubuntu install commands.
2. **Homebrew's `icarus-verilog` is now 13.0, and it rejects the RTL.** It reports 41 errors in `src/pe_engine.v` and `src/pe_core.v`, such as "Unable to bind wire/reg/memory `done` ... Check for declaration after use" (run 48446568878). CI and the Codespace use Ubuntu's Icarus 12, which accepts it. Building Icarus 12 from source on the current macOS SDK fails too (`main.c`: undeclared `_NSGetExecutablePath`, run 48457344643). Fix: on a Mac, run check 3 in the Codespace. `test/README.md` now says so and drops `icarus-verilog` from the brew line, which is what `./reproduce.sh -j4` on a Mac had relied on.
3. **OSS CAD Suite "on `PATH`" must go at the end of `PATH`.** It carries its own `iverilog`. `.devcontainer/Dockerfile` already does this. Fix: both docs now say "at the end of `PATH`".
4. **cocotb needs `python3-dev` on Ubuntu.** Without it, `find_libpython` stops the simulation build in the bare container (run 48457344643). The new Ubuntu line includes it, and `test/README.md` already had it.
