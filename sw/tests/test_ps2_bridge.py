"""pemu.ps2_bridge (Chronium's ps2_host against a USB keyboard through the
Basys 3's PIC24 PS/2 bridge) end to end on the reference model behind the
fake serial bridge, with a PS/2 keyboard pin model standing in for the
PIC24. No board: the loader is faked too."""

import io
import json

import pytest

import test_fpga_host as tfh
from pemu import fpga, ps2_bridge, ps2_peer
from pemu.periph_ext import Ps2Keyboard


class BridgeKeyboard(Ps2Keyboard):
    """Starts typing once Chronium is set up; answers EE with EE."""

    def __init__(self, keys, delay=60_000):
        super().__init__(ps2_peer.DATA, ps2_peer.CLK, half=40 * 2, us=2)
        self.later, self.delay = list(keys), delay

    def step(self, wires):
        self.delay -= 1
        if self.delay == 0:
            self.queue += self.later
        return super().step(wires)

    def _command(self, byte):
        if byte == 0xEE and not getattr(self, "_expect_leds", False):
            self.queue.insert(0, 0xEE)
        else:
            super()._command(byte)


@pytest.fixture
def link():
    return fpga.SerialLink(ser=tfh.FakeBridge())


def typed(word):
    keys = []
    for ch in word:
        keys += [ps2_peer.SET2[ch], 0xF0, ps2_peer.SET2[ch]]
    return keys


def attach(link, keys):
    kb = BridgeKeyboard(keys)
    link.ser.spi.gpio_devs.append(kb)
    return kb


def evidence(tmp_path):
    from pemu import witness
    problems, _ = witness.check(str(tmp_path), decode=False)
    assert not problems, problems
    with open(tmp_path / "run.json") as f:
        return json.load(f)


@pytest.fixture
def bit(tmp_path, monkeypatch):
    """A stand-in .bit, registered as the variant build for the test."""
    import hashlib
    p = tmp_path / "pemu_basys3_ps2.bit"
    p.write_bytes(b"not a real bitstream")
    monkeypatch.setattr(ps2_bridge, "VARIANT_SHA256", hashlib.sha256(p.read_bytes()).hexdigest())
    return str(p)


def go(link, tmp_path, bit, answers, word="chronium", extra=()):
    loads = []

    def loader(path, out):
        loads.append(path)
        return True, "fake openFPGALoader: done\n"

    asked = []

    def ask(q):
        asked.append(q)
        return answers.pop(0)

    out = io.StringIO()
    wdir = tmp_path / "w"
    rc = ps2_bridge.main(["--bit", bit, "--text", word, "--seconds", "0.4", "--out", str(wdir), *extra],
                         link=link, out=out, div=1, wait=lambda: None, ask=ask, loader=loader)
    return rc, out.getvalue(), wdir, loads, asked


def test_go(link, tmp_path, bit):
    kb = attach(link, typed("chronium"))
    rc, text, wdir, loads, asked = go(link, tmp_path, bit, ["Example KB-1", "y"])
    assert rc == 0, text
    assert loads == [bit]
    assert kb.received == [0xED, 0x04, 0xED, 0x00, 0xEE, 0xFF] and not kb.errors and kb.leds == 0x00
    assert "echo 0xEE: line ACK, replies EE" in text and "reset 0xFF: line ACK, replies FA AA" in text
    ev = evidence(wdir)
    assert ev["bitstream_variant"] == "basys-ps2-bridge variant (NOT the lock bitstream)"
    assert ev["bitstream"]["variant"] == ev["bitstream_variant"]
    assert ev["bitstream"]["sha256"] == ps2_bridge.VARIANT_SHA256 and ev["bitstream"]["is_known_variant_build"]
    assert ev["peer"]["board"] == "Digilent Basys 3 PIC24 USB-HID bridge, factory firmware"
    assert ev["peer"]["keyboard"] == "Example KB-1"
    assert ev["result"]["go"] and ev["result"]["leds_seen"] == "y"
    assert (wdir / "logs" / "openfpgaloader.txt").exists()


def test_led_not_seen_is_no_go(link, tmp_path, bit):
    attach(link, typed("chronium"))
    rc, text, wdir, _, _ = go(link, tmp_path, bit, ["n"], extra=["--keyboard", "KB"])
    assert rc == 1 and "NOT on" in text
    assert evidence(wdir)["result"]["leds_seen"] == "n"


def test_wrong_word_is_no_go(link, tmp_path, bit):
    attach(link, typed("chromium"))
    rc, _, _, _, _ = go(link, tmp_path, bit, ["y"], extra=["--keyboard", "KB"])
    assert rc == 1


def test_nothing_received_is_no_go(link, tmp_path, bit):
    rc, text, wdir, _, _ = go(link, tmp_path, bit, [], extra=["--keyboard", "KB"])
    assert rc == 1 and "commands skipped" in text
    assert not evidence(wdir)["result"]["go"]


def test_other_bitstream_is_no_go(link, tmp_path, bit, monkeypatch):
    monkeypatch.setattr(ps2_bridge, "VARIANT_SHA256", "00" * 32)
    attach(link, typed("chronium"))
    rc, text, _, _, _ = go(link, tmp_path, bit, ["y"], extra=["--keyboard", "KB"])
    assert rc == 1 and "not the recorded variant build" in text


def test_loader_failure_stops(link, tmp_path, bit):
    out = io.StringIO()
    rc = ps2_bridge.main(["--bit", bit, "--keyboard", "KB", "--out", str(tmp_path / "w")], link=link,
                         out=out, ask=lambda q: "y", wait=lambda: None,
                         loader=lambda p, o: (False, "no cable"))
    assert rc == 1 and "openFPGALoader failed" in out.getvalue()


def test_help(capsys):
    with pytest.raises(SystemExit) as e:
        ps2_bridge.main(["--help"])
    assert e.value.code == 0 and "--no-load" in capsys.readouterr().out
