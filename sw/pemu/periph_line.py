"""Device models for the v5 stage 5 receive scenarios (pe_line).

UsbFsSource: USB full-speed (12 Mbit/s) packets on a D+/D- pair from an
independent clock, with its own line encoder (SYNC, bit stuffing, NRZI,
EOP), clock error and edge jitter. Times are in ns; the bench clock is
50 MHz (20 ns), so a bit is about 4.17 clocks.
"""

import random


class UsbFsSource:
    """Attach `.dp` and `.dm` to two ui_in bits, D+ first (it advances
    time): bench.ui(src.dp, 1); bench.ui(src.dm, 2).
    Full speed: J = D+ high, K = D- high, SE0 = both low."""

    J, K, SE0 = (1, 0), (0, 1), (0, 0)   # (D+, D-)

    def __init__(self, packets, ppm=0.0, phase_ns=0.0, jitter_ns=0.0, gap_bits=30,
                 start_bits=20, seed=1):
        self.bit_ns = 1e9 / 12e6 * (1 + ppm * 1e-6)
        rng = random.Random(seed)
        states = [self.J] * start_bits
        for p in packets:
            states += self._encode(p) + [self.J] * gap_bits
        # each state change becomes an edge at its time, moved by the jitter
        self.edges = []
        cur = None
        for i, s in enumerate(states):
            if s != cur:
                t = phase_ns + i * self.bit_ns
                if i and jitter_ns:
                    t += rng.uniform(-jitter_ns, jitter_ns)
                self.edges.append((t, s))
                cur = s
        self.end_ns = phase_ns + len(states) * self.bit_ns
        self.t, self.k, self.cur = 0.0, 0, self.J
        parent = self

        class _Pin:
            def __init__(self, idx, advance):
                self.idx, self.advance = idx, advance

            def step(self, wires):
                if self.advance:
                    parent._advance()
                return parent.cur[self.idx]

        self.dp, self.dm = _Pin(0, True), _Pin(1, False)

    def _advance(self):
        self.t += 20.0
        while self.k < len(self.edges) and self.edges[self.k][0] <= self.t:
            self.cur = self.edges[self.k][1]
            self.k += 1

    @property
    def done(self):
        return self.t >= self.end_ns

    @classmethod
    def _encode(cls, packet):
        bits = [0, 0, 0, 0, 0, 0, 0, 1]   # SYNC
        for byte in packet:
            bits += [(byte >> i) & 1 for i in range(8)]
        line, level, run = [], cls.J, 0
        for b in bits:
            out = [b]
            run = run + 1 if b else 0
            if run == 6:                    # a 0 after six 1s
                out.append(0)
                run = 0
            for bb in out:
                if bb == 0:
                    level = cls.K if level == cls.J else cls.J
                line.append(level)
        return line + [cls.SE0, cls.SE0, cls.J]
