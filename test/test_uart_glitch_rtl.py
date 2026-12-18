# SPDX-License-Identifier: Apache-2.0
"""uart_rx (shipped) and uart_rx_glitch (sw/programs/added, not shipped) on
the RTL with glitch trains and clean streams, in lockstep with the Python
model (test/uart-glitch/PREREG.md, R1-R5 and M1).

The full chip (tb.v) is loaded and configured over the SPI host port; the
stimulus (test/uart-glitch/stim.py) drives the RX pin (9, ui_in[1]); an RX
DMA puts every received word into the packet RAM, and the host reads it back.
Every clock the model is clocked alongside (StrangerBench, lockstep) and the
RTL's pins and host-read data must equal the model's.

    cd test && make COCOTB_TEST_MODULES=test_uart_glitch_rtl UART_GLITCH_OUT=../build/uart-glitch/rtl.jsonl \
        [COCOTB_TEST_FILTER=...]
"""

import json
import os
import sys

import cocotb

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "uart-glitch"))

import stim  # noqa: E402
from pemu.asm import assemble_file  # noqa: E402
from pemu.host import EngineConfig  # noqa: E402
from pemu.model import A_DMA0_COUNT, A_FLAGS  # noqa: E402
from test_stranger_rtl import StrangerBench  # noqa: E402
from test_uart_stream_rtl import Gated, _Rdata  # noqa: E402

DMA_WORDS = 64


async def run_case(dut, name, prog, div, src, data):
    cfg = EngineConfig(clkdiv=div, in_base=stim.RX_PIN, jmp_pin=stim.RX_PIN, in_right=True)
    b = StrangerBench(dut, lockstep=True, cap=0)
    b.sig = b.sig[:-1] + (_Rdata(b.sig[-1]),)
    dev = Gated(src)
    b.ui(dev, stim.RX_PIN - 8)
    await b.start_clock()
    await b.setup(0, assemble_file(stim.PROG_PATH[prog]), 0, cfg)
    await b.dma_wide(0, 0, DMA_WORDS, rx=True)
    await b.start(1)
    await b.run(20)
    dev.go = True
    c0 = b.cycles
    await b.run(int(src.end) + 30 * stim.cpb(div))
    left = await b.read(A_DMA0_COUNT, pop=False)
    n = DMA_WORDS - (left & 0x7FF)
    words = await b.ram_read(0, n) if n else []
    err = (await b.read(A_FLAGS, pop=False)) & 1
    got = [w & 0xFF for w in words]
    res = dict(case=name, prog=prog, clkdiv=div, sender_clocks=b.cycles - c0,
               clocks_compared=b.compared, reads_compared=b.reads,
               lockstep_match=b.mismatch is None, first_mismatch=b.mismatch,
               received=len(got), values=sorted(set(got)), frame_err=err)
    if data is not None:
        res.update(sent=len(data), bytes_ok=got == data)
    else:
        res.update(width_clocks=src.w, glitches=len(src.starts), spurious=len(got))
    dut._log.info("uart_glitch %s", json.dumps(res))
    out = os.environ.get("UART_GLITCH_OUT")
    if out:
        with open(out, "a") as f:
            f.write(json.dumps(res) + "\n")
    assert b.mismatch is None, f"{name}: RTL differs from the model at clock {b.mismatch[0]}: {b.mismatch[1]}"
    return res


def _clean(prog, div, seed):
    async def t(dut):
        data, src = stim.clean_source(div, seed)
        r = await run_case(dut, t.__name__, prog, div, src, data)
        assert r["bytes_ok"] and not r["frame_err"], r
    t.__name__ = t.__qualname__ = f"clean_{prog}_div{div}"
    return t.__name__, cocotb.test()(t)


def _glitch(prog, div, w, g, must_be_zero):
    async def t(dut):
        r = await run_case(dut, t.__name__, prog, div, stim.GlitchTrain(div, w, g), None)
        if must_be_zero:
            assert r["spurious"] == 0, r
    t.__name__ = t.__qualname__ = f"glitch_{prog}_div{div}_w{w}"
    return t.__name__, cocotb.test()(t)


for _p in ("uart_rx", "uart_rx_glitch"):
    for _k, _d in enumerate((3, 26, 53)):
        _n, _t = _clean(_p, _d, 10 * _k + (1 if _p == "uart_rx" else 2))
        globals()[_n] = _t
    _a, _doc = stim.WIDTHS[(3, _p)]
    for _w in _a + _doc:
        _n, _t = _glitch(_p, 3, _w, 32, _w in _a)
        globals()[_n] = _t
    for _d, _ws in stim.RTL_LOW_WIDTHS.items():
        for _w in _ws:
            _n, _t = _glitch(_p, _d, _w, 8, _p == "uart_rx_glitch")
            globals()[_n] = _t


# M4: the repo's own UART RX scenarios (sw/pemu/scenarios.py uart_rx, with a
# bad-stop frame, and uart_loopback) on the RTL bench, with uart_rx replaced
# by uart_rx_glitch (lockstep off: these are the scenarios as test.py runs them).
def _scenario(name):
    async def t(dut):
        from pemu import scenarios
        from rtl_bench import RtlBench
        orig = scenarios.program
        scenarios.program = (lambda n: assemble_file(stim.PROG_PATH["uart_rx_glitch"])
                             if n == "uart_rx" else orig(n))
        try:
            b = RtlBench(dut)
            await b.start_clock()
            await getattr(scenarios, name)(b)
        finally:
            scenarios.program = orig
    t.__name__ = t.__qualname__ = f"scenario_uart_rx_glitch_{name}"
    return cocotb.test()(t)


scenario_uart_rx_glitch_uart_rx = _scenario("uart_rx")
scenario_uart_rx_glitch_uart_loopback = _scenario("uart_loopback")

# no loop variable left holding a test (cocotb would collect it a second time)
del _n, _t
