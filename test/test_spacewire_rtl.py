# SPDX-License-Identifier: Apache-2.0
"""spw_tx and spw_rx (sw/programs/added, not shipped) on the RTL, in lockstep
with the Python model (test/spacewire/PREREG.md, R-TX, R-RX, R-LOOP).

The full chip (tb.v) is loaded and configured over the SPI host port. The
cases are the model script's own coroutines (test/spacewire/spw_model.py)
run on a StrangerBench: every clock the model is clocked alongside and the
RTL's pins and host-read data must equal the model's.

    cd test && make COCOTB_TEST_MODULES=test_spacewire_rtl SPW_OUT=../build/spacewire/rtl.jsonl \
        [COCOTB_TEST_FILTER=...]
"""

import json
import os
import sys

import cocotb

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "spacewire"))

import spw_model as sm  # noqa: E402
import stim  # noqa: E402
from test_stranger_rtl import StrangerBench  # noqa: E402
from test_uart_stream_rtl import _Rdata  # noqa: E402


async def run(dut, name, coro_fn, *a):
    b = StrangerBench(dut, lockstep=True, cap=0)
    b.sig = b.sig[:-1] + (_Rdata(b.sig[-1]),)
    await b.start_clock()
    r = await coro_fn(b, *a)
    r.update(case=name, clocks_compared=b.compared, reads_compared=b.reads,
             lockstep_match=b.mismatch is None, first_mismatch=b.mismatch)
    dut._log.info("spacewire %s", json.dumps(r))
    out = os.environ.get("SPW_OUT")
    if out:
        with open(out, "a") as f:
            f.write(json.dumps(r) + "\n")
    assert b.mismatch is None, f"{name}: RTL differs from the model at clock {b.mismatch[0]}: {b.mismatch[1]}"
    return r


def _tx(div):
    async def t(dut):
        r = await run(dut, t.__name__, sm.tx_case, div, stim.TX_RTL_N[div], 10 + div)
        assert r["passed"], r
    t.__name__ = t.__qualname__ = f"tx_div{div}"
    return t.__name__, cocotb.test()(t)


def _rx(period, jitter, n, must_pass):
    async def t(dut):
        r = await run(dut, t.__name__, sm.rx_case, period, jitter, n, 1)
        if must_pass:
            assert r["passed"], r
    t.__name__ = t.__qualname__ = f"rx_T{period:.3f}_J{jitter:g}".replace(".", "p")
    return t.__name__, cocotb.test()(t)


for _d in stim.TX_DIVS:
    _n, _t = _tx(_d)
    globals()[_n] = _t
# The claimed rate with J = 1 (PREREG: "If the claimed rate ... is not in
# this list, it is run too"): T = 4.5 from M-RX.
CLAIMED_EXTRA = [(4.5, 1.0, 64)]
for _p, _j, _c in stim.RX_RTL + CLAIMED_EXTRA:
    _n, _t = _rx(_p, _j, _c, True)
    globals()[_n] = _t


@cocotb.test()
async def loop_div4(dut):
    r = await run(dut, "loop_div4", sm.loop_case, stim.LOOP_N["rtl"], 7)
    assert r["passed"], r


del _n, _t
