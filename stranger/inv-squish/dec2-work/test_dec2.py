"""Run with python3 -B stranger/squish/squish/test_dec2.py."""

import random
import unittest

from dec2 import decode


def send(payload):
    """Produce nominal spacings in samples, starting with the reference."""
    width = 60
    widths = [width]
    for byte in payload:
        for bit in f"{byte:08b}":
            width += 5 if bit == "1" else -5
            widths.append(width)
            if width in (40, 80):
                width = 60
                widths.append(width)
    return widths


def capture(*frames, level=0, prefix=1, gap=250, tail=250):
    """Toggle on each symbol boundary and once more to close each frame."""
    samples = [level] * prefix
    for i, widths in enumerate(frames):
        for width in widths:
            level ^= 1
            samples.extend([level] * width)
        level ^= 1
        samples.extend([level] * (tail if i == len(frames) - 1 else gap))
    return samples


class SquishTest(unittest.TestCase):
    def invalid(self, samples, *errors, keep=None):
        messages, problems = decode(samples)
        self.assertTrue(problems, messages)
        self.assertEqual(messages, keep or [])
        for error in errors:
            self.assertIn(error, " ".join(problems))

    def test_examples(self):
        a = [60, 65, 70, 75, 80, 60, 55, 50, 45, 40, 60]
        b = [60, 65, 60, 65, 70, 65, 70, 65, 60]
        self.assertEqual(send([240]), a)
        self.assertEqual(send([180]), b)
        self.assertEqual(decode(capture(a, b)), ([[240], [180]], []))

    def test_idle_and_input(self):
        for samples in ([], [0], [1], [1] * 249, [0] * 1000):
            self.assertEqual(decode(samples), ([], []))
        for bad in (None, 42, [0, None], ["1"], [0, 1, 0.1]):
            self.invalid(bad)
        self.assertEqual(decode([0, 2, 4, 6]), ([], []))

    def test_all_bytes_and_cumulative_drift(self):
        messages = [[b] for b in range(256)]
        for shift in (-1, 0, 1):
            frames = [[d + shift for d in send(m)] for m in messages]
            for level in (0, 1):
                self.assertEqual(decode(capture(*frames, level=level)), (messages, []))

    def test_lengths_and_mixed_jitter(self):
        rng = random.Random(177)
        for size in range(1, 17):
            messages = [[0] * size, [255] * size, [170] * size]
            messages.extend([rng.randrange(256) for _ in range(size)] for _ in range(40))
            frames = [[d + rng.randint(-1, 1) for d in send(m)] for m in messages]
            samples = capture(*frames, prefix=533, gap=311, tail=927, level=size % 2)
            self.assertEqual(decode(samples), (messages, []))

    def test_every_spacing_in_wall_example(self):
        # The example visits every permitted length. A single substitution
        # cannot change a bit and still fit both adjoining symbols here.
        frame = send([240])
        for i, nominal in enumerate(frame):
            for d in range(1, 250):
                changed = frame.copy()
                changed[i] = d
                messages, problems = decode(capture(changed))
                if d in (nominal - 1, nominal, nominal + 1):
                    self.assertEqual((messages, problems), ([[240]], []))
                else:
                    self.assertTrue(problems, (i, d))
                    self.assertFalse(messages)
                    if all(abs(d - w) > 1 for w in range(40, 81, 5)):
                        self.assertIn("timing", " ".join(problems))

    def test_boundaries_and_recovery(self):
        a, b = send([176, 0, 255]), send([7])
        for gap in (82, 249):
            self.invalid(capture(a, b, gap=gap), "timing")
        for gap in (250, 251, 1000):
            self.assertEqual(decode(capture(a, b, gap=gap, tail=gap)),
                             ([[176, 0, 255], [7]], []))
        for tail in (1, 249):
            self.invalid(capture(a, b, tail=tail), "cut off", keep=[[176, 0, 255]])
        self.invalid(capture(a, [], [58, 60], b), "lone flip", "timing", "step",
                     keep=[[176, 0, 255], [7]])

    def test_named_errors(self):
        self.invalid(capture([], tail=1), "lone flip", "cut off")
        self.invalid(capture([55]), "first symbol")
        self.invalid(capture([60, 60]), "step")
        self.invalid(capture([60]), "outside")
        for byte in (0, 255):
            frame = send([byte])
            self.invalid(capture(frame[:-1]), "ends on a wall")
            frame[5] = 55
            self.invalid(capture(frame), "expected snap")
        for n in (1, 7, 9, 15, 127, 129, 136):
            widths = send([170] * 17)[:n + 1]
            errors = []
            if n % 8:
                errors.append("multiple")
            if n < 8 or n > 128:
                errors.append("outside")
            self.invalid(capture(widths), *errors)

    def test_physical_damage(self):
        frame = send([240])
        samples = capture(frame)
        self.invalid(samples[:330], "cut off")
        self.invalid(capture([2 * d for d in frame]), "timing")
        samples[30] ^= 1
        self.invalid(samples, "timing")
        samples = capture(frame)
        samples[61:126] = [samples[60]] * 65
        self.invalid(samples, "timing")
        # A change that still encodes a legal payload must be accepted.
        frame = send([170])
        frame[-1] += 10
        self.assertEqual(decode(capture(frame)), ([[171]], []))


if __name__ == "__main__":
    unittest.main()
