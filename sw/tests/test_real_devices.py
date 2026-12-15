"""The real-device commands (docs/real-devices.md) run end to end on the
reference model behind the fake serial bridge of test_fpga_host, with the
device models of pemu.devmodels on the pins: a BME280 on I2C, a W25Q flash
on SPI, and the XIAO's own PIO receiver program on pin 7.
"""

import io
import json
import os

import pytest

import test_fpga_host as tfh
from pemu import bme280, devmodels, fpga, w25q, xiao_uart
from pemu.scenarios import CS, MISO, MOSI, SCK, SCL, SDA


@pytest.fixture
def link():
    return fpga.SerialLink(ser=tfh.FakeBridge())


def plug(link, dev):
    link.ser.spi.gpio_devs.append(dev)
    return dev


def evidence(tmp_path):
    """run.json of a run; the folder must also be a witness that holds."""
    from pemu import witness
    problems, _ = witness.check(str(tmp_path), decode=False)
    assert not problems, problems
    with open(tmp_path / "run.json") as f:
        return json.load(f)


# ---------------------------------------------------------------- BME280

def test_bme280_compensation_matches_the_datasheet_example():
    """BMP280 datasheet 3.12: adc_T 519888 -> 25.08 degC, adc_P 415148 -> 100653 Pa
    (the datasheet's floating-point result is 100653.27 Pa)."""
    c = devmodels.CALIB_EXAMPLE
    t, t_fine = bme280.compensate_t(519888, c)
    assert t == 2508 and t_fine == 128422
    assert abs(bme280.compensate_p(415148, c, t_fine) / 256 - 100653.27) < 1.0


def test_bme280_calibration_bytes_round_trip():
    c0, c1 = bme280.calib_bytes(devmodels.CALIB_EXAMPLE)
    assert bme280.parse_calib(c0, c1) == devmodels.CALIB_EXAMPLE


@pytest.mark.parametrize("t,p,h", [(22.5, 101325.0, 45.0), (-10.0, 95000.0, 10.0),
                                   (35.25, 104000.0, 85.5)])
def test_bme280_model_raw_values_compensate_back(t, p, h):
    c = devmodels.CALIB_EXAMPLE
    adc_t, adc_p, adc_h = devmodels.raw_for(t, p, h, c)
    tc, t_fine = bme280.compensate_t(adc_t, c)
    assert abs(tc / 100 - t) <= 0.01
    assert abs(bme280.compensate_p(adc_p, c, t_fine) / 256 - p) < 2.0
    assert abs(bme280.compensate_h(adc_h, c, t_fine) / 1024 - h) < 0.05


def test_bme280_whole_flow(link, tmp_path):
    breath = lambda n: (21.0 + 0.5 * n, 100_900.0, 40.0 + 6.0 * n)   # noqa: E731
    dev = plug(link, devmodels.Bme280Model(SDA, SCL, address=0x76, env=breath))
    out = io.StringIO()
    rc = bme280.run(link, out, ["test"], seconds=3, interval=0, khz=400,
                    out_dir=str(tmp_path), settle=0)
    text = out.getvalue()
    assert rc == 0, text
    assert "scan 0x08-0x77: 0x76" in text
    assert "chip ID 0x60 = BME280" in text
    assert "T  21.00 C   P  1009.00 hPa   H  40.00 %RH" in text
    assert "T  22.00 C" in text and "H  52.00 %RH" in text
    assert "GO: BME280 at 0x76" in text and "(breath seen)" in text
    assert dev.resets == 1 and dev.ctrl_meas == 0x27 and dev.ctrl_hum == 0x01
    ev = evidence(tmp_path)
    assert ev["result"]["go"] and ev["result"]["kind"] == "BME280"
    assert ev["calib"] == devmodels.CALIB_EXAMPLE
    assert len(ev["samples"]) == 3 and ev["i2c_log"]


def test_bme280_counterfeit_bmp280_is_named(link, tmp_path):
    plug(link, devmodels.Bme280Model(SDA, SCL, address=0x77, chip_id=0x58))
    out = io.StringIO()
    rc = bme280.run(link, out, [], seconds=1, interval=0, khz=400, scan=False,
                    out_dir=str(tmp_path), settle=0)
    text = out.getvalue()
    assert rc == 0, text
    assert "chip ID 0x58 = BMP280" in text and "no humidity sensor (BMP280)" in text
    assert "T  22.50 C   P  1013.25 hPa" in text


def test_bme280_nothing_wired_is_no_go(link, tmp_path):
    out = io.StringIO()
    rc = bme280.run(link, out, [], seconds=1, interval=0, khz=400, out_dir=str(tmp_path),
                    settle=0)
    assert rc == 1
    assert "no device ACKs" in out.getvalue() and "NO-GO" in out.getvalue()


def test_bme280_cli(link, tmp_path):
    plug(link, devmodels.Bme280Model(SDA, SCL, address=0x76))
    out = io.StringIO()
    rc = bme280.main(["--seconds", "1", "--interval", "0", "--khz", "400", "--no-scan",
                      "--settle", "0", "--out", str(tmp_path)], link=link, out=out)
    assert rc == 0, out.getvalue()


# ---------------------------------------------------------------- W25Q

def flash(**kw):
    return devmodels.W25qModel(SCK, MOSI, MISO, CS, **kw)


def test_w25q_whole_flow(link, tmp_path):
    dev = plug(link, flash(power_down=True))
    dev.mem.update({a: 0x5A for a in range(0, 300)})        # old data in the page
    cycles = []
    out = io.StringIO()
    rc = w25q.run(link, out, [], addr=0, seed=42, khz=3125, fast_khz=12500,
                  wait=lambda: cycles.append(dev.power_cycle()), out_dir=str(tmp_path))
    text = out.getvalue()
    assert rc == 0, text
    assert "JEDEC ID EF 40 17 = Winbond W25Q64, 8 MiB" in text
    assert "0xAB device ID 0x16" in text
    assert "unique ID D1D2D3D4C5C6C7C8" in text
    assert "as found: 5a 5a" in text and "page reads all 0xFF" in text
    assert text.count("exact (256 of 256)") == 4 and "12.500 MHz" in text
    assert cycles == [None]
    data = w25q.pattern(42)
    assert bytes(dev.read_byte(a) for a in range(256)) == data
    assert all(dev.read_byte(a) == 0xFF for a in range(256, 4096))   # the rest of the sector
    ev = evidence(tmp_path)
    assert ev["result"]["go"] and ev["result"]["pattern"] == data.hex()
    assert all(polls > 0 for _, polls in ev["result"]["busy_polls"])  # BUSY was seen and waited
    assert dev.ignored == 0


def test_w25q_block_protect_is_no_go(link, tmp_path):
    dev = plug(link, flash(status=0x1C))
    dev.mem.update({a: 0 for a in range(256)})
    out = io.StringIO()
    rc = w25q.run(link, out, [], seed=1, khz=3125, fast_khz=0, power_cycle=False,
                  out_dir=str(tmp_path))
    assert rc == 1
    assert "block protect bits set" in out.getvalue() and "NOT erased" in out.getvalue()
    assert dev.ignored == 2


def test_w25q_no_flash_is_no_go(link, tmp_path):
    out = io.StringIO()
    rc = w25q.run(link, out, [], khz=3125, power_cycle=False, out_dir=str(tmp_path))
    assert rc == 1 and "JEDEC ID FF FF FF" in out.getvalue() and "NO-GO" in out.getvalue()


def test_w25q_other_maker_is_reported():
    assert w25q.describe(bytes([0xC8, 0x40, 0x16])) == ("GigaDevice", None, 4 << 20)
    assert w25q.describe(bytes([0xEF, 0x40, 0x18])) == ("Winbond", "W25Q128", 16 << 20)


# ---------------------------------------------------------------- XIAO UART receiver

class ModelReceiver:
    """The XIAO side on the model: its PIO program on pin 7 (pemu.devmodels)."""

    def __init__(self, link, ppm=0.0, baud_scale=1.0):
        self.link, self.ppm, self.scale = link, ppm, baud_scale
        self.made = []

    def __call__(self, baud, total, block):
        rx = devmodels.PioUartRx(xiao_uart.TX_PIN, baud * self.scale, ppm=self.ppm)
        self.link.ser.spi.gpio_devs[:] = [rx]
        self.made.append(rx)
        self.rx, self.total, self.block, self.taken, self.f0 = rx, total, block, 0, 0
        self.hello = ["UARTRX", "HELLO", "125000000", str(8 * baud), str(baud)]
        return self

    def ready(self, k):
        return min(self.block, self.total - k * self.block)

    def result(self, k):
        b = bytes(self.rx.rx[self.taken:])
        self.taken = len(self.rx.rx)
        info = {"got": len(b), "framing": self.rx.framing - self.f0, "stall": 0}
        self.f0 = self.rx.framing
        return b, info

    def finish(self):
        import hashlib
        return {"sha256": hashlib.sha256(bytes(self.rx.rx)).hexdigest()}


def test_xiao_script_pio_program_loads():
    code, labels, opts = devmodels.load_pio_program()
    assert [i.op for i in code] == ["wait", "set", "in_", "jmp", "jmp", "irq", "wait", "jmp",
                                    "push"]
    assert labels == {"start": 0, "bitloop": 2, "good_stop": 8}
    assert code[1].delay == 10 and code[3].delay == 6


def test_xiao_uart_three_rates(link, tmp_path):
    """Small sizes (the model runs at about 100k clocks a second): several
    DMA halves and XIAO blocks at the fast rate, a few bytes at the slow ones."""
    rx = ModelReceiver(link)
    out = io.StringIO()
    res = []
    for baud, n in ((1_562_500, 1300), (230400, 24), (115200, 12)):
        rc = xiao_uart.run(link, out, [], rates=[baud], total=n, seed=5, receiver=rx,
                           out_dir=str(tmp_path / str(baud)), block=512)
        assert rc == 0, out.getvalue()
        res.append(evidence(tmp_path / str(baud))["rates"][0])
    assert [r["baud"] for r in res] == [1_562_500, pytest.approx(231481.48),
                                        pytest.approx(115740.74)]
    for r in res:
        assert r["byte_errors"] == 0 and r["framing_errors"] == 0
        assert r["sha256_sent"] == r["sha256_received"] == r["sha256_xiao"]
    assert "GO 1,562,500 baud: 1,300/1,300 bytes, 0 byte errors" in out.getvalue()


@pytest.mark.parametrize("ppm", [-20000, 20000])
def test_xiao_uart_tolerates_2_percent(link, tmp_path, ppm):
    rc = xiao_uart.run(link, io.StringIO(), [], rates=[1_562_500], total=64, seed=9,
                       receiver=ModelReceiver(link, ppm=ppm), out_dir=str(tmp_path))
    assert rc == 0


def test_xiao_uart_wrong_rate_is_no_go(link, tmp_path):
    out = io.StringIO()
    rc = xiao_uart.run(link, out, [], rates=[1_562_500], total=64, seed=9,
                       receiver=ModelReceiver(link, baud_scale=1.25), out_dir=str(tmp_path))
    assert rc == 1
    r = evidence(tmp_path)["rates"][0]
    assert r["byte_errors"] > 0 or r["framing_errors"] > 0


class ModelHwReceiver(ModelReceiver):
    """--hw forward on the model: the XIAO's PL011 UART0 on pin 12."""

    def __call__(self, baud, total, block):
        rx = devmodels.Pl011Rx(xiao_uart.HW_TX_PIN, baud * self.scale, ppm=self.ppm)
        self.link.ser.spi.gpio_devs[:] = [rx]
        self.rx, self.total, self.block, self.taken = rx, total, block, 0
        self.hello = ["UARTHW", "HELLO", "forward", "0", str(round(baud))]
        return self

    def result(self, k):
        w = self.rx.words[self.taken:]
        self.taken = len(self.rx.words)
        return bytes(x & 0xFF for x in w), {"got": len(w), "framing": sum(x >> 8 & 1 for x in w),
                                            "break": sum(x >> 10 & 1 for x in w)}


class ModelHwSender:
    """--hw reverse on the model: the XIAO's PL011 UART1 driving pin 9 (ui_in[1], JC1)."""

    def __init__(self, link, ppm=0.0):
        self.link, self.ppm = link, ppm

    def __call__(self, baud, total):
        self.tx = devmodels.Pl011Tx(baud, ppm=self.ppm)
        self.baud = baud
        self.link.ser.spi.ui_devs[:] = [(self.tx, xiao_uart.HW_RX_PIN - 8)]
        self.hello = ["UARTHW", "HELLO", "reverse", "1", str(round(baud))]
        self.sent = bytearray()
        return self

    def send(self, k, data):
        self.tx.queue.extend(data)
        self.sent += data
        self.link.sleep(len(data) * 10.2 / self.baud + 2e-5)
        assert not self.tx.busy()

    def finish(self):
        import hashlib
        return {"total": str(len(self.sent)), "sha256": hashlib.sha256(bytes(self.sent)).hexdigest()}


@pytest.mark.parametrize("baud,n", [(1_562_500, 700), (115200, 12)])
def test_xiao_uart_hw_both_directions(link, tmp_path, baud, n):
    """--hw: Chronium pin 12 -> the XIAO's UART0, and the XIAO's UART1 -> pin 9
    (JC1) into uart_rx.pasm and the packet RAM (reverse blocks of 512 here: two fills)."""
    out = io.StringIO()
    old = xiao_uart.REV_BLOCK
    xiao_uart.REV_BLOCK = 512
    try:
        rc = xiao_uart.run(link, out, [], rates=[baud], total=n, seed=3,
                           receiver=ModelHwReceiver(link), out_dir=str(tmp_path), block=512,
                           hw=True, direction="both", sender=ModelHwSender(link))
    finally:
        xiao_uart.REV_BLOCK = old
    assert rc == 0, out.getvalue()
    fwd, rev = evidence(tmp_path)["rates"]
    assert fwd["direction"] == "chip -> XIAO" and fwd["chip_pin"] == 12
    assert rev["direction"] == "sender -> chip" and rev["chip_pin"] == 9
    for r in (fwd, rev):
        assert r["byte_errors"] == 0 and r["bytes_received"] == n
        assert r["sha256_sent"] == r["sha256_received"] == r["sha256_xiao"]
    assert "sender -> chip" in out.getvalue() and "GO: 1 rates" in out.getvalue()


class StrayHwSender(ModelHwSender):
    """ModelHwSender that puts two extra bytes on the wire after block 0's data,
    so they wait in the RX FIFO before block 1 (the 9 Dec stray-byte NO-GO)."""

    def send(self, k, data):
        super().send(k, data)
        if k == 0:
            self.tx.queue.extend(b"\xa5\x5a")
            self.link.sleep(2 * 10.2 / self.baud + 2e-5)


def test_xiao_uart_reverse_logs_stray_byte_values(link, tmp_path):
    """Stray bytes before a block are read out of the FIFO and recorded (values,
    count, block, timing) in run.json and the log; the verdict is unchanged: NO-GO."""
    out = io.StringIO()
    old = xiao_uart.REV_BLOCK
    xiao_uart.REV_BLOCK = 64
    try:
        rc = xiao_uart.run(link, out, [], rates=[1_562_500], total=128, seed=3,
                           out_dir=str(tmp_path), hw=True, direction="reverse",
                           sender=StrayHwSender(link))
    finally:
        xiao_uart.REV_BLOCK = old
    assert rc == 1, out.getvalue()
    (r,) = evidence(tmp_path)["rates"]
    assert r["stray_bytes"] == 2 and r["stray_blocks"] == 1 and not r["go"]
    assert r["byte_errors"] == 0 and r["sha256_sent"] == r["sha256_received"]
    (e,) = r["stray_events"]
    assert e["block"] == 1 and e["count"] == 2 and e["hex"] == "a5 5a"
    assert e["seconds_since_previous_block"] >= 0 and not r["stray_events_truncated"]
    assert "stray before block 1: 2 byte(s) a5 5a" in (tmp_path / "logs" / "log.txt").read_text()


def test_xiao_uart_hw_forward_alone_from_the_command_line(link, tmp_path):
    """`--hw --direction forward` (the only wire at first: D3 -> JB7) never
    starts the reverse sender."""
    def no_sender(baud, total):
        raise AssertionError("reverse started")
    out = io.StringIO()
    rc = xiao_uart.main(["--hw", "--direction", "forward", "--bytes", "300", "--rates", "1562500",
                         "--out", str(tmp_path)], link=link, out=out,
                        receiver=ModelHwReceiver(link), sender=no_sender)
    assert rc == 0, out.getvalue()
    (r,) = evidence(tmp_path)["rates"]
    assert r["direction"] == "chip -> XIAO" and r["chip_pin"] == 12 and r["go"]
    assert "reverse:" not in out.getvalue()


def test_xiao_uart_hw_wrong_rate_is_no_go(link, tmp_path):
    out = io.StringIO()
    rc = xiao_uart.run(link, out, [], rates=[1_562_500], total=64, seed=9,
                       receiver=ModelHwReceiver(link, baud_scale=1.25), out_dir=str(tmp_path),
                       hw=True, direction="forward")
    assert rc == 1
    r = evidence(tmp_path)["rates"][0]
    assert r["byte_errors"] > 0 or r["xiao_errors"]["framing"] > 0


def test_rp2040_baud_matches_chronium():
    """The PL011 divider (pico-sdk) lands on Chronium's three rates to < 0.01 %."""
    for nominal, chip in ((115200, 115740.74), (230400, 231481.48), (1_562_500, 1_562_500.0)):
        assert abs(xiao_uart.rp2040_baud(chip)[2] / chip - 1) < 1e-4
    assert xiao_uart.rp2040_baud(1_562_500) == (5, 0, 1_562_500.0)


def test_xiao_hw_raw_repl_lines():
    class Ser:
        def __init__(self, data):
            self.data, self.sent = bytearray(data), bytearray()
            self.in_waiting = 0

        def write(self, b):
            self.sent += b

        def read(self, n=1):
            out, self.data[:n] = bytes(self.data[:n]), b""
            return out

        def reset_input_buffer(self):
            pass

        def close(self):
            pass
    s = Ser(b"raw REPL; CTRL-B to exit\r\n>OKUARTHW HELLO reverse 1 9600 9600.0\r\n"
            b"UARTHW WAIT 0\r\n\x04\x04>")
    r = xiao_uart.RawRepl("x", "print(1)", ser=s)
    assert next(r).split()[:3] == ["UARTHW", "HELLO", "reverse"]
    assert next(r).strip() == "UARTHW WAIT 0"
    with pytest.raises(StopIteration):
        next(r)
    assert s.sent.startswith(b"\r\x03\x03\r\x01print(1)\x04")


def test_xiao_output_parser():
    lines = iter(["junk from mpremote\n", "UARTRX DATA 3 SGVsbG8=\n", "UARTRX DATA 3 IQ==\n",
                  "UARTRX END 3 got=6 framing=0 stall=0 ms=12\n"])
    b, info = xiao_uart.parse_block(lines, 3)
    assert b == b"Hello!" and info == {"got": 6, "framing": 0, "stall": 0, "ms": 12}
    with pytest.raises(RuntimeError):
        xiao_uart.parse_block(iter(["UARTRX END 4 got=0 framing=0 stall=0 ms=1\n"]), 3)


def test_commands_have_help():
    for mod in (bme280, w25q, xiao_uart):
        with pytest.raises(SystemExit) as e:
            mod.main(["--help"], link=object(), out=io.StringIO())
        assert e.value.code == 0
    assert os.path.exists(xiao_uart.SCRIPT) and os.path.exists(xiao_uart.HW_SCRIPT)
