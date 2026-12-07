# SPDX-License-Identifier: Apache-2.0
"""
LibreLane plugin (PEMU v5-speed): a buffer next to every SRAM macro signal pin.

Adapted from github.com/MarcosAsh/protocol-emulator (Apache-2.0),
librelane_plugin_sram_inputs.py / _outputs.py, via branch v5-slow.

Why: in every routed v5 layout the macro pins broke their liberty limits (A+B+C, run
47628688812: 14 A_DOUT over the 0.064 pF max_capacitance, up to 0.109 pF; A_DIN / A_REN up to
1.8 ns slew against 0.595 ns at the slow corner), so the macros' own timing figures were
extrapolated. A buffer placed at the pin keeps the macro side of each net a few microns long.

Unlike the v5-slow / MarcosAsh steps (after the last timing repair), this one runs right after
detailed placement, before clock tree synthesis, so every later repair (post-CTS timing, post-GRT
design and timing repair) sees the buffers and may size them. The macro-side nets are named
sram_in_<n> / sram_out_<n>; src/config.json marks them don't-touch (RSZ_DONT_TOUCH_RX) so no
repair removes a buffer or adds another between it and the pin. Enabled in src/config.json
"meta" ("+OpenROAD.DetailedPlacement": "Project.BufferSram").
"""
import os

from librelane.steps import Step
from librelane.steps.openroad import DetailedPlacement

HERE = os.path.dirname(os.path.abspath(__file__))


@Step.factory.register()
class BufferSram(DetailedPlacement):
    id = "Project.BufferSram"
    name = "Buffer SRAM pins"

    def get_script_path(self):
        return os.path.join(HERE, "src", "openroad_sram_buffers.tcl")


# PEMU v5-clock (7 Dec 2026): useful clock skew after CTS (src/openroad_sram_clock_advance.tcl,
# ported from github.com/josusanmartin/wirelingo, Apache-2.0). Opt-in from src/config.json "meta":
# "+OpenROAD.CTS": "Project.SramClockAdvance".
from typing import Optional

from librelane.config import Variable
from librelane.steps.openroad import OpenROADStep
from librelane.steps.step import CompositeStep


@Step.factory.register()
class SramClockAdvanceTcl(OpenROADStep):
    id = "Project.SramClockAdvanceTcl"
    name = "Advance the SRAM clocks, delay chosen registers' clocks"

    config_vars = OpenROADStep.config_vars + [
        Variable(
            "PEMU_SRAM_ADVANCE",
            bool,
            "Drive each SRAM macro's A_CLK from a new buffer on the net after the clock port's "
            "first buffer, skipping CTS's balancing chain.",
            default=True,
        ),
        Variable(
            "PEMU_SRAM_ADVANCE_TOWARD",
            float,
            "Where each SRAM's advance buffer goes: this fraction of the way from that net's "
            "driver to the macro's A_CLK pin (0 = at the driver).",
            default=0.5,
        ),
        Variable(
            "PEMU_LATE_CLOCK_REGEX",
            Optional[str],
            "Registers whose Q net name matches this regular expression get "
            "PEMU_LATE_CLOCK_STAGES more clock buffers (empty: none).",
            default=None,
        ),
        Variable(
            "PEMU_LATE_CLOCK_STAGES",
            int,
            "Clock buffers added in front of the PEMU_LATE_CLOCK_REGEX registers.",
            default=0,
        ),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "src", "openroad_sram_clock_advance.tcl")


@Step.factory.register()
class SramClockAdvance(CompositeStep):
    id = "Project.SramClockAdvance"
    name = "Useful clock skew, then legalize"
    Steps = [SramClockAdvanceTcl, DetailedPlacement]
