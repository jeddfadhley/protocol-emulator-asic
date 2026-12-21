"""Offline trace check. Pass the runner's messages and trace paths and pipe
its stdout to stdin (see NOTES.md). This file is never used by the sender.
"""

import json
from pathlib import Path
import re
import sys


def frame_edges(counts, start):
    # Direct spec traversal, with original counts and an explicit round.
    bits = []
    for r in range(8):
        order = range(3, -1, -1) if r % 2 else range(4)
        for i in order:
            if counts[i] >= r:
                bits.append(int(counts[i] > r))
    bits.append(sum(bits) % 2)

    # Each pair is (edge time, new two-wire sample).
    expected = []
    data = 0
    t = start
    for bit in bits:
        if data != bit:
            data = bit
            expected.append((t, 2 * data))
        expected.append((t + 50, 2 * data + 1))
        expected.append((t + 150, 2 * data))
        t += 200
    if data:
        expected.append((t, 0))
    return expected, t


def check(messages, trace, log):
    assert 'host rule: OK' in log
    end = int(re.search(r'(\d+) clocks,', log)[1])
    setup = int(re.search(r'setup\(\) returned at clock (\d+)', log)[1])

    changes = []
    last = None
    initial = None
    for line in trace.splitlines():
        tick, pins = line.split()
        t, value = int(tick), int(pins, 16) & 3
        if t <= setup:
            initial = value
        elif value != last:
            assert last is not None and (value ^ last) in (1, 2)
            changes.append((t, value))
        last = value
    assert initial == last == 0

    pos = 0
    earliest = setup
    for idx, counts in enumerate(messages):
        # The first C rise either leads the group or follows a D rise.
        rise = pos + (changes[pos][1] == 2)
        assert changes[rise][1] & 1
        start = changes[rise][0] - 50
        assert start >= earliest, (idx, counts, 'short idle')
        expected, stop = frame_edges(counts, start)
        actual = changes[pos:pos + len(expected)]
        assert actual == expected, (idx, counts, actual, expected)
        pos += len(expected)
        earliest = stop + 2000
    assert pos == len(changes) and end >= earliest
    print(f'{len(messages)} messages, {pos} edges, exact at f=1, idle OK')


if __name__ == '__main__':
    items = json.loads(Path(sys.argv[1]).read_text())
    check([item['msg'] for item in items], Path(sys.argv[2]).read_text(),
          sys.stdin.read())
