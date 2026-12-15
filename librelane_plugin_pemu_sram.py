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
