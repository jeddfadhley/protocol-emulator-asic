# SPDX-License-Identifier: Apache-2.0
"""
LibreLane plugin: a buffer next to every SRAM macro signal pin (PEMU v5).

Adapted from github.com/MarcosAsh/protocol-emulator (Apache-2.0):
librelane_plugin_sram_inputs.py / librelane_plugin_sram_outputs.py and their Tcl scripts.

Why: in v5's routed layouts the macro pins broke their liberty limits at every corner
(run 47584410527: 12 A_DOUT over the 0.064 pF max_capacitance, 18 inputs over the
0.476 ns typ / 0.595 ns slow max_transition; run 47628688812, A+B+C, the same). The
resizer fixes these only on global-route estimates, which undercount the routed load,
and the macro's liberty measures slew at 30-70 % with a 0.5 derate, so STA reads about
4/3 of what the resizer aimed for. A buffer placed at the pin keeps the macro side of
each net a few microns long.

Both steps run after OpenROAD.ResizerTimingPostGRT (src/config.json "meta").
The Tcl scripts are in src/ next to pdn_cfg.tcl.
"""
import os

from librelane.steps import Step
from librelane.steps.openroad import RepairDesignPostGRT

HERE = os.path.dirname(os.path.abspath(__file__))


@Step.factory.register()
class BufferSramInputs(RepairDesignPostGRT):
    id = "Project.BufferSramInputs"
    name = "Buffer SRAM Inputs"

    def get_script_path(self):
        return os.path.join(HERE, "src", "openroad_sram_inputs.tcl")


@Step.factory.register()
class BufferSramOutputs(RepairDesignPostGRT):
    id = "Project.BufferSramOutputs"
    name = "Buffer SRAM Outputs"

    def get_script_path(self):
        return os.path.join(HERE, "src", "openroad_sram_outputs.tcl")
