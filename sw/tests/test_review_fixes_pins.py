"""Pad behaviour at the chip boundary (ISA section 1)."""

import asyncio
import sys
from pathlib import Path

from pemu import Core, EngineConfig, assemble, ctrl, setup_writes
from pemu.bench import ModelBench
from pemu.host import ModelHost
from pemu.model import A_CTRL, A_PIN_IN, A_PIN_LATE, A_PIN_OE, A_PIN_OUT

sys.path.append(str(Path(__file__).resolve().parents[2] / "test"))
from pin_cases import differential_late_pair, differential_pair_map, differential_remap


def test_a7_early_to_late():
    core = Core()
    host = ModelHost(core)
    program = assemble(".side_set 1\nmov pins, x late side 1")
    host.apply(setup_writes(0, program, 0, EngineConfig(diff=True, side_base=2, x=1)))
    host.write(A_PIN_OUT, 0b010)
    host.write(A_PIN_OE, 0b111)
    host.write(A_CTRL, ctrl(step=1, loopback=True))
    assert core.read(A_PIN_LATE) == 0 and core.pad_early() == 0b010

    host.idle()  # execute the MOV: bit 2 is its early side-set
    assert core.read(A_PIN_OUT) == 0b101
    assert core.read(A_PIN_IN) & 0b111 == 0b101
    assert core.read(A_PIN_LATE) == 0b011
    assert core.pad_early() == 0b110
    assert core.outputs() == (0b101, 0b111, 0)
    host.idle()
    assert core.pad_early() == 0b101


def test_a11_differential_pair_map():
    b = ModelBench()
    asyncio.run(differential_pair_map(b, b.core.outputs))


def test_a12_differential_remap():
    b = ModelBench()
    asyncio.run(differential_remap(b, b.core.outputs))


def test_differential_late_pair():
    b = ModelBench()
    asyncio.run(differential_late_pair(b, b.core.outputs))


def test_a16_reset_drive_to_release():
    core = Core()
    host = ModelHost(core, ui_in=0x80)
    host.write(A_PIN_OUT, 1)
    host.write(A_PIN_OE, 1)
    assert core.outputs() == (1, 1, 0)
    core.reset(strap=1)  # the model represents the active reset clock
    assert core.outputs() == (0, 0, 0x7f)
    assert core.pad_early() == core.read(A_PIN_OUT) == 0x7f00
    host.idle(3)
    assert core.outputs() == (0, 0, 0x7f)
