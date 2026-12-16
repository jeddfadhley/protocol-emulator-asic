"""Round 6b's two changes, on the model (no board): python3 -m unittest sw/board/test_round6b.py

send() by packet RAM and DMA (round6b.Bench6b) and batched posted writes
(pemu.fpga.SerialLink(batch=True)). The runner path itself is Round 7's and
is tested by test_round7.py.
"""
import json
import os
import random
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import round6 as r6                                       # noqa: E402
import round7 as r7                                       # noqa: E402

# Importing round6b points Round 7's runner at Round 6b (module globals of
# round6 and round7). In one pytest process that would also change what
# test_round7.py tests (its rc_encode FAIL became a PASS under Round 6b's
# send()). So the pointing is undone here and redone for each test below.
POINTED = [(r6, "BoardBench")] + [(r7, n) for n in (
    "link_measure", "gate", "R7B", "FROZEN", "Board", "write_manifest", "check_frozen", "board_one")]
assert "round6b" not in sys.modules, "round6b imported before its test could record round7's own values"
_OWN = [getattr(m, n) for m, n in POINTED]
import round6b as r6b                                     # noqa: E402
_R6B = [getattr(m, n) for m, n in POINTED]
for (m, n), v in zip(POINTED, _OWN):
    setattr(m, n, v)
from pemu.fpga import BATCH_BYTES, SerialLink             # noqa: E402
from pemu.model import A_DMA0_COUNT, A_PIN_OUT            # noqa: E402
from quickserial import QuickSerial                       # noqa: E402

np = r6.np


class Recorder:
    """A serial port that answers the bridge protocol with zeros and keeps
    every write() it was given."""

    def __init__(self):
        self.calls, self.rx = [], bytearray()

    def reset_input_buffer(self):
        self.rx.clear()

    def write(self, data):
        data, i = bytes(data), 0
        self.calls.append(data)
        while i < len(data):
            c = data[i:i + 1]
            if c == b"I":
                self.rx += b"PEMU"
                i += 1
            elif c == b"R":
                self.rx += b"R"
                i += 1
            else:
                k = int.from_bytes(data[i + 1:i + 3], "big")
                self.rx += bytes(k)
                i += 3 + k

    def read(self, n):
        out, self.rx = bytes(self.rx[:n]), self.rx[n:]
        return out

    def close(self):
        pass


def model_verdict(name, bench, read_latency_s=0.001):
    """The attempt on ModelSerial under `bench`; judged as the board trace is
    (20 ms kept after the last edge, round6.CUT_S), one sample per clock."""
    att = r6.load(name)
    ser = r6.ModelSerial(read_latency_s)
    link = SerialLink(ser=ser, batch=True)
    chip = r6.pemu_board.Pemu(link)
    chip.check()
    link.reset()
    t_sync = ser.b.cycles
    b = bench(chip, link, 8.0)
    want, crashed = r6.play(att, b, random.Random(r6.seed(name)))
    link._drain()
    edges = ser.pins.edges
    pins = [p for p in r6.output_pins(att) if p <= 14]
    f0, l0 = r6.first_change(edges, pins, t_sync), r6.last_change(edges, pins)
    a, z = max(0, f0 - 50_000), l0 + int(r6.CUT_S * r6.CLOCK)
    et = np.array([t for t, _ in edges], dtype=np.int64)
    ev = np.array([v for _, v in edges], dtype=np.int64)
    trace = ev[np.maximum(np.searchsorted(et, np.arange(a, z), side="right") - 1, 0)].tolist()
    _, got, bad = r6.decode(att, trace, att.SAMPLERATE)
    return got == want and not bad and crashed is None, b


class Round6b(unittest.TestCase):

    def setUp(self):
        for (m, n), v in zip(POINTED, _R6B):
            setattr(m, n, v)
        self.addCleanup(lambda: [setattr(m, n, v) for (m, n), v in zip(POINTED, _OWN)])

    def test_batch_same_bytes_in_fewer_usb_writes(self):
        streams = {}
        for batch in (False, True):
            ser = Recorder()
            link = SerialLink(ser=ser, batch=batch)
            chip = r6.pemu_board.Pemu(link)
            n0 = len(ser.calls)
            for i in range(63):
                chip.write(A_PIN_OUT, i)
            chip.read(A_PIN_OUT)
            link.close()
            streams[batch] = (b"".join(ser.calls[n0:]), len(ser.calls) - n0)
        self.assertEqual(streams[False][0], streams[True][0])        # same bytes, same order
        self.assertEqual(streams[False][1], 64)                       # one USB write per register access
        self.assertEqual(streams[True][1], 1)                         # one USB write in all

    def test_batch_flushes_at_the_size_limit_and_before_a_wait(self):
        ser = Recorder()
        link = SerialLink(ser=ser, batch=True)
        chip = r6.pemu_board.Pemu(link)
        n0 = len(ser.calls)
        for i in range(400):                                          # 2,400 bytes
            chip.write(A_PIN_OUT, i)
        self.assertTrue(all(len(c) <= BATCH_BYTES + 6 for c in ser.calls[n0:]))
        self.assertLessEqual(link._pending, 2048 + 3)                 # Round 7c's reply-buffer rule
        link.sleep(0)
        self.assertEqual((len(link._out), link._pending), (0, 0))     # nothing held across a wait
        self.assertEqual(sum(len(c) for c in ser.calls[n0:]), 2400)

    def test_replies_over_pyftdi_are_read_without_the_10ms_sleep(self):
        class Dev:                              # pyftdi's Ftdi: read_data returns after one USB poll
            def __init__(self, ser):
                self.ser, self.polls = ser, 0

            def read_data(self, size):
                self.polls += 1
                if self.polls % 2:              # every other poll finds nothing yet
                    return b""
                return Recorder.read(self.ser, min(size, 2))

        class Port(Recorder):
            timeout = 1.0

            def read(self, n):                  # pyftdi's serial read(): the one that sleeps
                raise AssertionError("serial read() used")
        ser = Port()
        ser.udev = Dev(ser)
        link = SerialLink(ser=ser, batch=True)
        chip = r6.pemu_board.Pemu(link)
        for i in range(10):
            chip.write(A_PIN_OUT, i)
        self.assertEqual(chip.read(A_PIN_OUT), 0)
        self.assertEqual(link._pending, 0)
        plain = SerialLink(ser=Recorder())      # without batch: the port's own read(), as before
        self.assertEqual(plain.identify(), b"PEMU")

    def test_send_by_dma_delivers_every_word_with_no_gap(self):
        new = r6b.rate(100, bench=r6b.Bench6b)
        old = r6b.rate(100, bench=r6b.PlainBench)
        self.assertEqual((new["words_taken"], old["words_taken"]), (100, 100))
        self.assertLessEqual(new["longest_gap_clocks"], 4)            # a word a clock or two
        self.assertGreater(old["longest_gap_clocks"], 50_000)         # over 1 ms: the USB read
        self.assertGreater(new["words_per_s"], 8 * old["words_per_s"])
        self.assertEqual(new["host_reads"], 1)

    def test_scenario_that_uses_the_ram_keeps_the_old_send(self):
        ser = r6.ModelSerial()
        link = SerialLink(ser=ser, batch=True)
        chip = r6.pemu_board.Pemu(link)
        b = r6b.Bench6b(chip, link, 8.0)

        async def go():
            await b.ram_write(0, [1, 2, 3])
            await b.send(0, [7])
            await b.send(2, [7])
        r6.asyncio.run(go())
        self.assertTrue(b.own_ram)
        self.assertEqual((b.stats["sends_dma"], b.stats["sends_plain"]), (0, 2))
        self.assertEqual(chip.read(A_DMA0_COUNT), 0)                  # the channel was never started

    def test_rc_encode_starves_word_by_word_and_decodes_by_dma(self):
        ok_old, _ = model_verdict("rc_encode", r6b.PlainBench)
        ok_new, b = model_verdict("rc_encode", r6b.Bench6b)
        self.assertFalse(ok_old)
        self.assertTrue(ok_new)
        self.assertEqual((b.stats["sends_dma"], b.stats["sends_plain"]), (1, 0))

    def test_fake_run_end_to_end(self):
        with tempfile.TemporaryDirectory() as out, mock.patch.object(r6, "ModelSerial", QuickSerial):
            self.assertEqual(r6b.main(["run", "--fake", "--yes", "--out", out, "rc_encode"]), 0)
            v = json.load(open(os.path.join(out, "rc_encode.board.json")))
            self.assertEqual(v["judge"]["verdict"], "PASS")
            self.assertEqual(json.load(open(os.path.join(out, "manifest.json")))["kind"], "round6b")
            s = [json.loads(ln) for ln in open(os.path.join(out, "sends.jsonl"))]
            self.assertEqual((s[0]["name"], s[0]["sends_dma"], s[0]["sends_plain"]), ("rc_encode", 1, 0))

    def test_runner_is_round7s_pointed_at_round6b(self):
        self.assertIs(r6.BoardBench, r6b.Bench6b)
        self.assertIs(r7.Board, r6b.Board)
        self.assertEqual(r7.R7B, r6b.R6B)
        for f in r6b.FROZEN:
            self.assertTrue(os.path.exists(os.path.join(r6.ROOT, f)), f)

    def test_frozen_check_needs_prereg(self):
        old = r6b.R6B
        r6b.R6B = tempfile.mkdtemp()
        try:
            with self.assertRaises(SystemExit):
                r6b.check_frozen()
        finally:
            r6b.R6B = old

    def test_the_37_attempts_are_unchanged(self):
        plan = json.load(open(os.path.join(r7.R7, "plan.json")))
        names = [n for g in plan["groups"] for n in g["attempts"]]
        self.assertEqual(len(names), 37)
        for n in names:
            ref, same = r6.unchanged(n)
            self.assertTrue(same, f"stranger/{n} differs from {ref}")


if __name__ == "__main__":
    unittest.main()
