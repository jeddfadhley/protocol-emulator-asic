"""Run each programming recipe against the cycle-accurate Python model."""

import asyncio

from recipes.bit_stuff import demo as bit_stuff
from recipes.crc_xor import demo as crc_xor
from recipes.dma_tx import demo as dma_tx
from recipes.frame_gap import demo as frame_gap
from recipes.line_rx import demo as line_rx
from recipes.manchester import demo as manchester
from recipes.open_drain import demo as open_drain
from recipes.preamble_sync import demo as preamble_sync


def bits(word, width):
    return [(word >> bit) & 1 for bit in range(width - 1, -1, -1)]


def hold(levels, clocks):
    return [level for level in levels for _ in range(clocks)]


def test_dma_tx():
    trace, flags = asyncio.run(dma_tx.run())
    expected = hold([bit for word in dma_tx.FRAME for bit in bits(word, 16)], 2)
    first = trace.index(1)
    assert trace[first:first + len(expected)] == expected
    assert trace[first + len(expected):] == [1] * (len(trace) - first - len(expected))
    assert flags & 1


def test_crc_xor():
    words, clocks = asyncio.run(crc_xor.run())
    assert words == [0x9A00, 0x0000, 0xEF00]
    assert [word.bit_count() % 2 for word in words] == [0, 0, 1]
    assert clocks == [38, 75, 112]


def test_manchester():
    trace = asyncio.run(manchester.run())
    expected = hold([level for bit in bits(manchester.WORD, 16) for level in (1 - bit, bit)], 3)
    first = trace.index(1)
    assert trace[first:first + len(expected)] == expected


def test_bit_stuff():
    for word, expected in (
        (bit_stuff.WORD, bits(0b1111101111100111110, 19)),
        (0b1110111101111100, bits(0b11101111011111000, 17)),
    ):
        trace = asyncio.run(bit_stuff.run(word))
        rising = [clock for clock in range(1, len(trace))
                  if trace[clock - 1][0] == 0 and trace[clock][0] == 1]
        assert [trace[clock][1] for clock in rising] == expected
        assert rising == list(range(rising[0], rising[0] + 12 * len(expected), 12))
        for clock in rising:
            assert [sck for sck, _ in trace[clock - 6:clock + 6]] == [0] * 6 + [1] * 6
            assert trace[clock - 5:clock + 1] == [(0, trace[clock][1])] * 5 + [trace[clock]]


def test_preamble_sync():
    trace = asyncio.run(preamble_sync.run())
    expected = hold(bits(0xAAD5C3, 24), 4)
    first = trace.index(1)
    assert trace[first:first + len(expected)] == expected
    assert trace[first + len(expected):] == [0] * (len(trace) - first - len(expected))


def test_open_drain():
    trace, words = asyncio.run(open_drain.run())
    first = trace.index((1, 0))
    assert trace == [(0, 1)] * first + [(1, 0)] * 4 + [(0, 1)] * (len(trace) - first - 4)
    assert words == [1]


def test_line_rx():
    assert asyncio.run(line_rx.run()) == [0xA6]


def test_frame_gap():
    trace = asyncio.run(frame_gap.run())
    first = trace.index(1)
    expected = [1] * 12 + [0] * 48 + [1] * 12
    assert trace[first:first + len(expected)] == expected
    assert trace[first + len(expected):] == [0] * (len(trace) - first - len(expected))
