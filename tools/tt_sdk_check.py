#!/usr/bin/env python3
"""Run the demo-board loader (sw/ttboard/chronium.py) on Tiny Tapeout's own
MicroPython SDK in its desktop mode, with the reference model behind the pins.

    python3 tools/tt_sdk_check.py --sdk <tt-micropython-firmware checkout> \
        --loader <dir with chronium.py, chronium_programs.py> \
        --model-tests <sw/tests dir with test_ttboard_loader.py> \
        --index <a TT shuttle index .json>

What is real here: ttboard (DemoBoard, ProjectMux, Design, pins, ports,
reset/clock code, the PWM system-clock search) runs unmodified from the SDK
checkout on CPython. The SDK ships this desktop mode itself
(ttboard/util/platform/desktop.py, pins/desktop_pin.py) for testing off
the board. What is not: the RP2350, real GPIO timing, and the chip. The
SDK's desktop byte functions for ui_in/uo_out are pointed at the reference
model with a pin-level SPI slave (PinChip in sw/tests/test_ttboard_loader.py
on branch tt-demoboard), and `machine` is a stub (freq, Pin, UART).

The shuttle index is a real one from index.tinytapeout.com with one entry
added for tt_um_jeddfadhley_protocol_emu (the chip is not on a shuttle yet).

Checks:
 1. every attribute chronium.py reads or writes on the DemoBoard object
    exists on the SDK's DemoBoard;
 2. the select sequence, as the SDK sees it: mode ASIC_RP_CONTROL, reset
    held, clock stopped, the design enabled through the mux with the
    per-project config callback off, uio_oe_pico 0, 10 clocks in reset with
    CS_N high and ui_in[7] low, reset released, then a 50 MHz PWM clock on a
    100 MHz system clock (exact 50% duty);
 3. hello() sends "Hello from Chronium" on uo_out[4] and the board UART
    decodes it; VGA and MUSIC load and read back as started;
 4. after another design is selected, ensure() reselects and reloads.
Exit status 0 only if all pass.
"""

import argparse
import ast
import json
import os
import sys
import tempfile
import types

ap = argparse.ArgumentParser()
ap.add_argument("--sdk", required=True)
ap.add_argument("--loader", required=True)
ap.add_argument("--model-tests", required=True)
ap.add_argument("--index", required=True)
ap.add_argument("--hz", type=int, default=50_000_000)
args = ap.parse_args()

PROJECT = "tt_um_jeddfadhley_protocol_emu"
sdk_src = os.path.join(os.path.abspath(args.sdk), "src")
sys.path[:0] = [sdk_src, os.path.join(os.path.abspath(args.sdk), "microcotb", "src"),
                os.path.abspath(args.loader), os.path.abspath(args.model_tests),
                os.path.join(os.path.abspath(args.model_tests), "..")]

fails = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


# --- a shuttle index with our project in it -------------------------------
work = tempfile.mkdtemp(prefix="ttsdk-")
index = json.load(open(args.index))
taken = {int(p["address"]) for p in index["projects"]}
addr = next(a for a in range(1, 1024) if a not in taken)
index["projects"].append({"macro": PROJECT, "address": addr, "clock_hz": args.hz,
                          "title": "Chronium"})
index_path = os.path.join(work, "shuttle.json")
json.dump(index, open(index_path, "w"))
# config.ini: SDK defaults, no default project, the board forced to demo board v3
with open(os.path.join(work, "config.ini"), "w") as f:
    f.write("[DEFAULT]\nproject =\nmode = ASIC_RP_CONTROL\nlog_level = WARN\n"
            "force_shuttle = %s\nforce_demoboard = ttDBv3\n" % index.get("id", "tt"))
os.chdir(work)

# --- the SDK, with its desktop byte functions on the model -----------------
import ttboard.util.platform as platform  # noqa: E402
from test_ttboard_loader import PinChip, FakeUart, CLOCKS_PER_PIN_WRITE  # noqa: E402

state = types.SimpleNamespace(chip=None, in_reset=False, pwm=False, ui=0, calls=[])


def selected_chip():
    d = tt.shuttle.enabled if "tt" in globals() else None
    return state.chip if d is not None and d.name == PROJECT else None


def write_ui(v):
    state.ui = v
    chip = selected_chip()
    if chip is not None:
        chip.pins(v, CLOCKS_PER_PIN_WRITE if state.pwm and not state.in_reset else 0)


def read_ui():
    return state.ui


def read_uo():
    chip = selected_chip()
    return chip.outputs() if chip is not None else 0


platform.write_ui_in_byte = write_ui
platform.read_ui_in_byte = read_ui
platform.read_uo_out_byte = read_uo
# Two gaps in the SDK's desktop mode (v3.1.2), filled here: desktop.py reads
# RP2040SystemClockDefaultHz without defining it, and the clock pin's pwm()
# returns None off the RP2. The PWM below follows MicroPython's rp2
# machine_pwm.c (freq/duty_u16 set and get, integer TOP, DIV 1) so the
# loader's exact-50%-duty check sees what the RP2350 would report.
import ttboard.util.platform.desktop as _desktop  # noqa: E402
_desktop.RP2040SystemClockDefaultHz = 150_000_000          # RP2350 default


class RP2PWM:
    def __init__(self, pin):
        self.top, self.div16, self.cc, self.duty = 0, 16, 0, None

    def _hz(self):
        return platform.get_RP_system_clock()

    def freq(self, f=None):
        F = self._hz()
        if f is None:
            d = self.div16 * (self.top + 1)
            return (16 * F + d // 2) // d
        assert (F + f // 2) // f < 65534, "only DIV 1 is modelled"
        self.div16, self.top = 16, (F + f // 2) // f - 1
        if self.duty is not None:
            self.duty_u16(self.duty)

    def duty_u16(self, d=None):
        if d is None:
            return (self.cc * 65535 + (self.top + 1) // 2) // (self.top + 1)
        self.duty = min(int(d), 65535)
        self.cc = (self.duty * (self.top + 1) + 65535 // 2) // 65535

    def deinit(self):
        pass


import ttboard.pins.standard as _standard  # noqa: E402
_standard.IsRP2 = True
_standard.machine = types.SimpleNamespace(PWM=RP2PWM)
import builtins  # noqa: E402
_print = builtins.print
builtins.print = lambda *a, **k: None if a and str(a[0]).startswith(("Sim ", "Set machine")) else _print(*a, **k)

from ttboard.demoboard import DemoBoard  # noqa: E402
from ttboard.project_mux import ProjectMux  # noqa: E402
from ttboard.mode import RPMode  # noqa: E402

ProjectMux.indexfile_for_shuttle = classmethod(lambda cls, name: index_path)


def wrap(cls, name, before=None, after=None, log=None):
    real = getattr(cls, name)

    def f(self, *a, **k):
        if log:
            state.calls.append(log(*a, **k))
        if before:
            before(*a, **k)
        r = real(self, *a, **k)
        if after:
            after(r, *a, **k)
        return r
    setattr(cls, name, f)


def on_reset(put):
    state.in_reset = bool(put)


def on_once(*a, **k):
    chip = selected_chip()
    if chip is not None:
        chip.reset_clock() if state.in_reset else chip.clock()


def on_pwm(r, hz, *a, **k):
    state.pwm = hz > 0


def on_stop(r):
    state.pwm = False


def on_enable(r, design, *a, **k):
    if design.name == PROJECT:
        state.chip = PinChip()              # selecting powers the design up empty


wrap(DemoBoard, "reset_project", before=on_reset, log=lambda p: ("reset", bool(p)))
wrap(DemoBoard, "clock_project_stop", after=on_stop, log=lambda: ("clock_stop",))
wrap(DemoBoard, "clock_project_once", after=on_once, log=lambda *a: ("clock_once", state.ui))
wrap(DemoBoard, "clock_project_PWM", after=on_pwm, log=lambda hz, *a, **k: ("pwm", int(hz)))
wrap(ProjectMux, "enable", after=on_enable,
     log=lambda d, *a, **k: ("enable", d.name, tt.apply_configs))

tt = DemoBoard.get()
state.calls.clear()


machine = types.ModuleType("machine")
machine.freq = lambda: platform.get_RP_system_clock()
machine.Pin = lambda n: types.SimpleNamespace(n=n)
machine.UART = lambda *a, **k: FakeUart(types.SimpleNamespace(chip=selected_chip()), *a, **k)
sys.modules["machine"] = machine

import chronium  # noqa: E402
chronium.sleep_ms = lambda ms: None

# --- 1. attributes chronium.py uses on the DemoBoard -----------------------
src = open(chronium.__file__).read()
used = set()
for node in ast.walk(ast.parse(src)):
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "tt":
        used.add(node.attr)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) \
            and node.value.attr == "tt" and isinstance(node.value.value, ast.Name):
        used.add(node.attr)
for a in sorted(used):
    check(hasattr(tt, a), "DemoBoard.%s exists in the SDK" % a)
check(hasattr(tt.shuttle, PROJECT) and hasattr(getattr(tt.shuttle, PROJECT), "enable"),
      "tt.shuttle.%s.enable() exists (shuttle index lookup)" % PROJECT)
check(hasattr(RPMode, "ASIC_RP_CONTROL"), "ttboard.mode.RPMode.ASIC_RP_CONTROL exists")

# --- 2. the select sequence ------------------------------------------------
chip = chronium.Chronium(chronium.Board(clock_hz=args.hz))
calls = state.calls
print("SDK call trace:", [c for c in calls if c[0] != "clock_once"][:12],
      "+ %d clock_once" % sum(c[0] == "clock_once" for c in calls))
check(tt.mode == RPMode.ASIC_RP_CONTROL, "mode is ASIC_RP_CONTROL")
check([c[0] for c in calls[:3]] == ["reset", "clock_stop", "enable"],
      "reset held, clock stopped, then the design enabled")
en = [c for c in calls if c[0] == "enable"]
check(len(en) == 1 and en[0][1] == PROJECT and en[0][2] is False,
      "mux enables %s with the config callback off" % PROJECT)
check(tt.shuttle.enabled is not None and tt.shuttle.enabled.name == PROJECT,
      "tt.shuttle.enabled is the design")
check(int(tt.uio_oe_pico.value) == 0, "uio_oe_pico = 0 (RP2350 drives no uio pin)")
once = [c for c in calls if c[0] == "clock_once"]
check(len(once) == 10 and all(v == 1 << 4 for _, v in once),
      "10 clocks in reset with CS_N high, ui_in[7] low")
check(calls[-2:] == [("reset", False), ("pwm", args.hz)], "reset released, then the PWM clock")
check(platform.get_RP_system_clock() == 2 * args.hz and tt.auto_clocking_freq == args.hz,
      "SDK picks a %d Hz system clock; PWM at %d Hz" % (platform.get_RP_system_clock(), tt.auto_clocking_freq))
check(tt.apply_configs is True, "config callback restored after select")

# --- 3. programs through the pins ------------------------------------------
got = chronium.hello("Hello from Chronium\r\n", chip)
check(got == b"Hello from Chronium\r\n", "hello(): the board UART decodes %r" % got)
for name in ("VGA", "MUSIC", "LOOPBACK"):
    chip.load(name)
    check(chip.is_loaded(), "%s loads and CTRL reads back started" % name)

# --- 4. reselect after another design --------------------------------------
tt.shuttle.tt_um_factory_test.enable() if hasattr(tt.shuttle, "tt_um_factory_test") else tt.shuttle.disable()
check(not chip.board.selected(), "another design selected: Chronium deselected")
check(chip.ensure() and chip.board.selected() and chip.is_loaded(),
      "ensure() reselects, resets and reloads")

# --- 5. the datasheet's own commands (docs/info.md, "How to test") ---------
# pemu_board.py sits next to the loader in sw/board; bringup() runs the
# UART, record/replay, USB and Ethernet self-tests through the same SDK link.
board_dir = os.path.join(os.path.abspath(args.loader), "..", "board")
if os.path.exists(os.path.join(board_dir, "pemu_board.py")):
    sys.path.insert(0, board_dir)
    import pemu_board  # noqa: E402
    res = pemu_board.bringup(chip.board)
    for name, ok in sorted(res[None].items()):
        check(ok, "pemu_board.bringup(): %s self-test" % name)

print("%d checks failed" % len(fails) if fails else "all checks passed")
sys.exit(1 if fails else 0)
