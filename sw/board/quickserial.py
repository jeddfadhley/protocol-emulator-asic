"""Test support: round6.ModelSerial with exact fast-forward over idle clocks.

The fake board (round6.ModelSerial) steps the reference model one clock at
a time, about 60,000 clocks/s in Python. A --fake run spends most of its
clocks waiting: the wiring check alone holds each pin for 30 ms, about
20 million clocks (minutes on a loaded Mac), and a full --fake run of one
attempt took over 7 minutes.

QuickSerial runs the same clocks, but after every CHUNK clocks it checks
whether the chip has reached a fixed point: one more clock leaves the whole
model state (core, pins, device lines) unchanged. The clock is a pure
function of that state (no devices are attached on the board bench; the
only monitor records pin changes), so every further clock would change
nothing either: the cycle counter is moved on in one step. Pin edges, the
cycle count and the final state are the same as ModelSerial's
(test_round7.QuickSerialTest checks this). Never used by a board run.
"""
import pickle

import round6 as r6

CHUNK = 256


class QuickSerial(r6.ModelSerial):

    def _snap(self):
        b = self.b
        return pickle.dumps((b.core, b.wires, b.dev_low, b.dev_high, b.ui_drive))

    def _can_skip(self):
        b = self.b
        return (not b.gpio_devs and not b.ui_devs
                and all(type(m) is r6.Pins for m in b.monitors))

    def _run(self, n):
        if self.b.cycles + n > self.cap:
            raise TimeoutError(f"dry run: over {self.cap} clocks")
        b = self.b
        while n > 0:
            k = min(n, CHUNK)
            r6._now(b.run(k))
            n -= k
            if n and self._can_skip():
                s0 = self._snap()
                r6._now(b.run(1))
                n -= 1
                if self._snap() == s0:          # a fixed point: the rest change nothing
                    b.cycles += n
                    return
