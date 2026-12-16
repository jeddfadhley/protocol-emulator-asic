"""Tests of sw/board/round7.py without the board (ROUND7-BOARD.md, "Runner tests").

    python3 -m unittest sw/board/test_round7.py -v

The board is Round 6's fake board: pemu.fpga.SerialLink on ModelSerial (the
reference model behind the bridge's byte protocol) with a simulated capture.
The pyftdi link is a ModelSerial dressed as a pyftdi serial object, so the
code that opens the link and sets the latency timer runs too. No hardware,
no attempt on the board.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import round7 as r7                                      # noqa: E402
from quickserial import QuickSerial                      # noqa: E402
r6 = r7.r6
PLAN = json.load(open(os.path.join(r7.R7, "plan.json")))
FAST = "stepper_motor"        # burst 30 MHz, predicted PASS, a few seconds on the model
FAILS = "rc_encode"           # stream 5 MHz, predicted FAIL (host timing)


class FtdiDev:
    def __init__(self):
        self.lat = 16

    def set_latency_timer(self, ms):
        self.lat = ms

    def get_latency_timer(self):
        return self.lat


class PyftdiLike(QuickSerial):
    """A ModelSerial (idle clocks fast-forwarded, quickserial.py) with the
    pyftdi serial object's udev."""

    def __init__(self, read_latency_s):
        super().__init__(read_latency_s)
        self.udev = FtdiDev()


def ftdi_board(read_latency_s=0.001, opened=None):
    def serial_for_url(url, baudrate, timeout):
        opened.update(url=url, baudrate=baudrate, timeout=timeout) if opened is not None else None
        s = PyftdiLike(read_latency_s)
        if opened is not None:
            opened["ser"] = s
        return s
    bd = r7.Board(None, serial_for_url=serial_for_url)
    bd.fake = True            # capture: Round 6's FakeCapture on the model's pins
    return bd


class Flaky:
    """A capture factory: the first `bad` tries fail as `how`, then the fake capture."""

    def __init__(self, bd, bad, how="sigrok"):
        self.bd, self.bad, self.how, self.n = bd, bad, how, 0

    def __call__(self, rate, samples, out, pins):
        self.n += 1
        real = self.bd.capture(rate, samples, out, pins)
        if self.n > self.bad:
            return real
        how = self.how

        class Bad:
            log = ["(test: failing capture)"]

            def start(self, timeout=20.0):
                if how == "nostart":
                    raise r7.LinkError("harness: sigrok-cli never started the device")
                real.start()

            def finish(self, timeout):
                if how == "sigrok":
                    raise r7.LinkError("harness: sigrok-cli exit 1")
                if how == "runner":
                    raise RuntimeError("test: the runner raised")
                if how == "crash":
                    raise KeyboardInterrupt
                return real.finish(timeout)
        return Bad()


class FtdiBuffer:
    """The FT2232HQ's host-bound buffer as pyftdi sees it: nothing is read
    until the host asks, and bytes past CAP are lost. The bridge's byte
    protocol for 'I', 'R' and 'S' only (replies are zeros)."""
    CAP = 4096

    def __init__(self):
        self.buf, self.lost, self.timeout, self.cmd = bytearray(), 0, 0.1, bytearray()

    def _put(self, data):
        room = self.CAP - len(self.buf)
        self.buf += data[:max(room, 0)]
        self.lost += max(len(data) - max(room, 0), 0)

    def write(self, data):
        self.cmd += data
        while self.cmd:
            c = self.cmd[0]
            if c == ord("I"):
                self._put(b"PEMU"); del self.cmd[:1]
            elif c == ord("R"):
                self._put(b"R"); del self.cmd[:1]
            elif c == ord("S"):
                if len(self.cmd) < 3:
                    return
                n = int.from_bytes(self.cmd[1:3], "big")
                if len(self.cmd) < 3 + n:
                    return
                self._put(bytes(n)); del self.cmd[:3 + n]
            else:
                raise AssertionError(f"unexpected command {c}")

    def read(self, n):
        out = bytes(self.buf[:n]); del self.buf[:n]
        return out

    def reset_input_buffer(self):
        self.buf.clear()


class Round7(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp(prefix="round7-test-")
        self.log = []

    def say(self, s):
        self.log.append(s)

    def files(self):
        return sorted(os.listdir(self.out))

    # ---- the one change: the link
    def test_link_opened_by_pyftdi_with_latency_timer_1(self):
        opened = {}
        bd = ftdi_board(opened=opened)
        self.assertEqual(opened["url"], "ftdi://0x0403:0x6010/2")
        self.assertEqual(opened["baudrate"], 1_000_000)
        self.assertEqual(opened["ser"].udev.lat, 1)
        self.assertEqual(bd.link_info["latency_timer_ms"], 1)
        self.assertEqual(bd.link_info["latency_timer_readback_ms"], 1)

    def test_latency_timer_survives_a_timeout_change(self):
        """AMENDMENT. pyftdi re-enables its dynamic latency (timer 12 ms) on
        every timeout change; SerialLink.clock_hz() changes the timeout."""
        class ReconfDev(FtdiDev):
            dyn = None

            def set_dynamic_latency(self, lmin, lmax, threshold):
                self.dyn = (lmin, lmax, threshold) if threshold else None
                if threshold:
                    self.lat = lmin

        class PyftdiReconf(r6.ModelSerial):
            def __init__(self, read_latency_s):
                self.udev = ReconfDev()
                super().__init__(read_latency_s)

            def _reconfigure_port(self):            # what pyftdi's Serial does
                self.udev.set_dynamic_latency(12, 200, 50)

            @property
            def timeout(self):
                return getattr(self, "_t", None)

            @timeout.setter
            def timeout(self, v):                   # what pyserial's setter does
                self._t = v
                self._reconfigure_port()
        opened = {}

        def serial_for_url(url, baudrate, timeout):
            s = PyftdiReconf(0.001)
            s._reconfigure_port()                   # pyftdi: on open
            opened["ser"] = s
            return s
        bd = r7.Board(None, serial_for_url=serial_for_url)
        bd.link.ser.timeout = 0.3                   # as clock_hz() does
        self.assertEqual(opened["ser"].udev.lat, 1)
        self.assertIsNone(opened["ser"].udev.dyn)
        self.assertEqual(bd.link_info["latency_timer_after_setup_ms"], 1)

    def test_gate_stops_a_16ms_link_before_any_attempt(self):
        bd = ftdi_board(read_latency_s=0.016)
        a = SimpleNamespace(fake=True, out=self.out, group=None, names=[FAST], yes=True)
        rc = r7.cmd_run(a, bd=bd)
        self.assertEqual(rc, 2)
        self.assertEqual(self.files(), ["link-1.json", "run.log"])
        self.assertGreater(json.load(open(os.path.join(self.out, "link-1.json")))["read_round_trip_ms"], 15)

    def test_gate_passes_a_1ms_link(self):
        thr = r7.link_measure(ftdi_board(), 200, 20)
        self.assertTrue(r7.gate(thr))
        self.assertAlmostEqual(thr["read_round_trip_ms"], 1.0, delta=0.1)

    def test_pyftdi_errors_are_link_errors(self):
        for s in ("scenario raised USBError(60, 'Operation timed out')",
                  "scenario raised FtdiError('UsbError: [Errno 5]')",
                  "scenario raised LinkError('timeout')", "SerialException('x')"):
            self.assertTrue(r7.is_link_error(s), s)
        self.assertFalse(r7.is_link_error("scenario raised AssertionError('x')"))
        self.assertFalse(r7.is_link_error(None))

    # ---- folders: one per try, never reused, manifest names the judged one
    def test_pass_on_try_1_folder_and_manifest(self):
        bd = ftdi_board()
        self.assertEqual(r7.attempt(FAST, bd, PLAN, self.out, self.say), "judged")
        rec = json.load(open(os.path.join(self.out, f"{FAST}.board.json")))
        self.assertEqual((rec["try"], rec["folder"]), (1, f"{FAST}.try1"))
        self.assertEqual(rec["judge"]["verdict"], "PASS")
        self.assertFalse(os.path.exists(os.path.join(self.out, FAST)))
        self.assertEqual(r7.write_manifest(self.out), 1)
        e = json.load(open(os.path.join(self.out, "manifest.json")))["entries"][0]
        self.assertTrue(e["file"].startswith(f"{FAST}.try1/"))
        self.assertTrue(os.path.exists(os.path.join(self.out, e["file"])))
        w = json.load(open(os.path.join(self.out, f"{FAST}.try1", "witness.json")))
        self.assertTrue(w["folder"].endswith(f"{FAST}.try1"))
        self.assertFalse([f for f in self.files() if f.endswith(".raw.sr")])
        # judged: a second call never runs it again
        self.assertEqual(r7.attempt(FAST, bd, PLAN, self.out, self.say), "judged")
        self.assertIn("already judged", self.log[-1])
        # the witness folder holds (hashes, re-render, stand-in decode)
        p = subprocess.run([sys.executable, os.path.join(r6.ROOT, "tools", "check_witness.py"),
                            os.path.join(self.out, f"{FAST}.try1")], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout[-1500:] + p.stderr[-1500:])

    def test_harness_faults_then_pass_on_try_3(self):
        bd = ftdi_board()
        self.assertEqual(r7.attempt(FAST, bd, PLAN, self.out, self.say, capture=Flaky(bd, 2)), "judged")
        rec = json.load(open(os.path.join(self.out, f"{FAST}.board.json")))
        self.assertEqual((rec["try"], rec["folder"]), (3, f"{FAST}.try3"))
        for k in (1, 2):
            h = json.load(open(os.path.join(self.out, f"{FAST}.try{k}.harness.json")))
            self.assertIn("sigrok-cli exit 1", h["harness_fault"])
        r7.write_manifest(self.out)
        e = json.load(open(os.path.join(self.out, "manifest.json")))["entries"][0]
        self.assertTrue(e["file"].startswith(f"{FAST}.try3/"))   # Round 6's misnamed-folder bug

    def test_three_faults_is_a_harness_fault_and_no_fourth_try(self):
        bd = ftdi_board()
        flaky = Flaky(bd, 99, "nostart")
        self.assertEqual(r7.attempt(FAST, bd, PLAN, self.out, self.say, capture=flaky), "harness")
        self.assertEqual(flaky.n, 3)
        self.assertEqual(r7.faulted_tries(self.out, FAST), [1, 2, 3])
        self.assertFalse(os.path.exists(os.path.join(self.out, f"{FAST}.board.json")))
        # a later start does not try again
        self.assertEqual(r7.attempt(FAST, bd, PLAN, self.out, self.say, capture=flaky), "harness")
        self.assertEqual(flaky.n, 3)
        r6.R6 = r7.R7
        txt = r7.report(self.out)
        self.assertIn(f"| `{FAST}` | burst 30 MHz | - | - | **HARNESS FAULT** | 3 tries |", txt)

    def test_a_fail_is_never_rerun(self):
        bd = ftdi_board()
        self.assertEqual(r7.attempt(FAILS, bd, PLAN, self.out, self.say), "judged")
        rec = json.load(open(os.path.join(self.out, f"{FAILS}.board.json")))
        self.assertEqual((rec["try"], rec["judge"]["verdict"]), (1, "FAIL"))
        self.assertEqual(r7.attempt(FAILS, bd, PLAN, self.out, self.say), "judged")
        self.assertEqual(r7.tries_used(self.out, FAILS), [1])

    def test_runner_exception_is_a_harness_fault(self):
        bd = ftdi_board()
        self.assertEqual(r7.attempt(FAST, bd, PLAN, self.out, self.say, capture=Flaky(bd, 1, "runner")),
                         "judged")
        h = json.load(open(os.path.join(self.out, f"{FAST}.try1.harness.json")))
        self.assertTrue(h["harness_fault"].startswith("runner: RuntimeError"))
        self.assertEqual(json.load(open(os.path.join(self.out, f"{FAST}.board.json")))["try"], 2)

    def test_runner_crash_is_recovered_as_a_harness_fault(self):
        bd = ftdi_board()
        with self.assertRaises(KeyboardInterrupt):
            r7.attempt(FAST, bd, PLAN, self.out, self.say, capture=Flaky(bd, 1, "crash"))
        self.assertTrue(os.path.exists(os.path.join(self.out, f"{FAST}.try1.started.json")))
        self.assertFalse(os.path.exists(os.path.join(self.out, f"{FAST}.try1.harness.json")))
        bd2 = ftdi_board()                               # the next start of the runner
        self.assertEqual(r7.attempt(FAST, bd2, PLAN, self.out, self.say), "judged")
        h = json.load(open(os.path.join(self.out, f"{FAST}.try1.harness.json")))
        self.assertIn("runner process ended", h["harness_fault"])
        self.assertIn(f"{FAST}.try1.started.json", h["left_behind"])
        self.assertTrue(os.path.exists(os.path.join(self.out, f"{FAST}.try1.started.json")))   # kept
        self.assertEqual(json.load(open(os.path.join(self.out, f"{FAST}.board.json")))["try"], 2)

    def test_tries_numbering_and_never_overwrite(self):
        for fn in ("x.try1.harness.json", "x.try2", ".x.try4.raw.sr", "x.try0.harness.json",
                   "xy.try7.harness.json", "x.board.json.part"):
            p = os.path.join(self.out, fn)
            os.makedirs(p) if fn == "x.try2" else open(p, "w").close()
        self.assertEqual(r7.tries_used(self.out, "x"), [1, 2, 4])
        p = os.path.join(self.out, "a.json")
        r7._xwrite(p, {"a": 1})
        with self.assertRaises(FileExistsError):
            r7._xwrite(p, {"a": 2})
        self.assertEqual(json.load(open(p)), {"a": 1})
        d = os.path.join(self.out, "w")
        os.makedirs(d)
        open(os.path.join(d, "f"), "w").close()
        with self.assertRaises(FileExistsError):
            r7.witness.Witness(d, "t", "s", {})

    def test_board_one_refuses_a_used_try(self):
        bd = ftdi_board()
        os.makedirs(os.path.join(self.out, f"{FAST}.try1"))
        with self.assertRaises(FileExistsError):
            r7.board_one(FAST, bd, PLAN, self.out, 1)

    def test_fake_run_command_end_to_end(self):
        a = SimpleNamespace(fake=True, out=self.out, group=[1], names=[FAST], yes=True)
        with mock.patch.object(r6, "ModelSerial", QuickSerial):
            self.assertEqual(r7.cmd_run(a), 0)
        f = self.files()
        self.assertIn(f"{FAST}.try1", f)
        self.assertIn("wiring-group1", f)
        self.assertIn("manifest.json", f)
        self.assertIn("PASS", open(os.path.join(self.out, "run.log")).read())

    def test_frozen_check_needs_prereg(self):
        old = r7.R7B
        try:
            r7.R7B = self.out
            with self.assertRaises(SystemExit):
                r7.check_frozen()
        finally:
            r7.R7B = old

    def test_link_checked_before_every_try(self):
        """Round 7b: a link outside the gate stops the runner before the try;
        no try is used."""
        bd = ftdi_board()
        self.assertTrue(r7.link_check(bd)[0])
        bd.link.ser.udev.lat = 12                   # as pyftdi's dynamic latency would
        with self.assertRaises(SystemExit):
            r7.attempt(FAST, bd, PLAN, self.out, self.say)
        self.assertEqual(r7.tries_used(self.out, FAST), [])
        self.assertIn("link check FAILED", "\n".join(self.log))

    def test_posted_writes_never_overflow_the_ftdi_buffer(self):
        """Round 7c: 2000 posted register writes (round6.link_throughput) over
        a link that loses bytes past the FT2232HQ's 4 KB. Fails on Round 7b's
        fpga.py (drain at 4096 pending: 4097 of 4098 bytes, as on 14 Dec)."""
        from pemu.fpga import SerialLink
        ser = FtdiBuffer()
        link = SerialLink(ser=ser)
        for i in range(2000):
            link.transfer(bytes([0x10, i & 0xFF, 0x00]))
        link._drain()
        self.assertEqual(ser.lost, 0)

    def test_copies_equal_round6(self):
        for f in ("plan.json", "attempts.txt"):
            self.assertEqual(open(os.path.join(r6.STRANGER, "round6", f), "rb").read(),
                             open(os.path.join(r7.R7, f), "rb").read())
        self.assertEqual(len([n for n, a in PLAN["attempts"].items() if a["cls"] == "CAPTURE"]), 37)

    def test_run_refuses_another_link(self):
        with self.assertRaises(SystemExit):
            r7.main(["run", "--latency-timer", "16"])


    def test_inputs_check_refuses_an_open_strap(self):
        """Round 7d: JC4 open (its pull-up sets ui_in[7]) or any JC input high
        fails the check; all grounded passes. Round 7c's surprise FAILs ran
        with JC1-JC4 open."""
        from pemu.model import A_PIN_IN, A_PIN_OUT

        class Stub:
            def __init__(self, pin_in, pin_out):
                self.v = {A_PIN_IN: pin_in, A_PIN_OUT: pin_out}
                self.resets = 0

            def reset(self):
                self.resets += 1

            def read(self, a):
                return self.v[a]
        ok, info = r7.inputs_grounded(Stub(0, 0), Stub(0x0000, 0x0000))
        self.assertTrue(ok)
        st = Stub(0x8E00, 0x7F00)            # Round 7c's state: strap high, pins 8-14 high
        ok, info = r7.inputs_grounded(st, st)
        self.assertFalse(ok)
        self.assertEqual(info["inputs_high"], [9, 10, 11, 15])
        self.assertEqual(info["outputs_high_after_reset"], list(range(8, 15)))
        self.assertEqual(st.resets, 1)
        ok, _ = r7.inputs_grounded(Stub(0, 0), Stub(1 << 15, 0))
        self.assertFalse(ok)


class QuickSerialTest(unittest.TestCase):
    """quickserial.QuickSerial gives the fake board's results exactly:
    the same pin edges, cycle count and model state as ModelSerial."""

    def run_both(self, script):
        from pemu.fpga import SerialLink
        out = []
        for cls in (r6.ModelSerial, QuickSerial):
            ser = cls(0.001)
            link = SerialLink(ser=ser)
            chip = r6.pemu_board.Pemu(link)
            chip.check()
            link.reset()
            script(link, chip)
            link._drain()
            out.append((ser.b.cycles, list(ser.pins.edges), QuickSerial._snap(ser)))
        return out

    def test_same_edges_cycles_and_state(self):
        from pemu.asm import assemble
        from pemu.host import EngineConfig
        from pemu.model import A_PIN_OE, A_PIN_OUT
        prog = assemble(".program blink\n.wrap_target\n    set pins, 1 [31]\n    set pins, 0 [31]\n.wrap\n")

        def script(link, chip):
            chip.write(A_PIN_OE, 0xFF)
            for p in range(3):                  # the wiring check's pattern, shorter
                chip.write(A_PIN_OUT, 1 << p)
                link.sleep(0.002)
                chip.write(A_PIN_OUT, 0)
                link.sleep(0.002)
            chip.read(A_PIN_OUT)
            b = r6.BoardBench(chip, link, 8.0)

            async def go():
                await b.setup(0, prog, 0, EngineConfig(clkdiv=0, set_base=0, set_count=1))
                await b.start(1)
            r6.asyncio.run(go())
            link.sleep(0.001)                   # an engine running: never a fixed point
        (c0, e0, s0), (c1, e1, s1) = self.run_both(script)
        self.assertEqual(c0, c1)
        self.assertEqual(e0, e1)
        self.assertEqual(s0, s1)
        self.assertGreater(len(e0), 20)


if __name__ == "__main__":
    unittest.main()
