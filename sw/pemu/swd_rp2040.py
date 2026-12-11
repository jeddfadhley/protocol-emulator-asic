"""Chronium reads the debug port of a real RP2040 over SWD (multidrop):
`pemu.swd_target --target rp2040`. See sw/pemu/swd_target.py.

    cd sw
    python3 -m pemu.swd_rp2040 --bit pemu_basys3.bit
"""

import sys

from .swd_target import (CORE0, CORE1, DPIDR_OPENOCD, NOBODY, SWCLK, SWDIO,  # noqa: F401
                         run)
from . import swd_target


def main(argv=None, link=None, out=None):
    return swd_target.main(argv, link, out, target="rp2040", prog="python3 -m pemu.swd_rp2040")


if __name__ == "__main__":
    sys.exit(main())
