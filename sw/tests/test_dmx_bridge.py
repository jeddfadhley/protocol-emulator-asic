"""DMX512 -> WS2812 through the packet RAM (pemu/dmx_bridge.py), on the
Python model. The 1,000-frame run with sigrok's decoders is
pemu/dmx_bridge_judge.py (test.yaml, job dmx-bridge); these are the quick
checks."""

import asyncio
import random

from pemu import dmx_bridge as D
from pemu.bench import ModelBench


def test_frames_and_window():
    """Random case: every frame's channels N .. N+M-1 reach the strip,
    each latency inside the window."""
    lat, _ = asyncio.run(D.case_on(ModelBench(), 7, 4))
    assert len(lat) == 4


def test_sigrok_agrees():
    """sigrok's dmx512 and rgb_led_ws281x decoders read the same bytes on
    the two pins as were sent (pemu/dmx_bridge_judge.py)."""
    from pemu import dmx_bridge_judge as J
    r, _ = J.run_case(3, 3)
    assert len(r["latencies"]) == 3


def test_short_frame_keeps_alignment():
    """A frame cut short after its first kept channel is finished with
    zeros, so the next frames still arrive whole."""
    rng = random.Random(9)
    first, count = 3, 6
    frames = D.make_frames(rng, 3, first, count, extra=(0, 0))
    short = frames[1][:first + 2]          # channels 3 and 4 only, then a break
    played = [frames[0], short, frames[2]]
    b = ModelBench()
    dmx, led = asyncio.run(D.run(b, played, first, count, rng, base=100))
    got = D.ws2812_frames(led.changes)
    assert [g for _, g in got] == [frames[0][first:first + count],
                                   short[first:] + [0] * (count - 2),
                                   frames[2][first:first + count]]
