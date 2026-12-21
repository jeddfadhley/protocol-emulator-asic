"""Run with python3 test_g10.py [--all] for Patch Panel sender checks."""

from itertools import groupby, product
import random
import sys

from dec2 import decode


def characters(nibbles):
    raw = [a + 16 * b for a, b in zip(nibbles[::2], nibbles[1::2])]
    return ''.join('0' + f'{byte:08b}'[::-1] + '1' for byte in raw) + '1' * 10


def frame(cables):
    sockets = [None] * 8
    for label, (a, b, setting) in enumerate(cables):
        sockets[a] = 4 * label + setting // 4
        sockets[b] = 4 * label + setting % 4
    return characters(sockets)


def runs(bits):
    return [(int(bit), len(list(group))) for bit, group in groupby(bits)]


def render(bits, lead=1, changes=None):
    changes = changes or {}
    samples = [1] * lead
    for i, (level, k) in enumerate(runs(bits)):
        samples.extend([level] * changes.get(i, 200 * k))
    return samples


def check(samples, expected=None):
    messages, errors = decode(samples)
    if expected is None:
        assert errors and not messages, (messages, errors)
    else:
        assert not errors and messages == expected, (messages, errors, expected)


def pairings(sockets=tuple(range(8))):
    if not sockets:
        yield []
    for i in range(1, len(sockets)):
        for rest in pairings(sockets[1:i] + sockets[i + 1:]):
            yield [(sockets[0], sockets[i])] + rest


EXAMPLE = [[0, 5, 13], [1, 3, 2], [2, 7, 9], [4, 6, 7]]


def test_example_and_errors():
    bits = frame(EXAMPLE)
    assert bits == '0110000101' '0010101101' '0101110001' '0111110011' + '1' * 10
    assert [4 * i for i, bit in enumerate(bits) if bit != bits[i - 1]] == [
        0, 4, 12, 28, 32, 36, 40, 48, 52, 56, 60, 64,
        72, 76, 80, 84, 88, 92, 104, 116, 120, 124, 144, 152]
    samples = render(bits)
    check(samples, [EXAMPLE])
    check([], [])
    check([1] * 50, [])
    check([1] * 48000 + samples + [1] * 60000, [EXAMPLE])
    check(samples[1:])
    check(samples[:-53])
    check(samples[:-52], [EXAMPLE])
    check(samples + [0])
    check([1, 0] + [1] * 10000)
    for bad in [-1, 2, None, 1.0, '1']:
        check(samples + [bad])
    for slot in range(1, 50):
        check(samples[:1 + slot * 200])
    for slot in [0, 9, 10, 19, 20, 29, 30, 39, *range(40, 50)]:
        corrupt = bits[:slot] + str(1 - int(bits[slot])) + bits[slot + 1:]
        check(render(bits + corrupt))
    for labels in ['10213032', '00132213', '01002332', '01233222']:
        check(render(bits + characters([4 * int(label) for label in labels])))
    # A change confined to h is a different legal setting.
    changed = [c[:] for c in EXAMPLE]
    changed[0][2] = 9
    check(render(bits[:1] + '0' + bits[2:]), [changed])
    # Insert a glitch in each run, and remove each complete internal pulse.
    pos = 1
    for i, (level, k) in enumerate(runs(bits)):
        glitch = samples.copy()
        glitch[pos + 50] ^= 1
        check(glitch)
        if 0 < i < len(runs(bits)) - 1:
            check(samples[:pos] + samples[pos + k * 200:])
        pos += k * 200


def test_pairings_and_timing():
    rng = random.Random(1007)
    messages = []
    seen, tails = set(), set()
    pairs = list(pairings())
    assert len(pairs) == 105
    for pairing in pairs:
        for s in [0, 15, None]:
            cables = [[a, b, s if s is not None else rng.randrange(16)]
                      for a, b in pairing]
            messages.append(cables)
            bits = frame(cables)
            last = len(runs(bits)) - 1
            k = runs(bits)[-1][1]
            if k not in tails:
                tails.add(k)
                check(render(bits, changes={last: 196 * k - 4}), [cables])
                check(render(bits, changes={last: 196 * k - 5}))
            for i, (_, k) in enumerate(runs(bits)):
                if k in seen:
                    continue
                seen.add(k)
                for sign in (-1, 1):
                    for extra in (-1, 0, 1):
                        length = 200 * k + sign * (4 * k + 4 + extra)
                        check(render(bits + bits, changes={i: length}),
                              [cables, cables] if extra <= 0 else None)
    assert seen == set(range(1, 20)) - {10}, seen
    assert tails == set(range(11, 20)), tails
    bits = ''.join(map(frame, messages))
    changes = {i: 200 * k + (-1)**i * (4 * k + 4)
               for i, (_, k) in enumerate(runs(bits))}
    check(render(bits, changes=changes), messages)
    check(render(bits), messages)


def test_label_space():
    # Independent set of all legal socket assignments for a fixed vector of h.
    hs = [3, 0, 2, 2, 1, 1, 3, 1]
    legal = {}
    for pairing in pairings():
        msg = [[a, b, 4 * hs[a] + hs[b]] for a, b in pairing]
        legal[frame(msg)] = [msg]
    assert len(legal) == 105
    for labels in product(range(4), repeat=8):
        bits = characters([4 * l + h for l, h in zip(labels, hs)])
        check(render(bits), legal.get(bits))


if __name__ == '__main__':
    test_example_and_errors()
    test_pairings_and_timing()
    if '--all' in sys.argv:
        test_label_space()
    print("g10 sender checks passed")
