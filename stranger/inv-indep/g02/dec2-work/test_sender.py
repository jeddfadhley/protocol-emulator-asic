"""Independent Change Portrait sender and decoder checks. Run with python3."""
from random import Random

from dec2 import decode


def wrap(data):
    bits = data + str(data.count("1") % 2)
    return "1110" + "".join("10" if b == "0" else "01" for b in bits) + "01"


def encode(earlier, later):
    direction = "".join(a for a, b in zip(f"{earlier:04b}", f"{later:04b}") if a != b)
    return wrap(f"{earlier & later:04b}{earlier | later:04b}" + direction)


def edges(frame):
    levels = [int(h) for h in frame] + [0]
    return [(i * 100, s) for i, s in enumerate(levels) if s != levels[i - 1]]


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
    frame = encode(15, 0)
    msg = {"earlier": 15, "later": 0}
    for rate in (980, 1000, 1020):
        # The first-to-last constraint forces r >= rate.
        first = [0] + pulse(frame, rate, {0: -2, len(edges(frame)) - 1: 2})
        idle = 2 * rate - 4
        assert decode(first + [0] * idle) == ([msg], [])
        reject(first + [0] * (idle - 1), "final idle")
        second = pulse(frame, rate) + [0] * 2400
        assert decode(first + [0] * idle + second) == ([msg, msg], [])
        for gap in (999, 1000, idle - 1):
            reject(first + [0] * gap + second)


def test_content():
    frame = encode(10, 6)
    assert frame == "1110" "10100110" "01010110" "0110" "01" "01"
    expected = {"earlier": 10, "later": 6}
    assert decode([0] + pulse(frame) + [0] * 2000) == ([expected], [])
    test_timing(frame, expected)
    test_damage(frame)
    reject([0, 2], "nonbinary")
    reject(capture(frame[1:]), "start")
    reject(capture(frame[:-4] + "1001"), "parity")
    reject(capture(wrap("100000001")), "illegal map pair")
    invalid = capture(wrap("100000001")) + [2] + [0] * 2000 + capture(frame[:-4] + "1001")
    messages, problems = decode(invalid)
    assert not messages
    for reason in ("illegal map", "nonbinary", "parity"):
        assert reason in str(problems), problems
    reject(capture(wrap("000000001")), "length")
    reject(capture(wrap("000000010")[:-6] + "1001"), "length")
    reject(capture(frame[:6] + "11" + frame[8:]), "Manchester")
    reject(capture(encode(0, 0)[:-2] + "11"), "stop")
    reject(capture(frame, offsets={1: 11}), "start")
    reject(capture(frame, offsets={2: 7}), "invalid run")
    reject(capture(frame, offsets={2: -7}), "invalid run")
    reject(capture(frame, offsets={2: -100}))


def test_all_messages():
    random = Random(122)
    for earlier in range(16):
        for later in range(16):
            frame = encode(earlier, later)
            want = [{"earlier": earlier, "later": later}]
            assert decode(capture(frame)) == (want, []), (earlier, later)
            rate = random.randint(980, 1020)
            assert decode(capture(frame, rate, random)) == (want, []), (earlier, later, rate)


if __name__ == "__main__":
    test_content()
    test_gaps()
    test_all_messages()
    print("g02 passed, including 256 messages at nominal and jittered timings")
