"""jtag_target splits every scan into engine commands of at most SCAN_CHUNK
TCK cycles (14 Dec: on a real ESP32 the BYPASS bits went wrong exactly where a
long command made the engine wait for host data), and the split changes no
bit that is clocked or read."""
import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pemu import jtag_target  # noqa: E402
from pemu.more.jtag import JtagHost  # noqa: E402


class Bench:
    """Echoes TDI back as TDO, and records each command's cycle count."""
    def __init__(self):
        self.sizes, self.last = [], None

    async def send(self, e, words):
        n = words[0] + 1
        self.sizes.append(n)
        self.last = [(words[1 + k // 8] >> (2 * (k % 8) + 1)) & 1 for k in range(n)]

    async def drain(self, e, count):
        bits, n = self.last, len(self.last)
        rx = [sum(b << i for i, b in enumerate(bits[j:j + 16])) for j in range(0, n - n % 16, 16)]
        rest = n % 16
        rx.append(sum(b << (16 - rest + i) for i, b in enumerate(bits[n - rest:])) if rest else 0)
        return rx


class T(unittest.TestCase):
    def scan(self, max_cycles, n, value):
        b = Bench()
        h = JtagHost(b, max_cycles=max_cycles)
        async def go():
            await h.reset()
            return await h.shift_dr(value, n)
        return asyncio.run(go()), b.sizes

    def test_commands_are_short(self):
        got, sizes = self.scan(jtag_target.SCAN_CHUNK, 40, 0x9A4096EC)
        self.assertEqual(jtag_target.SCAN_CHUNK, 8)
        self.assertLessEqual(max(sizes), 8)
        self.assertEqual(got, 0x9A4096EC)

    def test_split_changes_no_bits(self):
        v = 0x1B31E661C5A5
        for n in (5, 40, 64, 288):
            self.assertEqual(self.scan(8, n, v)[0], self.scan(64, n, v)[0])


if __name__ == "__main__":
    unittest.main()
