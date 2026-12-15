"""Chronium Morse receiver. The engine produces NUL-terminated Unicode words."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_MAC_CTRL


# Constant firmware data, indexed by the binary tree path (root = 1).
# Each row lists one depth from left to right, dot before dash.
# Underscores mark unused nodes, including both procedural signals.
_TREE = (
    "ET",
    "IANM",
    "SURWDKGO",
    "HVF_L_PJ" "BXCYZQ__",
    "54_3É__2" "__+____1" "6=/___(_" "7___8_90",
    "________" "____?___" '__"__.__' "__@___'_" "_-______" "_____)__" "___,____" ":_______",
)

_OUTPUT = 128  # first address after the tree


async def setup(bench):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "morse.pasm")
    program = assemble_file(path)
    cfg = EngineConfig(clkdiv=99, in_base=8, x=1, y=600, timeout=599)
    await bench.setup(0, program, 0, cfg)
    tree = "__" + "".join(_TREE)
    await bench.ram_write(0, [0 if ch == "_" else ord(ch) for ch in tree])
    await bench.write(A_MAC_CTRL, 4)  # engine 0 owns the RAM lookup port
    await bench.dma_wide(0, _OUTPUT, 130, rx=True)  # up to 10 x (12 + NUL)
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])
    end = (await bench.read(A_DMA0_ADDR)) & 0x3FF
    data = await bench.ram_read(_OUTPUT, end - _OUTPUT)
    return "".join(map(chr, data)).removesuffix("\0").split("\0")
