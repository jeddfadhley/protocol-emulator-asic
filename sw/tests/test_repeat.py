"""Hear it, then repeat it (sw/pemu/repeat.py, docs/replay.md) on the model.

The fast tests check the pieces: the uart_tx_frame program sends any framing
exactly (sigrok's uart decoder agrees), and the host's fit names the rate
and framing of every built-in UART case from an ideal recording. The
end-to-end tests run the whole pipeline on the model (about a minute each):
one UART that must be repeated and one wire that must be refused by
default; all five built-in cases with PEMU_REPEAT_ALL=1. The same cases run
on the RTL in test/test_repeat_rtl.py (.github/workflows/repeat-rtl.yaml).
"""

import asyncio
import os
import random

import pytest

from pemu import autodetect as ad
from pemu import repeat as R
from pemu.bench import ModelBench
from pemu.host import EngineConfig
from pemu.model import A_PIN_SET


@pytest.mark.parametrize("baud,nb,par,stop", [(31250, 8, "N", 1), (57600, 7, "E", 1),
                                               (123456, 8, "O", 2), (100000, 5, "N", 2),
                                               (250000, 9, "E", 1)])
def test_tx_frame_any_framing(baud, nb, par, stop):
    """uart_tx_frame (repeat.TX_SOURCE) on the model: sigrok decodes exactly the bytes, no
    parity or framing error, at the CLKDIV nearest the rate."""
    rng = random.Random(baud)
    data = [rng.randrange(1 << nb) for _ in range(12)]
    b = ModelBench()
    tap = b.monitor(R.Tap(b))
    tap.on = True
    div = round(R.CLK_HZ / (8 * baud)) - 1
    span = nb + (par != "N") + stop
    words = [sum(x << i for i, x in enumerate(R.uart_frame_bits(v, nb, par, stop))) for v in data]

    async def go():
        await b.setup(0, R.tx_program(), 0,
                      EngineConfig(clkdiv=div, out_base=R.TX_PIN, set_base=R.TX_PIN, set_count=1,
                                   out_right=True, y=span - 1))
        await b.write(A_PIN_SET, 1 << R.TX_PIN)
        await b.run(100)
        await b.start(1)
        await b.send(0, words)
        await b.run(6 * (span + 2) * 8 * (div + 1))
    asyncio.run(go())
    got, bad = R.sigrok_uart(tap.samples, R.TX_PIN, {"baudrate": baud, "data_bits": nb,
                                                     "parity": R.SIGROK_PARITY[par],
                                                     "stop_bits": float(stop)})
    assert got == data and not bad


@pytest.mark.parametrize("name", [n for n, (k, _) in R.CASES.items() if k == "uart"])
def test_host_fit_on_ideal_recording(name):
    """The host's fit on a recording of the case's wire as record.pasm would
    make it (127 edges from an arbitrary point, at the tick the pipeline
    picks): right protocol, rate within 0.5 %, framing; accepted by the
    pipeline's checks."""
    idle, edges, truth = R.make_case(name)
    T = R.CLK_HZ / truth["baud"]
    div = round(T / R.REC_TICKS_PER_BIT) - 1
    start = 777_777
    k = next(i for i, e in enumerate(edges) if e > start)
    level0 = idle ^ (k & 1)
    ev = edges[k:k + 127]
    ticks = [(ev[0] - start) // (div + 1)] + [(b // (div + 1)) - (a // (div + 1)) for a, b in zip(ev, ev[1:])]
    rec = R.trim_recording(ad.Recording(level0, ticks, div))
    det = ad.classify(rec)
    p = det.params
    assert det.protocol == "UART"
    assert not det.ambiguous or R.same_bits(det, rec)
    assert abs(p["baud"] / truth["baud"] - 1) < 0.005
    assert (p["data_bits"], p["parity"], p["stop_bits"]) == (truth["data_bits"], truth["parity"],
                                                             truth["stop_bits"])
    assert R.contains(list(truth["stream"]), list(det.data))


def test_same_bits_refuses_a_different_length():
    """An alternative framing of another length would change the bits: refuse."""
    class D:
        params = dict(data_bits=7, parity="E", bit_clocks=10, idle_level=1)
        notes = ["framing also consistent with 8E (all 9 frames pass either way)"]
    rec = ad.Recording(1, [500, 10, 10, 10], 0)
    assert not R.same_bits(D, rec)
    D.notes = ["framing also consistent with 8N (all 9 frames pass either way)"]
    assert R.same_bits(D, rec)


ALL = os.environ.get("PEMU_REPEAT_ALL")
END_TO_END = list(R.CASES) if ALL else ["uart_57600_7e1", "manchester"]


@pytest.mark.parametrize("name", END_TO_END)
def test_end_to_end_on_model(name):
    b = ModelBench()
    res = asyncio.run(R.run_case(b, name))
    assert res["ok"], (res["verdict"], res["truth_problems"])
    if R.make_case(name)[2]["expect"] == "refuse":
        assert res.get("tx_clkdiv") is None          # nothing was sent
