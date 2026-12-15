"""Offline check of LINE from run_tx.py. See NOTES.md for the commands."""

import json
import sys
from itertools import groupby


def read_trace(path, start, end):
    # Reconstruct the samples in [start, end), retaining the setup level.
    samples = bytearray()
    last, level = start, None
    with open(path) as trace:
        for row in trace:
            clock, pins = row.split()
            clock = int(clock)
            if clock >= end:
                break
            if clock > last:
                samples.extend([level] * (clock - last))
                last = clock
            level = int(pins, 16) & 1
    samples.extend([level] * (end - last))
    return samples


def decode(samples):
    # Stricter than the receiver windows. Require exact nominal timing.
    runs = [(bit, len(list(group))) for bit, group in groupby(samples)]
    assert runs and runs[0][0] == 0 and runs[-1][0] == 0, "bad idle"
    i = 1
    messages, gaps, checks = [], [], []

    def digit():
        nonlocal i
        assert i < len(runs) - 1, "truncated digit"
        bit, length = runs[i]
        assert length in (50, 75, 100, 125), (i, bit, length)
        i += 1
        return (length - 50) // 25

    while i < len(runs):
        assert runs[i] == (1, 300), ("SYNC", i, runs[i])
        i += 1
        count = digit()
        s = (5 * 0 + count + 1) % 256
        msg = []
        for _ in range(count + 1):
            value = 0
            for _ in range(8):
                d = digit()
                value = 4 * value + d
                s = (5 * s + d + 1) % 256
            msg.append(value)
        received = 0
        for _ in range(4):
            received = 4 * received + digit()
        assert received == s, (msg, received, s)
        assert i + 1 < len(runs) and runs[i] == (1, 175), ("CLOSE", i)
        bit, gap = runs[i + 1]
        assert bit == 0 and gap >= 600, ("GAP", i + 1, gap)
        gaps.append(gap)
        checks.append(received)
        messages.append(msg)
        i += 2
    return messages, gaps, checks


if __name__ == "__main__":
    cases, trace, start, end = sys.argv[1:]
    with open(cases) as stream:
        expected = [item["msg"] for item in json.load(stream)]
    messages, gaps, checks = decode(read_trace(trace, int(start), int(end)))
    assert messages == expected, (messages, expected)
    print(f"{len(messages)} frames OK, gaps {gaps}, checks {checks}")
