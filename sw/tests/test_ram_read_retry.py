"""pemu_board.Pemu.ram_read redoes a 64-word chunk after a host-link
timeout (14 Dec 2026: the Basys 3 link loses a byte of a long read request
now and then) and counts the retry; other errors still raise."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "board"))
sys.path.insert(0, os.path.join(HERE, ".."))
import pemu_board  # noqa: E402
from pemu.fpga import LinkError  # noqa: E402


class FakeLink:
    def __init__(self, fail_at):
        self.fail_at, self.calls, self.syncs, self._pending = set(fail_at), 0, 0, 0

    def _sync(self):
        self.syncs += 1


class Chip(pemu_board.Pemu):
    def __init__(self, link, ram):
        pemu_board.Pemu.__init__(self, link)
        self.ram, self.addr = ram, 0

    def write(self, a, v):
        if a == pemu_board.A_RAM_ADDR:
            self.addr = v

    def read(self, a, n=1):
        self.link.calls += 1
        if self.link.calls in self.link.fail_at:
            raise LinkError("timeout: expected 129 bytes from the FPGA, got 0")
        w = self.ram[self.addr:self.addr + n]
        self.addr += n
        return w if n > 1 else w[0]


class T(unittest.TestCase):
    def test_retry_reads_the_same_words(self):
        ram = list(range(1000, 2024))
        c = Chip(FakeLink({3, 9}), ram)
        self.assertEqual(c.ram_read(0, 1024), ram)
        self.assertEqual(c.link_retries, 2)
        self.assertEqual(c.link.syncs, 2)

    def test_gives_up_after_three_retries(self):
        c = Chip(FakeLink({1, 2, 3, 4}), list(range(64)))
        with self.assertRaises(LinkError):
            c.ram_read(0, 64)

    def test_other_errors_raise(self):
        class Bad(Chip):
            def read(self, a, n=1):
                raise ValueError("not a link error")
        with self.assertRaises(ValueError):
            Bad(FakeLink(()), [0]).ram_read(0, 1)


if __name__ == "__main__":
    unittest.main()
