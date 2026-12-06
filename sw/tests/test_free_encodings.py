"""v5: encodings that were free (or NOPs) in v4 and that v5 stages use must
not appear in any shipped v4 firmware binary (docs/v5-stage-designs.md 1)."""

import glob
import os

from pemu.asm import assemble

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def newly_used(w):
    op, dst = w >> 13, (w >> 5) & 7
    if op == 7 and dst == 7:
        return "page (SET dst 7)"           # 1b
    if op == 5 and dst == 3 and (w >> 3) & 3 == 3:
        return "mov crc op 3"               # stage 2
    if op == 4 and w & 16:
        return "op 4 bit 4"                 # stage 3
    return None


def test_shipped_firmware_uses_no_new_encoding():
    for path in sorted(glob.glob(os.path.join(ROOT, "sw", "programs", "*.pasm"))):
        src = open(path).read()
        if "ljmp" in src or "\npage " in src or "crc swap" in src:
            continue  # written for v5
        for w in assemble(src).code:
            assert newly_used(w) is None, f"{os.path.basename(path)}: {newly_used(w)} in {w:#06x}"
