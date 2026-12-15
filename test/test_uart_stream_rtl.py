# SPDX-License-Identifier: Apache-2.0
"""uart_rx_stream (sw/programs/added/uart_rx_stream.pasm, not shipped) on the
RTL, in lockstep with the Python model.

The full chip (tb.v) is loaded and configured over the SPI host port. A sender
at a non-integer bit time (FracUart from uart_rx_stream_sweep.py) drives the
RX pin; an RX DMA puts every received word into the packet RAM, and the host
reads it back. Every clock the model (sw/pemu/model.py) is clocked alongside
with the same pins and host bus operations, and the RTL's pins and read data
must equal the model's (StrangerBench, test_stranger_rtl.py).

    cd test && make COCOTB_TEST_MODULES=test_uart_stream_rtl [COCOTB_TESTCASE=...]

Cases (CLKDIV 3, 32 clocks a bit):
  stream_fast  uart_rx_stream, back to back, sender +3.0 %: bytes correct
  stream_slow  uart_rx_stream, back to back, sender -4.0 %: bytes correct
  lone         uart_rx_stream, bytes 12 idle bits apart (each one leaves by
               the timeout trap to `flush`): bytes correct
  stop2_fast   uart_rx_stream, 8N2 (1 idle bit), sender +2.5 %: bytes correct
  shipped_fast uart_rx (shipped), back to back, sender +3.0 %: bytes WRONG,
               as the model predicts (docs/uart-rx-limits.md)
"""

import importlib.util
import json
import os
import random

import cocotb

from pemu.asm import assemble_file
from pemu.host import EngineConfig
from pemu.model import A_DMA0_COUNT, A_FLAGS
from test_stranger_rtl import StrangerBench

HERE = os.path.dirname(os.path.abspath(__file__))
PROGS = os.path.join(HERE, "..", "sw", "programs")
_spec = importlib.util.spec_from_file_location(
    "uart_rx_stream_sweep", os.path.join(PROGS, "added", "uart_rx_stream_sweep.py"))
SWEEP = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SWEEP)

RX_PIN = SWEEP.RX_PIN
DIV = 3
DMA_WORDS = 64


class _Rdata:
    """bus_rdata for the lockstep: X counts as -1 (never equal to the model's
    word). StrangerBench converts it every clock, but compares it only on a
    host read; with the RX DMA writing the packet RAM, the RAM data port shows
    X on clocks with no read (addr 0x69, re 0), which would crash the
    conversion."""

    def __init__(self, h):
        self.h = h

    @property
    def value(self):
        v = self.h.value
        return int(v) if v.is_resolvable else -1


class Gated:
    """FracUart held idle (high) until the program is running, so the SPI
    setup's clocks do not count as sender time."""

    def __init__(self, src):
        self.src = src
        self.go = False

    def step(self, wires):
        return self.src.step(wires) if self.go else 1


async def run_case(dut, name, prog, e, gap, nbytes, seed):
    rnd = random.Random(seed)
    data = [0x00, 0xFF, 0x55, 0xAA] + [rnd.randrange(256) for _ in range(nbytes - 4)]
    rnd.shuffle(data)
    data = data[:nbytes]
    cpb = 8 * (DIV + 1)
    stream = prog.endswith("stream")
    path = os.path.join(PROGS, "added", prog + ".pasm") if stream else os.path.join(PROGS, prog + ".pasm")
    cfg = EngineConfig(clkdiv=DIV, in_base=RX_PIN, jmp_pin=RX_PIN, in_right=True,
                       timeout=15 if stream else 0xFFFF)
    src = SWEEP.FracUart(data, cpb / (1 + e), gap, 50 + rnd.random() * cpb)
    b = StrangerBench(dut, lockstep=True, cap=0)
    b.sig = b.sig[:-1] + (_Rdata(b.sig[-1]),)
    dev = Gated(src)
    b.ui(dev, RX_PIN - 8)
    await b.start_clock()
    await b.setup(0, assemble_file(path), 0, cfg)
    await b.dma_wide(0, 0, DMA_WORDS, rx=True)
    await b.start(1)
    await b.run(20)
    dev.go = True
    c0 = b.cycles
    await b.run(int(src.end) + 30 * cpb)
    left = await b.read(A_DMA0_COUNT, pop=False)
    n = DMA_WORDS - (left & 0x7FF)
    words = await b.ram_read(0, n) if n else []
    err = (await b.read(A_FLAGS, pop=False)) & 1
    got = [w & 0xFF for w in words]
    res = dict(case=name, prog=prog, e_pct=round(e * 100, 2), gap_bits=gap, sent=len(data),
               received=len(got), bytes_ok=got == data, frame_err=err,
               sender_clocks=b.cycles - c0, clocks_compared=b.compared,
               reads_compared=b.reads, lockstep_match=b.mismatch is None,
               first_mismatch=b.mismatch)
    dut._log.info("uart_stream %s", json.dumps(res))
    out = os.environ.get("UART_STREAM_OUT")
    if out:
        with open(out, "a") as f:
            f.write(json.dumps(res) + "\n")
    assert b.mismatch is None, f"{name}: RTL differs from the model at clock {b.mismatch[0]}: {b.mismatch[1]}"
    if not got == data:
        dut._log.info("sent %s", [hex(x) for x in data])
        dut._log.info("got  %s", [hex(x) for x in got])
    return got == data and not err


@cocotb.test()
async def stream_fast(dut):
    assert await run_case(dut, "stream_fast", "uart_rx_stream", +0.030, 0, 32, 1)


@cocotb.test()
async def stream_slow(dut):
    assert await run_case(dut, "stream_slow", "uart_rx_stream", -0.040, 0, 32, 2)


@cocotb.test()
async def lone(dut):
    assert await run_case(dut, "lone", "uart_rx_stream", 0.0, 12, 4, 3)


@cocotb.test()
async def stop2_fast(dut):
    assert await run_case(dut, "stop2_fast", "uart_rx_stream", +0.025, 1, 32, 4)


@cocotb.test()
async def shipped_fast(dut):
    # expected to lose bytes, on the RTL as on the model
    assert not await run_case(dut, "shipped_fast", "uart_rx", +0.030, 0, 32, 5)
