"""The engine-to-engine pipe through the packet RAM (pemu/scenarios_bridge.py)
on the Python model: B sends exactly A's data, in order, with no host action
after setup, and the latency of every frame is inside the predicted window.
docs/bridge-feasibility.md has the results."""

import asyncio
import random

import pytest

from pemu.bench import ModelBench
from pemu.scenarios_bridge import (B_TURN, bridge, check, latency_window, make_frames,
                                   make_gaps)



def run(frames, gaps, da, db, **kw):
    src, sink = asyncio.run(bridge(ModelBench(), frames, gaps, clkdiv_a=da, clkdiv_b=db, **kw))
    lat = check(src, sink, frames)
    lo, hi = latency_window(da, db)
    starts, i = [], 0
    for f in frames:
        starts.append(i)
        i += len(f)
    busy = 0
    for k, (f, t) in enumerate(zip(frames, lat)):
        if t is None:
            continue
        assert t >= lo, (k, t, lo)
        if t > hi:
            # B was still sending an earlier frame: it starts this one the
            # moment that one ends
            prev = starts[k] - 1
            assert sink.times[starts[k]] - sink.times[prev] == B_TURN * (db + 1), (k, t)
            busy += 1
    return [t for t in lat if t is not None], busy


CONFIGS = [(0, 0), (1, 0), (0, 1), (1, 2), (3, 0), (0, 5), (2, 3), (24, 5)]


@pytest.mark.parametrize("host", [False, True], ids=["quiet", "host_ram"])
@pytest.mark.parametrize("da,db", CONFIGS)
def test_random_frames(da, db, host):
    """Random lengths 0-20 (data 0-255), random gaps (40% back to back),
    random strobe phase, random ring base. With host_ram the host reads the
    RAM port nonstop (one RAM clock in three), ahead of both channels."""
    rng = random.Random(f"{da}-{db}-{host}")
    frames = make_frames(rng, 60 if da < 20 else 15, 20, min_len=0)
    gaps = make_gaps(rng, frames, db)
    lat, busy = run(frames, gaps, da, db, rng=rng, base=rng.randrange(1024),
                    host_ram_traffic=host)
    assert len(lat) - busy >= len(lat) // 2   # most frames find B idle


@pytest.mark.parametrize("da,db", [(0, 0), (1, 2), (3, 1)])
def test_frame_arrives_mid_frame(da, db):
    """Long and short frames back to back: A finishes frame k+1 while B is
    still sending frame k. B starts k+1 straight after k (B_TURN ticks)."""
    rng = random.Random(da * 10 + db)
    frames = [[rng.randrange(256) for _ in range(20 if k % 2 == 0 else 14)] for k in range(30)]
    _, busy = run(frames, [200] + [0] * 29, da, db, rng=rng)
    assert busy >= 3


def test_back_to_back_short_frames():
    """300 frames of 0-2 words, no gaps."""
    rng = random.Random(7)
    frames = make_frames(rng, 300, 2, min_len=0)
    run(frames, [200] + [0] * 299, 1, 0, rng=rng)


def test_ring_wraps():
    """The ring starts 6 words before the top of the RAM and the stream
    passes the 1,024-word boundary at least 3 times."""
    rng = random.Random(11)
    frames = make_frames(rng, 200, 30, min_len=10)
    assert sum(len(f) + 5 for f in frames) > 3 * 1024
    run(frames, make_gaps(rng, frames, 0, max_gap=200), 0, 0, rng=rng, base=1018)


def test_doorbell_is_one_bit():
    """The limit: the flag is one bit, so when A finishes two frames while B
    is still sending an earlier one, the two doorbells merge. Nothing is lost
    or reordered: the later frame waits in the RAM for the next doorbell."""
    rng = random.Random(5)
    long_, a, c, d = ([rng.randrange(256) for _ in range(n)] for n in (20, 1, 1, 1))
    b = ModelBench()
    frames = [long_, a, c]
    with pytest.raises(TimeoutError):
        asyncio.run(bridge(b, frames, [200, 0, 0], clkdiv_a=0, clkdiv_b=5, rng=rng))
    sink = b.monitors[0]
    assert sink.words == long_ + a       # c is in the RAM, waiting
    # the next frame's doorbell releases c (and d then waits in turn)
    b2 = ModelBench()
    with pytest.raises(TimeoutError):
        asyncio.run(bridge(b2, [long_, a, c, d], [200, 0, 0, 20_000], clkdiv_a=0,
                           clkdiv_b=5, rng=random.Random(5)))
    assert b2.monitors[0].words == long_ + a + c


def test_two_flags_do_not_merge():
    """The fix used by the DMX bridge: flags 1 and 2 on alternate frames.
    The case above, where one flag lost a doorbell, now delivers every frame:
    A may finish two frames while B is busy (three would merge again)."""
    rng = random.Random(5)
    long_, a, c, d = ([rng.randrange(256) for _ in range(n)] for n in (20, 1, 1, 1))
    for frames, gaps in (([long_, a, c], [200, 0, 0]),
                         ([long_, a, c, d], [200, 0, 0, 20_000])):
        src, sink = asyncio.run(bridge(ModelBench(), frames, gaps, clkdiv_a=0, clkdiv_b=5,
                                       rng=random.Random(5), flags=2))
        check(src, sink, frames)


@pytest.mark.parametrize("da,db", [(0, 0), (1, 2)])
def test_two_flags_random(da, db):
    """The two-flag pipe over random frames, as test_random_frames."""
    rng = random.Random(f"2f-{da}-{db}")
    frames = make_frames(rng, 60, 20, min_len=0)
    src, sink = asyncio.run(bridge(ModelBench(), frames, make_gaps(rng, frames, db),
                                   clkdiv_a=da, clkdiv_b=db, rng=rng,
                                   base=rng.randrange(1024), flags=2))
    check(src, sink, frames)
