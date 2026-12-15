"""sw/programs/autobaud.pasm on the Python model.

The full rate matrix (1200 baud to 4.5 Mbaud, +/-2 % sender error, three
jitter levels, with and without a pause after the sync byte) is
`python3 -m pemu.autobaud matrix`; the ceiling sweep is
`python3 -m pemu.autobaud ceiling`. These tests are a quicker subset.
"""

import asyncio
import random

import pytest

from pemu import autobaud as ab
from pemu.bench import ModelBench
from pemu.scenarios import program

PROG = program("autobaud")


def test_fits_one_page():
    assert len(PROG) <= 64


# ----- the arithmetic: exact edge times, every case of the wrap ----------

# (T1, D, delay before the sync byte): T1 = start-bit width, D = start edge
# to the falling edge 8 bits later, both in clocks. D is not 8 * T1, so the
# program must use D (the 8-bit span) and only use T1 to undo TIME's wrap.
ARITH = [
    (12, 100, 0), (13, 99, 5), (40, 324, 77), (50, 403, 1000),   # .375 / .5 rounding
    (434, 3472, 123), (1000, 7999, 65000),
    (5000, 40000, 30000),            # D near 2^16 / 1.6
    (8192, 65536, 0), (9000, 72003, 4321),                       # D past 2^16
    (6000, 48000 + 32000, 100),      # r = +32000, the largest the bias allows
    (10000, 80000 - 32000, 200),     # r = -32000
    (41667, 333336, 999),            # 1200 baud
]


async def _sync_only(t1, d, delay):
    b = ModelBench()
    src = b.ui(ab.EdgeSource(), ab.RX_UI_BIT)
    await b.setup(0, PROG, 0, ab.config())
    await b.start(1)
    await b.run(20)                  # the engine is waiting before the first edge
    step = (d - t1) / 7
    edges = [(0, 0), (t1, 1)] + [(round(t1 + k * step), (k + 1) % 2) for k in range(1, 8)]
    assert edges[-1] == (d, 0)
    edges.append((d + max(8, round(step)), 1))       # stop bit
    src.arm(edges, edges[-1][0] + 50, delay=delay)
    await b.run_until(lambda: src.done, limit=d + delay + 100_000)
    await b.run(100)
    return await b.pop(0)


@pytest.mark.parametrize("t1,d,delay", ARITH)
def test_period_is_round_d_over_8(t1, d, delay):
    assert asyncio.run(_sync_only(t1, d, delay)) == (d + 4) // 8


# ----- receive at the measured rate ---------------------------------------

def _period(baud, err):
    return ab.CLK_HZ / (baud * (1 + err))


@pytest.mark.parametrize("baud,err,jitter,gap", [
    (9600, +0.02, 0.02, 0),
    (115200, -0.02, 0.02, 0),
    (115200, +0.02, 1.0, 10),
    (1_000_000, +0.02, 1.0, 0),
    (3_000_000, -0.02, 1.0, 0),
    (3_900_000, 0.0, 1.0, 0),
    (4_500_000, 0.0, 0.0, 0),
    (4_700_000, 0.0, 0.0, 10),
])
def test_receive(baud, err, jitter, gap):
    period = _period(baud, err)
    jit = jitter * period if jitter < 1 else jitter
    rng = random.Random(baud)
    data = [rng.randrange(256) for _ in range(12)] + [0x00, 0xFF, 0x55]
    for seed in range(3):
        words, level = asyncio.run(ab.run(ModelBench(), PROG, period, data, jit, gap, seed))
        assert abs(words[0] - period) <= ab.tolerance(jit), (words[0], period)
        assert words[1:] == data and level == 0, words


def test_samples_mid_bit_at_115200():
    probe = ab.SampleProbe()
    period = _period(115200, 0.02)
    data = list(range(0, 256, 17))
    words, _ = asyncio.run(ab.run(ModelBench(), PROG, period, data, probe=probe))
    assert words[1:] == data
    assert len(probe.samples) == 8 * len(data)
    assert probe.min_margin() > 0.48 * period


def test_1200_baud_one_byte():
    """1200 baud, one data byte (about 0.9 M clocks)."""
    period = _period(1200, -0.02)
    words, level = asyncio.run(ab.run(ModelBench(), PROG, period, [0xA7], 0.02 * period, 0, 3))
    assert abs(words[0] - period) <= ab.tolerance(0.02 * period)
    assert words[1:] == [0xA7] and level == 0


def test_slowest_rate_770_baud():
    """P = T - 5 must fit in 16 bits: T <= 65,540 clocks (763 baud at 50 MHz)."""
    period = ab.CLK_HZ / 770
    words, level = asyncio.run(ab.run(ModelBench(), PROG, period, [0xC3], 0.0, 0, 1))
    assert words == [round(period), 0xC3] and level == 0
