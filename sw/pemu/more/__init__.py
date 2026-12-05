"""Protocols added in the December 2026 batch, all firmware-only on the
frozen v4 chip. Each module (one per protocol) holds its device model,
constants and scenarios, and lists them in a module-level SCENARIOS.

Run one module's scenarios on the model:  python3 -m pemu.more <module>
"""

import os

from ..asm import assemble_file

PROGRAMS = os.path.join(os.path.dirname(__file__), "..", "..", "programs")


def program(name):
    return assemble_file(os.path.join(PROGRAMS, name + ".pasm"))


MODULES = ["lin", "dali", "wiegand", "jtag", "mdio", "i2s", "sbus", "dshot", "pdm",
           "irda", "hdlc", "sent", "replay", "ethtrigger", "bert", "autodetect", "xray", "limits"]


def all_scenarios():
    import importlib
    out = []
    for name in MODULES:
        out += importlib.import_module(f"{__name__}.{name}").SCENARIOS
    return out
