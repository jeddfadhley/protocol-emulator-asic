#!/usr/bin/env python3
"""Which fault gives the bus words recorded on 14 December in test/board/2026-12-14-lab/ps2-hid-rerun1?

Runs the real host tool (sw/pemu/ps2_bridge.py) and sw/programs/ps2_host.pasm on the Python model against a model
keyboard, with one fault planted per case, and compares every command's words with the record. A last case retries the
lost command from ED. Simulation, written 19 December after the board was gone: it shows which faults fit the record,
not which one happened. It assumes the keyboard chip answers FE to a light byte it did not expect.

    python3 tools/ps2_lost_command.py
"""
import io
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "sw"), str(ROOT / "sw" / "tests")]
import test_fpga_host as tfh  # noqa: E402
import test_ps2_bridge as tb  # noqa: E402
from pemu import devbus, fpga, ps2_bridge, ps2_peer  # noqa: E402

RECORD = ROOT / "test/board/2026-12-14-lab/ps2-hid-rerun1/run.json"
LOST = "the keyboard chip confirms ED, then loses it"
CASES = ["no fault", LOST, "the keyboard chip takes ED but never sends FA", "the keyboard chip asks for ED again",
         "ED is taken for another command", "Chronium or the Mac loses the FA"]
FITS = {LOST}


class Keyboard(tb.BridgeKeyboard):
    case, count = "", 0

    def _command(self, byte):
        self.count += 1
        if self.count == 1:
            if self.case == LOST:
                return
            if self.case == CASES[2]:
                queue = list(self.queue)
                super()._command(byte)
                self.queue[:] = queue
                return
            if self.case == CASES[3]:
                self.queue.insert(0, 0xFE)
                return
            if self.case == CASES[4]:
                byte = 0xEE
        super()._command(byte)


def keyboard(case, keys=()):
    link = fpga.SerialLink(ser=tfh.FakeBridge())
    kb = Keyboard(list(keys))
    kb.case = case
    link.ser.spi.gpio_devs.append(kb)
    return link, kb


def replay(case):
    link, kb = keyboard(case, tb.typed("chronoium"))
    if case == CASES[5]:
        poll, left = ps2_peer.Ps2.poll, [1]

        def lossy(self):
            words = poll(self)
            if left and kb.received and 0xFE80 in words:
                left.clear()
                words = [w for w in words if w != 0xFE80]
            return words
        ps2_peer.Ps2.poll = lossy
    with tempfile.TemporaryDirectory() as d:
        ps2_bridge.main(["--text", "chronium", "--seconds", "0.4", "--out", d + "/w", "--keyboard", "model", "--no-load"],
                        link=link, out=io.StringIO(), div=1, wait=lambda: None, ask=lambda q: "y")
        result = json.loads(Path(d, "w", "run.json").read_text())["result"]
    if case == CASES[5]:
        ps2_peer.Ps2.poll = poll
    return case, [c["words"] for c in result["commands"]]


def retry():
    """The same lost byte, with the pair sent again from ED, up to three times."""
    link, kb = keyboard(LOST)
    ps2 = ps2_peer.Ps2(devbus.open_chip(link), link, 1)
    for n in range(1, 4):
        if ps2.command(0xED, [0xFA])["ok"] and ps2.command(0x04, [0xFA])["ok"]:
            return n, kb.leds
    return None, kb.leds


def main():
    want = [c["words"] for c in json.loads(RECORD.read_text())["result"]["commands"]]
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(replay, CASES))
    for case, got in results:
        print(f"{'fits the record' if got == want else 'does not fit   '}  {case}")
    tries, leds = retry()
    print(f"with a retry, the lost command works on try {tries}; light byte {leds:#04x}")
    ok = {c for c, got in results if got == want} == FITS and (tries, leds) == (2, 4)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
