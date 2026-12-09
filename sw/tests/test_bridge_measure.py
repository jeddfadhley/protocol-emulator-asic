"""The board-test tools of pemu/bridge_measure.py, end to end on the model:
the generated Pico program's bit stream drives the model's DMX pin, the
trace is saved as a sigrok session file, and `analyse` reads it back, checks
every frame and puts every latency inside the window."""

import asyncio
import sys
import types

import pytest

from pemu import bridge_measure as M
from pemu import dmx_bridge as D
from pemu import sigrok
from pemu.bench import ModelBench
from pemu.sigrok_cli import write_sr


class _Stop(Exception):
    pass


def pico_bits(first, count, frames, period_us):
    """Run the generated MicroPython program with stand-ins for rp2 and
    machine; return the bit stream it hands the PIO for `frames` frames."""
    puts = []

    class SM:
        def __init__(self, *a, **k):
            pass

        def active(self, v):
            pass

        def put(self, words):
            puts.append(list(words))
            if len(puts) == frames:
                raise _Stop

    rp2 = types.SimpleNamespace(
        PIO=types.SimpleNamespace(OUT_HIGH=1, SHIFT_RIGHT=1),
        asm_pio=lambda **k: (lambda f: f), StateMachine=SM)
    machine = types.SimpleNamespace(Pin=lambda n: n)
    src = M.PICO.format(pin=2, slots=first + count - 1, period_us=period_us)
    saved = {k: sys.modules.get(k) for k in ("rp2", "machine")}
    sys.modules["rp2"], sys.modules["machine"] = rp2, machine
    try:
        with pytest.raises(_Stop):
            exec(compile(src, "dmx_send.py", "exec"), {"out": None})
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    return [(w >> i) & 1 for f in puts for w in f for i in range(32)]


class BitPlayer:
    """Plays a bit stream on a ui pin, `bit` clocks a bit, idle high."""

    def __init__(self, bits, bit=200, lead=777):
        self.bits, self.bit, self.lead, self.t = bits, bit, lead, 0

    def step(self, wires):
        k = (self.t - self.lead) // self.bit
        self.t += 1
        return self.bits[k] if 0 <= k < len(self.bits) else 1


def test_pico_to_analyse(tmp_path):
    first, count = 2, 6
    bits = pico_bits(first, count, 3, 1300)
    b = ModelBench()
    asyncio.run(D.setup(b, first, count, base=0))
    play = b.ui(BitPlayer(bits), D.DMX_PIN - 8)
    tr = b.monitor(sigrok.Trace(b))
    asyncio.run(b.run(play.lead + len(bits) * play.bit + 20_000))
    path = str(tmp_path / "capture.sr")
    write_sr(path, tr.samples, 50e6)
    samples, rate, probes = M.read_capture(path)
    assert rate == 50e6 and probes["ui2"] == 18 and probes["uo5"] == 13
    res = M.analyse(samples, rate, probes["ui2"], probes["uo5"], first, count)
    assert [c for _, c in res] == [[(k * 7 + c * 31) & 255 for c in range(first, first + count)]
                                   for k in range(3)]
    # on the pin trace (one sample a clock) every latency is one clock less
    # than the bench's count: the trace shows the DMX edge in the clock the
    # chip's input flop takes it, not the clock the source sets it. A real
    # edge falls up to one clock earlier still, so a board shows lo - 2 to
    # hi - 1 (docs/bridge.md); analyse checks that window.
    lo, hi = D.latency_window()
    assert all(lo - 1 <= round(t * 50e6) <= hi - 1 for t, _ in res), res
    assert M.main(["analyse", path, "--dmx", "ui2", "--led", "uo5", "--first", str(first),
                   "--count", str(count)]) == 0
