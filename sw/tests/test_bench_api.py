# SPDX-License-Identifier: Apache-2.0
"""The bench calls docs/programming.md "Test bench" documents, on the model
bench: the strapped reset, the TX FIFO that drops a push when full, and the
trace bit layout. The RTL side of the strapped reset is test/test.py
test_bench_reset_strap_*."""

import asyncio

import pytest

from pemu import EngineConfig, assemble
from pemu.bench import ModelBench
from pemu.model import A_PIN_CLR, Core, R_STATUS, engine_base
from pemu.sigrok import Trace

TOGGLE = """
.wrap_target
    set pins, 1 [3]
    set pins, 0 [3]
.wrap
"""


async def strapped_scenario(b, strap):
    """What a program's setup() does: ask for the strap first, then work."""
    await b.reset(strap=strap)
    await b.run(10)
    await b.write(A_PIN_CLR, 1 << 9)
    await b.setup(0, assemble(TOGGLE), 0, EngineConfig(set_base=10, set_count=1))
    await b.start(1)
    await b.run(40)


def trace_of(bench, scenario):
    tr = bench.monitor(Trace(bench))
    asyncio.run(scenario(bench))
    return tr.samples


@pytest.mark.parametrize("strap", [0, 1])
def test_reset_strap_sets_pins_8_to_14_from_clock_0(strap):
    b = ModelBench()
    samples = trace_of(b, lambda b: strapped_scenario(b, strap))
    assert (samples[0] >> 8) & 0x7F == (0x7F if strap else 0)
    assert all((s >> 8) & 0x7F == (samples[0] >> 8) & 0x7F for s in samples[:10])
    # the host's PIN_CLR of pin 9 and the engine's toggle on pin 10 still act
    assert not (samples[-1] >> 9) & 1
    assert {(s >> 10) & 1 for s in samples[-20:]} == {0, 1}


def test_reset_strap_equals_a_core_built_strapped():
    """bench.reset(strap=1) gives the same run as a core made with the strap
    (Core(strap=1), as the board-capture bench uses)."""
    a = trace_of(ModelBench(), lambda b: strapped_scenario(b, 1))

    async def no_reset(b):
        b.reset = lambda strap: asyncio.sleep(0)
        await strapped_scenario(b, 1)
    c = trace_of(ModelBench(Core(strap=1)), no_reset)
    assert a == c


def test_reset_is_not_a_clock_and_only_before_the_first_clock():
    b = ModelBench()
    asyncio.run(b.reset(strap=1))
    assert b.cycles == 0
    asyncio.run(b.run(1))
    with pytest.raises(RuntimeError, match="before the first clock"):
        asyncio.run(b.reset(strap=1))


def test_without_reset_pins_8_to_14_start_low():
    samples = trace_of(ModelBench(), lambda b: b.run(5))
    assert all((s >> 8) & 0x7F == 0 for s in samples)


def test_push_into_a_full_tx_fifo_is_lost_and_send_waits():
    """The TX FIFO holds 4 words. A fifth push() with no engine pulling is
    dropped and only STATUS.TX_OVERFLOW (bit 14) records it; send() reads
    STATUS and waits for room instead."""
    prog = assemble(".wrap_target\n    pull\n    out null, 16 [7]\n.wrap")

    async def pushes(b):
        await b.setup(0, prog, 0, EngineConfig())
        for w in range(5):
            await b.push(0, w)
        return await b.status(0)
    b = ModelBench()
    st = asyncio.run(pushes(b))
    assert (st >> 5) & 7 == 4 and (st >> 14) & 1
    assert b.core.engines[0].txf == [0, 1, 2, 3]

    async def sends(b):
        await b.setup(0, prog, 0, EngineConfig())
        await b.start(1)
        await b.send(0, list(range(12)))
        return await b.read(engine_base(0) + R_STATUS, pop=False)
    st = asyncio.run(sends(ModelBench()))
    assert not (st >> 14) & 1


def test_trace_bit_layout():
    """Trace samples: bits 0-7 the uio wires (released pins read 1, pulled
    up), bits 8-14 uo_out[0..6] (engine pins 8-14), bit 15 ui_in[7], bits
    16-23 ui_in as the devices drive it."""
    async def scenario(b):
        await b.reset(strap=1)
        await b.run(2)
    b = ModelBench()
    samples = trace_of(b, scenario)
    assert samples[0] == 0x7FFF
    assert Trace.ui(0) == 16


def _doc_block(marker):
    from pathlib import Path
    text = (Path(__file__).resolve().parents[2] / "docs" / "programming.md").read_text()
    blocks = text.split("```python\n")[1:]
    return next(b.split("```")[0] for b in blocks if marker in b)


def test_programming_md_bench_example():
    """The example in programming.md "Test bench" runs as printed and sends
    "Hello" as 8N1 at 432 clocks per bit, with TX high from clock 0."""
    from pathlib import Path
    code = _doc_block("async def main(bench)")
    here = Path(__file__).resolve().parents[1] / "programs" / "doc_example.py"
    env = {"__file__": str(here), "__name__": "doc_example"}
    exec(compile(code, "programming.md", "exec"), env)
    tx = [(v >> env["TX"]) & 1 for v in env["trace"].samples]
    assert tx[0] == 1 and tx[-1] == 1
    out, t = [], 0
    while True:
        try:
            t = tx.index(0, t)
        except ValueError:
            break
        bits = [tx[t + 216 + 432 * k] for k in range(10)]
        assert bits[0] == 0 and bits[9] == 1
        out.append(sum(b << k for k, b in enumerate(bits[1:9])))
        t += 432 * 10 - 216
    assert bytes(out) == b"Hello"


def _run_program(src, clocks):
    from pemu.host import config_writes, load_writes, start_writes
    prog = assemble(src)
    c = Core()
    cfg = EngineConfig(set_base=8, set_count=1)
    for a, v in load_writes(0, prog) + config_writes(0, prog, 0, cfg) + start_writes(1):
        c.clock(we=True, addr=a, wdata=v)
    pin = []
    for _ in range(clocks):
        c.clock()
        pin.append(c.pin_out >> 8 & 1)
    return c, pin


def test_skip_cancels_only_the_page_of_an_ljmp():
    """programming.md "Syntax": a skip before ljmp cancels the page half, so
    the jmp lands in the current page (word 5 here, not word 69)."""
    src = ("    set x, 1\n    skip xodd\n    ljmp far\n    nop\n"
           "    set pins, 1\nnear: jmp near\n" + "    nop\n" * 62
           + "far: set pins, 0\nfar2: jmp far2\n")
    c, pin = _run_program(src, 20)
    assert pin[-1] == 1 and c.engines[0].pc == 6


def test_restart_starts_at_word_0_not_wrap_target():
    """programming.md "Syntax": word 0 runs once after a restart, even when
    .wrap_target is later."""
    _, pin = _run_program("    set pins, 1\n.wrap_target\n    set pins, 0 [3]\n.wrap\n", 8)
    assert pin[:4].count(1) >= 1 and pin[-1] == 0
