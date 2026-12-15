# SPDX-License-Identifier: Apache-2.0
"""sw/programs/autobaud.pasm on the RTL: the same stimulus as the model
tests (sw/tests/test_autobaud.py), and the RTL's words must equal the
model's, word for word.

Run: make -C test COCOTB_TEST_MODULES=test_autobaud_rtl
"""

import random

import cocotb

from pemu import autobaud as ab
from pemu.bench import ModelBench
from pemu.scenarios import program
from rtl_bench import RtlBench

# (baud, sender rate error, jitter in clocks or "2pct", data bytes, gap after sync)
CASES = [
    (1200, +0.02, "2pct", 1, 0),
    (9600, -0.02, "2pct", 2, 0),
    (115200, +0.02, 1.0, 6, 0),
    (1_000_000, -0.02, 1.0, 8, 0),
    (3_000_000, +0.02, 1.0, 8, 0),
    (3_900_000, 0.0, 1.0, 8, 0),       # near the jitter ceiling (T = 12.8 clocks)
    (4_500_000, 0.0, 0.0, 8, 0),       # the back-to-back ceiling (T = 11.1 clocks)
    (4_700_000, 0.0, 0.0, 8, 10),      # with a pause after sync (T = 10.6 clocks)
]


def _make(case):
    baud, err, jit, nbytes, gap = case
    period = ab.CLK_HZ / (baud * (1 + err))
    jitter = 0.02 * period if jit == "2pct" else jit
    rng = random.Random(baud)
    data = [rng.randrange(256) for _ in range(nbytes)]

    async def run(dut):
        b = RtlBench(dut)
        await b.start_clock()
        words, level = await ab.run(b, program("autobaud"), period, data, jitter, gap, seed=7)
        ref, ref_level = await ab.run(ModelBench(), program("autobaud"), period, data,
                                      jitter, gap, seed=7)
        dut._log.info(f"{baud} baud: true period {period:.3f}, reported {words[0]}, "
                      f"bytes {[hex(w) for w in words[1:]]}")
        assert words == ref and level == ref_level, (words, ref)
        assert abs(words[0] - period) <= ab.tolerance(jitter), words[0]
        assert words[1:] == data and level == 0, (words, data)

    run.__name__ = run.__qualname__ = f"test_autobaud_{baud}_gap{gap}"
    return cocotb.test()(run)


for _c in CASES:
    globals()[f"test_autobaud_{_c[0]}_gap{_c[4]}"] = _make(_c)
