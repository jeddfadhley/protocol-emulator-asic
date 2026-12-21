"""SQUISH: a strict decoder written from SPEC.md alone.

Samples are integers, one per 20 ns (50 MHz). Only bit 0 carries DATA.
"""

WIRES = ["DATA"]
IDLE = 250
WALLS = (8, 16)


class _Message:
    def __init__(self):
        self.previous = None
        self.bit_count = 0
        self.payload = []
        self.errors = {}

    def error(self, sample, reason):
        # Bound diagnostic storage even for a frame with millions of flips.
        first, count = self.errors.get(reason, (sample, 0))
        self.errors[reason] = (first, count + 1)

    def symbol(self, start, duration):
        n = (duration + 2) // 5
        if not 8 <= n <= 16 or abs(duration - 5 * n) > 1:
            self.error(start, "invalid symbol timing")

        # Keep checking the rounded lengths after a fault. A message with
        # any error will be discarded, even if the remaining steps work.
        p = self.previous
        self.previous = n
        if p is None:
            if n != 12:
                self.error(start, "first symbol must be 12")
        elif p in WALLS:
            if n != 12:
                self.error(start, "expected snap to 12 after wall")
        elif abs(n - p) != 1:
            self.error(start, "expected a step of one unit")
        else:
            if self.bit_count < 128:
                if self.bit_count % 8 == 0:
                    self.payload.append(0)
                self.payload[-1] = (self.payload[-1] << 1) | int(n > p)
            self.bit_count += 1

    def finish(self, last_flip, quiet, messages, problems):
        if self.previous is None:
            self.error(last_flip, "lone flip without a symbol")
        elif self.previous in WALLS:
            self.error(last_flip, "message ends on a wall without a snap")
        if not 8 <= self.bit_count <= 128:
            self.error(last_flip, f"bit count {self.bit_count} outside 8..128")
        if self.bit_count % 8:
            self.error(last_flip, f"bit count {self.bit_count} is not a multiple of 8")
        if quiet < IDLE:
            self.error(last_flip, f"message cut off after {quiet} samples of idle")

        if not self.errors:
            messages.append(self.payload)
        for reason, (first, count) in self.errors.items():
            suffix = f" ({count} occurrences)" if count > 1 else ""
            problems.append(f"sample {first}: {reason}{suffix}")


def decode(samples):
    """Return complete valid messages in order and problems across all frames."""
    messages = []
    problems = []
    previous_level = None
    last_flip = None
    try:
        for i, sample in enumerate(samples):
            level = sample & 1
            if previous_level is not None and level != previous_level:
                if last_flip is None:
                    message = _Message()
                elif i - last_flip >= IDLE:
                    message.finish(last_flip, i - last_flip, messages, problems)
                    message = _Message()
                else:
                    message.symbol(last_flip, i - last_flip)
                last_flip = i
            previous_level = level
    except Exception:
        problems.append("unreadable capture, expected integer samples")
        return messages, problems

    if last_flip is not None:
        # The sample containing the closing flip counts toward the idle time.
        message.finish(last_flip, i + 1 - last_flip, messages, problems)
    return messages, problems
