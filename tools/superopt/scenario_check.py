"""Run the project's EXISTING scenarios for a protocol on the Python model,
with the shipped program swapped for the solver-found one.

    python3 tools/superopt/scenario_check.py

The scenario code (sw/pemu/scenarios.py, sw/pemu/more/*.py) is used
unchanged: only `program(name)` is redirected to the found program
and the EngineConfig the scenario builds is adjusted to the found program's
configuration (e.g. uart_tx_min needs PULL_THRESH = 8 instead of X = 7).
"""

import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))

from pemu import host, scenarios                    # noqa: E402
from pemu.asm import assemble_file                  # noqa: E402
from pemu.bench import ModelBench                   # noqa: E402

PROGRAMS = os.path.join(HERE, "..", "..", "sw", "programs")

# name -> (config changes for the found program, scenarios to run)
TARGETS = {}


def register(minname, name, cfg_patch, scen):
    """minname: sw/programs/<minname>.pasm replaces program(name)."""
    TARGETS[minname] = (name, cfg_patch, scen)


def run_target(minname):
    name, cfg_patch, scen = TARGETS[minname]
    minprog = assemble_file(os.path.join(PROGRAMS, minname + ".pasm"))
    orig_program = scenarios.program
    orig_cfg = scenarios.EngineConfig

    def program(n):
        return minprog if n == name else orig_program(n)

    def cfg(**kw):
        c = orig_cfg(**kw)
        for k, v in cfg_patch(kw).items():
            setattr(c, k, v)
        return c

    ok = True
    for mod, fn in scen:
        old = (mod.program, getattr(mod, "EngineConfig", None))
        mod.program = program
        if old[1] is not None:
            mod.EngineConfig = cfg
        try:
            b = ModelBench()
            asyncio.run(fn(b))
            print(f"PASS {minname} in {mod.__name__}.{fn.__name__} ({b.cycles} clocks)")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"FAIL {minname} in {mod.__name__}.{fn.__name__}: {type(e).__name__}: {e}")
        finally:
            mod.program = old[0]
            if old[1] is not None:
                mod.EngineConfig = old[1]
    return ok


def _uart_patch(kw):
    # only the uart_tx engine (it is the one with set_count=1 on the TX pin)
    if kw.get("set_count") == 1 and kw.get("out_right"):
        return {"pull_thresh": 8, "x": 0}
    return {}


register("uart_tx_min", "uart_tx", _uart_patch,
         [(scenarios, scenarios.uart_tx), (scenarios, scenarios.uart_tx_timing),
          (scenarios, scenarios.uart_loopback)])

register("edge_stamp_min", "edge_stamp", lambda kw: {},
         [(scenarios, scenarios.edge_stamp)])
register("edge_stamp_any_min", "edge_stamp", lambda kw: {},
         [(scenarios, scenarios.edge_stamp)])

from pemu.more import irda  # noqa: E402

register("irda_tx_min", "irda_tx", lambda kw: {"pull_thresh": 9} if kw.get("set_count") == 1 else {},
         [(irda, irda.irda_tx), (irda, irda.irda_loopback)])

if __name__ == "__main__":
    names = sys.argv[1:] or [n for n in TARGETS
                             if os.path.exists(os.path.join(PROGRAMS, n + ".pasm"))]
    sys.exit(0 if all([run_target(n) for n in names]) else 1)
