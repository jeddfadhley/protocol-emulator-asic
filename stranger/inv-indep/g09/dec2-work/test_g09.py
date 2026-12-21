"""Run with python3 test_g09.py [--all] for examples, damage and round trips."""

import random
import sys

from dec2 import decode


def frame(word, a=None, b=None):
    # Use integer masks, with optional later solutions for negative tests.
    for i in range(16) if a is None else [a]:
        value = word ^ ((65535 << (16 - i)) & 65535)
        if value.bit_count() == 8:
            break
    else:
        raise ValueError("unbalanced word")
    hi, lo = divmod(value, 256)
    for j in range(8) if b is None else [b]:
        swap = (hi ^ lo) & (255 << (8 - j))
        if (hi ^ swap).bit_count() == 4:
            break
    else:
        raise ValueError("unbalanced bytes")
    header = ''.join('01' if c == '0' else '10' for c in f'{i:04b}{j:03b}')
    return header + f'{hi ^ swap:08b}{lo ^ swap:08b}'


def events(frames):
    """Schedule CLK and DATA changes independently in sample units."""
    edges = []
    for f, bits in enumerate(frames):
        base = f * 8000
        for i in range(30):
            edges.append((base + i * 200 + 50, 1))
            edges.append((base + i * 200 + 150, 1))
        previous = '0'
        for i, bit in enumerate(bits + '0'):
            if bit != previous:
                edges.append((base + i * 200, 2))
            previous = bit
    return sorted(edges)


def render(edges, lead=1, tail=None):
    samples = [0] * lead
    previous = edges[0][0]
    state = 0
    for t, mask in edges:
        samples.extend([state] * (t - previous))
        state ^= mask
        previous = t
    if tail is None:
        tail = 2000 if edges[-1][1] == 2 else 2050
    samples.extend([state] * tail)
    return samples


def check(samples, expected=None):
    messages, errors = decode(samples)
    if expected is None:
        assert errors and not messages, (messages, errors)
    else:
        assert not errors and messages == expected, (messages, errors, expected)


def test_example_and_errors():
    example = frame(4660)
    assert example == '01011010010110' '01110010' '10110100'
    edges = events([example])
    assert [t for t, m in edges if m == 2] == [
        50 * v for v in (4, 8, 12, 20, 24, 28, 36, 40, 44, 52,
                         60, 72, 80, 84, 88, 92, 96, 104, 108, 112)]
    samples = render(edges)
    check(samples, [4660])
    check([], [])
    check([0] * 500, [])
    check([0] * 10000 + samples + [0] * 50000, [4660])
    check(samples[1:])
    check([0, 2] + [0] * 9000)
    check([0, 3] + samples)
    check([0, 1] + [0] * 2005)
    check([((s & 1) << 1) | (s >> 1) for s in samples])
    for bad in [-1, 4, None, 0.0, '0']:
        check(samples + [bad])
    for i in range(30):
        corrupt = example[:i] + str(1 - int(example[i])) + example[i + 1:]
        check(render(events([example, corrupt])))
    for later in (frame(4660, a=5), frame(4660, a=3, b=6)):
        check(render(events([later])))
    for i in range(len(edges)):
        check(render(edges[:i] + edges[i + 1:]))
        check(samples[:1 + edges[i][0] - edges[0][0] + 1])
    # Remove a clock pulse, add a clock pulse, add a DATA glitch,
    # or move a DATA change onto a clock edge.
    check(render(edges[2:]))
    check(render(edges + [(6100, 1), (6200, 1)]))
    check(render(sorted(edges + [(75, 2), (125, 2)])))
    check(render(edges[:2] + [(150, 2)] + edges[3:]))


def test_timing():
    # Cover both initial bits, both final bits and all gap combinations.
    variants = {}
    for word in [0, 65535, 4660, *range(256)]:
        bits = frame(word)
        variants[bits[0], bits[-1]] = word
    assert len(variants) == 4
    seen = set()
    for x in variants.values():
        last = frame(x)[-1]
        minimum = 1956 if last == '1' else 2005
        edges = events([frame(x)])
        check(render(edges, tail=minimum), [x])
        check(render(edges, tail=minimum - 1))
        for y in variants.values():
            edges = events([frame(x), frame(y)])
            varied = [edges[0]]
            for i in range(1, len(edges)):
                d = edges[i][0] - edges[i - 1][0]
                margin = d // 50 + 4
                varied.append((varied[-1][0] + d + (-1)**i * margin, edges[i][1]))
                if d in seen:
                    continue
                seen.add(d)
                for sign in (-1, 1):
                    for extra in (-1, 0, 1):
                        offset = sign * (margin + extra)
                        changed = edges[:i] + [(t + offset, m) for t, m in edges[i:]]
                        check(render(changed), [x, y] if extra <= 0 else None)
            check(render(varied), [x, y])
    assert seen == {50, 100, 2000, 2050, 2100}


def test_words(exhaustive=False):
    rng = random.Random(907)
    words = list(range(65536)) if exhaustive else [rng.randrange(65536) for _ in range(500)]
    for i in range(0, len(words), 500):
        batch = words[i:i + 500]
        check(render(events(map(frame, batch))), batch)


if __name__ == '__main__':
    test_example_and_errors()
    test_timing()
    test_words('--all' in sys.argv)
    print("g09 sender checks passed")
