"""pemu.i2c_xiao on the reference model: Chronium's i2c_master.pasm against
a bit-level stand-in for the RP2040's I2C target block that calls the real
sw/xiao/i2c_target.py (the text sent to the XIAO) for every bus event.
Two controls show the checks can fail: a target at the wrong address, and
a target that never actually holds SCL."""

import io
import json

import pytest

import test_fpga_host as tfh
from pemu import fpga, i2c_xiao

FAST = dict(khz=400, stretches=(0, 60), trap_us=200, timeout_us=600, scan=(0x4F, 0x51))


@pytest.fixture
def link():
    return fpga.SerialLink(ser=tfh.FakeBridge())


def run(link, tmp_path, xiao=None, **kw):
    out = io.StringIO()
    xiao = xiao or i2c_xiao.XiaoSim(link)
    rc = i2c_xiao.run(link, xiao, out, ["test"], out_dir=str(tmp_path), **dict(FAST, **kw))
    with open(tmp_path / "run.json") as f:
        return rc, out.getvalue(), json.load(f)


def test_go_on_the_model(link, tmp_path):
    rc, text, ev = run(link, tmp_path)
    assert rc == 0, text
    c = ev["result"]["checks"]
    assert all(c.values()) and len(c) == 7, c
    assert "ACK from 0x50; 0x51 alone: NACK" in text
    for s in ev["steps"]["stretch"]:
        assert s["wrote"] == s["xiao_saw"] == s["read_back"]
        assert s["xiao_bytes"] == s["read"]
    assert ev["steps"]["stretch"][1]["stats"]["stretched"] == 32
    b = ev["steps"]["bisect"]
    assert b["passes_at"] == b["traps_at"] + 1
    # Chronium's wait is the target's hold (200 us + 8 us latency) less the
    # ticks between the SCL fall and the WAIT (the program's own path).
    assert abs(b["passes_at"] * ev["tick_us"] - 208) < 15, b


def test_wrong_address_is_no_go(link, tmp_path):
    x = i2c_xiao.XiaoSim(link)
    x.dev.address = 0x52
    rc, text, ev = run(link, tmp_path, x, scan=(0x50, 0x52), stretches=(0,), bisect=False)
    assert rc == 1, text
    assert ev["result"]["checks"]["scan_only_0x50"] is False
    assert "NO-GO" in text


def test_a_target_that_never_holds_scl_fails_the_trap_check(link, tmp_path):
    """The script still counts its 'stretches', but SCL is never held: the
    trap check, which only Chronium's own WAIT can pass, catches it."""
    x = i2c_xiao.XiaoSim(link)
    x.time.sleep_us = lambda us: None
    rc, text, ev = run(link, tmp_path, x, stretches=(0,), bisect=False)
    assert rc == 1, text
    assert ev["result"]["checks"]["trap_past_timeout"] is False


def test_device_script_commands():
    ns, _ = i2c_xiao.load_device(lambda: 0)
    cmd = ns["command"]
    assert cmd("FILL 250 0102030405060708") == "I2CT ERR FILL past the end"
    assert cmd("FILL 4 a5b6") == "I2CT OK FILL 4 2"
    assert cmd("DUMP 3 4") == "I2CT MEM 3 00a5b600"
    assert cmd("STRETCH 25") == "I2CT OK STRETCH 25"
    assert cmd("STATS").startswith("I2CT STATS ptr=0 first=0 stretch_us=25 read_bytes=0")
    assert cmd("BOGUS").startswith("I2CT ERR unknown")
    assert cmd("STRETCH x").startswith("I2CT ERR STRETCH")
    assert cmd("QUIT") is None


def test_device_script_pins_are_i2c1_on_the_xiao():
    """RP2040 GPIO n carries I2C((n >> 1) & 1), SDA when n is even
    (ports/rp2/machine_i2c.h IS_VALID_SDA/SCL); D4 = GP6, D10 = GP3."""
    c = i2c_xiao.XIAO_CFG
    assert c["sda"] % 2 == 0 and (c["sda"] >> 1) & 1 == c["id"]
    assert c["scl"] % 2 == 1 and (c["scl"] >> 1) & 1 == c["id"]


def test_cli_sim(link, tmp_path):
    out = io.StringIO()
    rc = i2c_xiao.main(["sim", "--khz", "400", "--stretch", "0", "--trap-us", "200",
                        "--timeout-us", "600", "--scan", "0x50-0x50", "--no-bisect",
                        "--out", str(tmp_path)], link=link, out=out)
    assert rc == 0, out.getvalue()


class FakeXiaoSerial:
    """The XIAO's USB serial port in raw-REPL mode, for the board path
    (RawRepl, XiaoBoard): the script it receives must be the device script,
    and its stdin commands go to the model's copy of that script."""

    def __init__(self, sim):
        self.sim, self.out, self.script, self.mode = sim, bytearray(), bytearray(), "repl"
        self.in_waiting = 0

    def write(self, data):
        if self.mode == "repl":
            if data == b"\r\x01":
                self.mode = "raw"
                self.out += b"raw REPL; CTRL-B to exit\r\n>"
        elif self.mode == "raw":
            if data == b"\x04":
                assert self.script.decode() == i2c_xiao.device_script(i2c_xiao.XIAO_CFG)
                self.mode = "run"
                self.out += b"OK" + b"warning: noise line\r\n" + self.sim.hello.encode() + b"\r\n"
            else:
                self.script += data
        elif self.mode == "run":
            for line in data.decode().splitlines():
                r = self.sim._cmd(line)
                self.out += r.encode() + b"\r\n"
                if r == "I2CT BYE":
                    self.out += b"\x04\x04>"
                    self.mode = "done"
        self.in_waiting = len(self.out)
        return len(data)

    def read(self, n):
        d = bytes(self.out[:n])
        del self.out[:n]
        self.in_waiting = len(self.out)
        return d

    def reset_input_buffer(self):
        self.out.clear()

    def close(self):
        pass


def test_board_path_through_the_raw_repl(link, tmp_path):
    ser = FakeXiaoSerial(i2c_xiao.XiaoSim(link))
    x = i2c_xiao.XiaoBoard(None, ser=ser)
    rc, text, ev = run(link, tmp_path, x, stretches=(0,), bisect=False)
    assert rc == 0, text
    assert ev["xiao_bye"] == "I2CT BYE" and ser.mode == "done"
    assert ev["xiao_other_lines"] == ["warning: noise line"]


def test_read_req_after_the_nack_is_not_counted_or_stretched(link, tmp_path):
    """MicroPython's rp2 port raises READ_REQ again on RX_DONE (the
    controller's NACK); the script sees SCL not held and only re-arms."""
    rc, text, ev = run(link, tmp_path, stretches=(60,), bisect=False)
    assert rc == 0, text
    st = ev["steps"]["stretch"][0]["stats"]
    assert st["read_bytes"] == 32 and st["stretched"] == 32 and st["nack_requests"] == 2, st


def test_fallback_without_the_hold_check(link, tmp_path):
    cfg = dict(i2c_xiao.XIAO_CFG, hold_check=False)
    rc, text, ev = run(link, tmp_path, i2c_xiao.XiaoSim(link, cfg=cfg), stretches=(60,),
                       bisect=False)
    assert rc == 0, text
    st = ev["steps"]["stretch"][0]["stats"]
    assert st["read_bytes"] == 34 and st["stretched"] == 34 and st["nack_requests"] == 0, st
    assert ev["xiao_cfg"]["hold_check"] is False
