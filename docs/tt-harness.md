# Chronium under Tiny Tapeout's own tools

This page checks Chronium the way Tiny Tapeout's staff and tools will
exercise it on the IHP shuttle: the CI workflows of the official project
template, the datasheet build, and the demo board's MicroPython SDK. Each
row gives the requirement, its source, the status and the evidence.

Sources, as read on 9 Dec 2026:

- [TT-ACT] `TinyTapeout/tt-gds-action`, tag `ttihp27a` (715292c, 8 Dec 2026):
  `action.yml`, `precheck/`, `gl_test/`, `docs/`, `viewer/`, `eqy_test/`.
- [TT-TPL] `TinyTapeout/ttihp-verilog-template` (3b87b05, 3 Dec 2026):
  `.github/workflows/{test,gds,docs,fpga}.yaml`, `test/Makefile`,
  `test/tb.v`, `test/requirements.txt`, `info.yaml`, `docs/info.md`.
- [TT-SDK] `TinyTapeout/tt-micropython-firmware` v3.1.2 (released 4 Dec 2026):
  `src/ttboard/demoboard.py`, `project_mux.py`, `util/platform/desktop.py`.
- [TT-DB] <https://tinytapeout.com/guides/get-started-demoboard-etr/>: `tt.shuttle.<name>.enable()`,
  `tt.reset_project()`, `tt.clock_project_PWM()`, `tt.clock_project_once()`,
  `tt.clock_project_stop()`, `tt.mode = RPMode.ASIC_RP_CONTROL`, `tt.ui_in`, `tt.uo_out`.
- [TT-CLK] <https://tinytapeout.com/specs/clock/>: maximum input frequency 66 MHz;
  board clock 1 Hz to 66.5 MHz.
- [TT-GPIO] <https://tinytapeout.com/specs/gpio/>: maximum input frequency 66 MHz,
  maximum output frequency 33 MHz, inputs not 5 V tolerant. These are the
  SkyWater pad ratings; the pages give no separate figure for the IHP pads.
- [MP-PWM] MicroPython `ports/rp2/machine_pwm.c` (master): how `PWM.freq()` and
  `PWM.duty_u16()` set and report the RP2350 PWM.

## The runs

| Run | What | Result |
|-----|------|--------|
| [48417145010](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48417145010) (commit `7389778f`) | The template's `test`, `docs` and `gds` workflows, copied job for job (gds, precheck, gl_test; viewer left out, see below), on main a4fd03f3 + this page | all five jobs passed: test (RTL) 187 tests, 0 failed, 1 skipped; gds 1 h 27 min; precheck passed; gl_test 187 tests, 0 failed, 3 skipped (5 h 14 min) |
| [48418138263](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418138263) (commit `fe73fa63`) | `docs.yaml` on this branch: the TT docs action with `pdk: ihp-sg13cmos5l`, and `tools/tt_sdk_check.py` on main's loader and on tt-demoboard 46ae9120 | docs, tt-sdk (both loaders: all checks passed) and writeup-pdf passed |
| [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) | Our `gds.yaml` on the lock commit 05ab6850 (same `src/` as main): gds, precheck, gl_test | gds, precheck and gl_test passed |

GitHub dispatches only workflow file names that exist on the default branch,
so on this branch the template jobs sit in `.github/workflows/gds.yaml` in
place of ours. Do not merge that file. Everything else on the branch
(`docs.yaml`, `tools/tt_sdk_check.py`, this page) can be merged.

## 1. Project files (info.yaml, docs/info.md, test/)

| Requirement [source] | Status | Evidence |
|----------------------|--------|----------|
| `info.yaml` `yaml_version: 6`; all 24 pinout keys present [TT-TPL info.yaml] | Pass | `info.yaml`; `tt_tool.py --check-docs` "Documentation check passed successfully." (run 48417145010, job docs) |
| `top_module` starts with `tt_um_` and includes the GitHub user name [TT-TPL info.yaml] | Pass | `tt_um_jeddfadhley_protocol_emu` |
| `tiles` one of the listed sizes [TT-TPL info.yaml] | Pass | `8x4` |
| Every `source_files` entry is in `src/` [TT-TPL info.yaml] | Pass | all 11 files present (checked on main a4fd03f3) |
| `clock_hz` set [TT-TPL info.yaml] | Pass | 50000000; datasheet header prints "50 MHz" |
| `discord` (optional) [TT-TPL info.yaml] | Empty | optional; TT uses it to assign the Tapeout role |
| `docs/info.md` has How it works, How to test, External hardware [TT-TPL docs/info.md] | Pass | `docs/info.md` |
| Images under 512 kB each, 1 MB in all [TT-TPL docs/info.md] | Pass | one image, `docs/pinout.png`, 88,877 bytes |
| `test/Makefile`: RTL with `make`, gate level with `GATES=yes make`, netlist at `test/gate_level_netlist.v`, `-DGL_TEST -DFUNCTIONAL -DSIM` [TT-TPL test/Makefile; TT-ACT gl_test] | Pass, with two differences | `test/Makefile`. (a) the gate-level cell models are a copy of `sg13cmos5l_stdcell.v` with the `specify` blocks removed, made by the Makefile, because Icarus leaves the `delayed_*` nets of the timing checks undriven (Makefile comment); (b) the SRAM macros' simulation models are added from `macro/`. `PROJECT_SOURCES` leaves out the two `RM_IHPSG13_*.v` files that `info.yaml` lists: in RTL simulation `pe_sram.v` uses its behavioural memory (`pe_sram.v` header). |
| `test/tb.v` instantiates the top module with the 8 standard ports, top level `tb` [TT-TPL test/tb.v] | Pass | `test/tb.v` (adds a pulled-up copy of `uio[0]` for one test) |
| `results.xml` has no failure: `python -m cocotb_tools.check_results results.xml` [TT-TPL test.yaml; TT-ACT gl_test] | Pass | run 48417145010, jobs test and gl_test |
| `test/requirements.txt` installs cocotb [TT-ACT gl_test] | Pass | cocotb 2.0.1 (template: 2.1.0); `cocotb_tools.check_results` exists in 2.0.1 |

## 2. The CI the template runs

Skipped tests: `test_vga_frame` in both runs (it runs only when `VGA_FRAME`
is set; `test.yaml` runs it for three designs), and at gate level
`test_a14_synchronized_ram_pre_read` and `test_ram_read_arbitration_slot`,
which probe internal RTL signals that the netlist does not keep.

| Template job [TT-TPL, TT-ACT] | Status | Evidence |
|-------------------------------|--------|----------|
| `test`: `make clean; make; check_results` (RTL, apt Icarus) | Pass | run 48417145010, job test |
| `gds`: `tt_tool.py --create-user-config`, `--harden` (LibreLane 3.1.0rc1 for sg13cmos5l), lint, stats, `--create-tt-submission`, `--create-png` | Pass | run 48417145010, job gds |
| `precheck`: `precheck.py --tech ihp-sg13cmos5l` on the submission GDS | Pass | run 48417145010, job precheck |
| `gl_test`: netlist from `tt_submission`, TT's Icarus 13.0 package, `GATES=yes make`, `check_results` | Pass | run 48417145010, job gl_test |
| `docs`: `tt_tool.py --check-docs` and `--create-pdf` (pandoc + Typst 0.13.1) | Pass | run 48417145010, job docs: check passed, `datasheet.pdf` built (section 4) |
| `viewer`: uploads the GDS and deploys a GitHub Pages redirect to gds-viewer.tinytapeout.com | Not rerun | it would replace the site on GitHub Pages; our `pages.yaml` publishes the viewer with the write-up |
| `fpga` (ICE40UP5K bitstream) | Not run | off by default in the template (`branches: none`); not a submission step |
| `eqy_test` | Not applicable | the action is hard-wired to sky130A cells and an artifact named `GDS` that the current GDS action no longer makes [TT-ACT eqy_test/action.yml]; the template does not call it. Our own netlist-vs-RTL equivalence is in `gates-eq.yaml` |

Differences between our main workflows and the template:

| Item | Template | Ours (main) | Matters? |
|------|----------|-------------|----------|
| `docs.yaml` passes `pdk` to the docs action | `pdk: ihp-sg13cmos5l` | none, so the action checks against its default, `sky130A` | Yes, small: fixed in `docs.yaml` on this branch |
| Runner, action versions | `ubuntu-26.04`, `checkout@v7`, `setup-python@v7` | `ubuntu-24.04`, `@v6` | No: the TT actions pin their own tools; run 48417145010 uses the template's |
| `gds.yaml` extras | none | a post-route setup/hold slack check step | No: an extra step |
| `test.yaml` | one RTL run | the same RTL run plus co-simulation, model, mutation, formal, Verilator jobs | No: a superset |
| `viewer` job | in `gds.yaml` | in `pages.yaml` | No |

## 3. Demo board (RP2350) and the MicroPython SDK

`tools/tt_sdk_check.py` imports the SDK's own `ttboard` package from a
v3.1.2 checkout and runs it unmodified on CPython in the desktop mode the SDK
ships for testing (`ttboard/util/platform/desktop.py`,
`ttboard/pins/desktop_pin.py`). The shuttle index is the real `ttihp26a`
index from index.tinytapeout.com with one entry added for
`tt_um_jeddfadhley_protocol_emu` at the first free address (the chip is not
on a shuttle yet). The SDK's `ui_in`/`uo_out` byte functions are pointed at
the reference model with a pin-level SPI slave (`PinChip` from
`sw/tests/test_ttboard_loader.py`). Two gaps in the SDK's desktop mode are
filled: `desktop.py` reads `RP2040SystemClockDefaultHz` without defining it,
and the clock pin's `pwm()` returns `None` off the RP2. The PWM stand-in
follows [MP-PWM]'s formulas, so `freq()` and `duty_u16()` report what the
RP2350 would.

| Requirement [source] | Status | Evidence |
|----------------------|--------|----------|
| Every attribute `chronium.py` uses on the board object exists in the SDK: `apply_configs`, `clock_project_PWM`, `clock_project_once`, `clock_project_stop`, `mode`, `reset_project`, `shuttle`, `ui_in`, `uio_oe_pico`, `uo_out`; plus `tt.shuttle.<project>.enable()` and `RPMode.ASIC_RP_CONTROL` [TT-SDK, TT-DB] | Pass | `tt_sdk_check.py` check 1 |
| Select sequence as the SDK sees it: `reset_project(True)`, `clock_project_stop()`, `enable()` of our design with the config callback off, `uio_oe_pico = 0`, 10 `clock_project_once()` with `CS_N` high and `ui_in[7]` low, `reset_project(False)`, `clock_project_PWM(50e6)` | Pass | check 2; trace `[reset True, clock_stop, enable(tt_um_jeddfadhley_protocol_emu, callback off), reset False, pwm 50000000] + 10 clock_once` |
| 50 MHz with an exact 50% duty: the SDK's own search picks a 100 MHz system clock, PWM TOP 1 | Pass | check 2: `machine.freq()` 100,000,000, `auto_clocking_freq` 50,000,000, `duty_u16()` 32768 |
| Why the callback must be off: with it on, the SDK's `apply_user_config` releases reset and starts a PWM clock at the index's `clock_hz` during `enable()` | Shown | a copy of `chronium.py` without `apply_configs = False` fails check 2 (trace shows `reset True, reset False, pwm 50000000` inside the enable) |
| `hello()` text out of `uo_out[4]`, decoded as 8N1 by the board UART | Pass | check 3: `b'Hello from Chronium\r\n'` |
| `VGA`, `MUSIC`, `LOOPBACK` load and read back started | Pass | check 3 |
| Another design selected, then `ensure()` reselects, resets and reloads | Pass | check 4 |
| The datasheet's commands: `pemu_board.bringup()` (UART, record/replay, USB, Ethernet self-tests) | Pass | check 5 |
| Same on tt-demoboard 46ae9120 | Pass | run 48418138263, second step |
| Clock within the board range 1 Hz to 66.5 MHz and the 66 MHz input rating [TT-CLK, TT-GPIO] | Pass | 50 MHz run clock; the layout passes the template STA at 66 MHz, and setup passes at 50 MHz under our own constraints (`docs/info.md`) |
| Host SPI pins `ui_in[4:6]` are driven by the RP2350, so the input DIP switches must be off [TT-DB: switches left on also break shuttle detection on old firmware] | Documented | `docs/tt-demoboard.md`, "What you need" |
| Outputs: 33 MHz maximum toggle rate [TT-GPIO, SkyWater figure] | Not checked here | no program on the demo board was audited for its fastest output edge rate |

Not covered: the real RP2350, its GPIO timing, the commander web app
(commander.tinytapeout.com, which drives the board's MicroPython over Web Serial), and the
RTL SPI slave (covered by `test/test.py`, run in section 2).

Run it locally:

```
git clone --depth 1 -b v3.1.2 --recurse-submodules --shallow-submodules \
    https://github.com/TinyTapeout/tt-micropython-firmware.git /tmp/ttfw
curl -o /tmp/idx.json "https://index.tinytapeout.com/ttihp26a.json?fields=type,address,subtile_addr,subtile_addr_bits,subtile_group,clock_hz,title,danger_level"
python3 tools/tt_sdk_check.py --sdk /tmp/ttfw --loader sw/ttboard --model-tests sw/tests --index /tmp/idx.json
```

## 4. Datasheet

The docs job in run 48417145010 built `datasheet.pdf` with TT's own
`tt_tool.py --create-pdf` (pandoc, then Typst 0.13.1). The PDF is 5 A4
pages and 121,489 bytes. It contains:

- the header: Chronium, the author, "50 MHz", "HDL Project", the repository
  URL, and the description as the quote;
- How it works, the pinout figure (rendered, 1200x630), the pin table, How
  to test, External hardware;
- TT's own "Project Pinout" table from `info.yaml`.

The project address prints as `0000` because no shuttle address is assigned
yet. All the text renders and no section is missing.

## Gaps

1. `docs.yaml` on main calls the docs action without `pdk`, so `--check-docs`
   runs for sky130A. Fixed on this branch.
2. The self-tests in `sw/board/pemu_board.py` printed "PEMU self-test PASSED"
   and similar lines, where the public name is Chronium. They now print
   "Chronium" (`sw/board/pemu_board.py`, `sw/pemu/fpga.py`; not RTL, not
   `model.py`).
3. Neither the demo board loader nor the datasheet commands have run on a
   real demo board. Everything in section 3 runs on the SDK's desktop mode.
4. No program's fastest output edge rate was checked against the 33 MHz
   output figure in [TT-GPIO]. That figure is the SkyWater one; the IHP figure
   was not found.
5. `discord` in `info.yaml` is empty. It is optional.
