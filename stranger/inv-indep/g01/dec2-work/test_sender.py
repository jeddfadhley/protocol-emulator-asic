"""Independent Pocket Argument sender and decoder checks. Run with python3."""
from random import Random

from dec2 import decode


def encode(opcode, argument):
    data = f"{argument:04b}"
    out = ""
    used = 0
    for digit in f"{opcode:08b}":
        out += digit
        if digit == "1":
            out += data[used % 4]
            used += 1
    out += data[used:]
    return out + str(out.count("1") % 2)


def edges(frame):
    # Four 1 us slices per cell, then idle.
    slices = [2 * int(b) + clk for b in frame for clk in (0, 1, 1, 0)] + [0]
    return [(i * 50, s) for i, s in enumerate(slices) if s != slices[i - 1]]


def pulse(frame, rate=1000, offsets=None):
    """Render from first rise through the sample before idle. Rate is per mille."""
    transitions = edges(frame)
    times = []
    for i, (tick, state) in enumerate(transitions):
        scaled = tick * rate
        if isinstance(offsets, Random):
            # Pick any integer within two ticks of the exact scaled time.
            times.append(offsets.randint((scaled + 999) // 1000 - 2, scaled // 1000 + 2))
        else:
            times.append(round(scaled / 1000) + (offsets or {}).get(i, 0))
    samples = []
    for i, (start, stop) in enumerate(zip(times, times[1:])):
        samples.extend([transitions[i][1]] * (stop - start))
    return samples


def capture(frame, rate=1000, offsets=None):
    return [0] + pulse(frame, rate, offsets) + [0] * 2400


def reject(samples, reason=""):
    messages, problems = decode(samples)
    assert not messages and problems and reason in str(problems), (reason, messages, problems)
    assert "unreadable" not in str(problems), problems


def test_timing(frame, expected):
    for rate in (980, 1000, 1020):
        for sign in (-1, 1):
            offsets = {i: sign * (2 if i % 2 else -2) for i in range(len(edges(frame)))}
            assert decode(capture(frame, rate, offsets)) == ([expected], [])
    for rate in (950, 977, 1023, 1050):
        reject(capture(frame, rate))

    # No adjacent or first-to-edge test would detect this. Two internal
    # spans require rates strictly below and strictly above 1.
    reject(capture(frame, offsets={3: 2, 6: -3, 9: 2}), "rate")
    reject(capture(frame, 980) + capture(frame, 1020), "rate")
    assert decode(capture(frame) + [0] * 50000 + capture(frame)) == ([expected] * 2, [])


def test_damage(frame):
    assert decode([]) == decode([0] * 9999) == ([], [])
    good = capture(frame)
    reject(good[1:], "initial idle")
    reject(good[:-2400], "return to idle")
    for bad in (-1, 4, 0.5, None):
        reject(good + [bad])
    for i in range(1, len(good) - 2400, 83):
        reject(good[:i + 1])
        if good[i - 1] == good[i] == good[i + 1]:
            reject(good[:i] + [good[i] ^ 1] + good[i:])
    # Damage in a later burst must discard even the good messages.
    reject(good + good[:-2000])
    reject([0, 1] * 10000 + good)


def test_gaps():
    # Put the first edge at -2 and the last at +2 to force r >= rate.
    for rate in (980, 1000, 1020):
        for parity in (0, 1):
            frame = encode(0, parity)
            first = [0] + pulse(frame, rate, {0: -2, len(edges(frame)) - 1: 2})
            msg = {"opcode": 0, "argument": parity}
            idle = (2050 - 50 * parity) * rate // 1000 - 4
            assert decode(first + [0] * idle) == ([msg], [])
            reject(first + [0] * (idle - 1), "short final idle")
            for op in (0, 128):
                next_burst = pulse(encode(op, 2), rate) + [0] * 2400
                gap = idle + (50 * rate // 1000 if not op else 0)
                want = [msg, {"opcode": op, "argument": 2}]
                assert decode(first + [0] * gap + next_burst) == (want, [])
                reject(first + [0] * (gap - 1) + next_burst, "interburst")


def test_content():
    frame = encode(215, 11)
    assert frame == "111001101111100"
    expected = {"opcode": 215, "argument": 11}
    assert decode([0] + pulse(frame) + [0] * 2050) == ([expected], [])
    test_timing(frame, expected)
    test_damage(frame)
    reject(capture(frame[:-1] + "1"), "parity")
    reject(capture(frame[:-1]), "missing")
    reject(capture(frame + "0"), "extra")
    # Flip the fifth insertion and parity, preserving even parity.
    replay = list(encode(255, 0))
    replay[9] = replay[-1] = "1"
    reject(capture(replay), "replay mismatch")
    invalid = capture(replay) + [7] + [0] * 2000 + capture(frame[:-1] + "1")
    messages, problems = decode(invalid)
    assert not messages
    for reason in ("replay", "outside", "parity"):
        assert reason in str(problems), problems
    good = capture(frame)
    reject([((s & 1) << 1) | (s >> 1) for s in good])
    reject([0] + good[51:], "simultaneous")
    reject(good[:51] + [2] * 100 + good[151:])  # lost clock pulse
    reject(good[:201] + [0] * 999 + good[201:])
    reject(good[:201] + [0] * 1000 + good[201:])


def test_all_messages():
    random = Random(121)
    for op in range(256):
        for arg in range(16):
            frame = encode(op, arg)
            want = [{"opcode": op, "argument": arg}]
            assert decode(capture(frame)) == (want, []), (op, arg)
            rate = random.randint(980, 1020)
            assert decode(capture(frame, rate, random)) == (want, []), (op, arg, rate)


if __name__ == "__main__":
    test_content()
    test_gaps()
    test_all_messages()
    print("g01 passed, including 4096 messages at nominal and jittered timings")
