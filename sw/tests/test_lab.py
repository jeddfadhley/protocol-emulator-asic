"""`python3 -m pemu.fpga lab <signal>`: the scope test signals, run against
the reference model behind the fake serial bridge of test_fpga_host.

Each signal runs for a bounded number of frames (--frames) and the pin
waveforms are decoded with sigrok's own decoders (pemu.sigrok), as the
scope's decoders will decode them in the lab.
"""

import collections
import io

import pytest

import test_fpga_host as tfh
from pemu import eth, fpga, lab, sigrok
from pemu.periph import UartSource, resolve

CLK = 50e6


class TracingSpi(tfh.ModelSpi):
    """ModelSpi that also records every pin (bits 0-15 = the wires) each clock."""

    def __init__(self, latency=0):
        super().__init__(latency)
        self.trace, self._same = [], {}

    def clock(self, **bus):
        c = self.core
        wires, _, _ = resolve(c.pin_out, c.pin_oe, 0, 0xFF)
        self.trace.append(self._same.setdefault(wires, wires))
        return super().clock(**bus)


@pytest.fixture
def link(monkeypatch):
    monkeypatch.setattr(tfh, "ModelSpi", TracingSpi)       # also after the bridge's 'R'
    return fpga.SerialLink(ser=tfh.FakeBridge())


def cli(argv, link):
    out = io.StringIO()
    rc = fpga.main(argv, link=link, out=out)
    return rc, out.getvalue()


def trace(link, after=3000):
    spi = link.ser.spi
    spi.idle(after)
    return spi.trace


def edges(tr, pin):
    return [i for i in range(1, len(tr)) if (tr[i] >> pin & 1) != (tr[i - 1] >> pin & 1)]


def no_warnings(r):
    bad = [d for *_, kind, d in r if kind == "ann" and "warning" in d[0]]
    assert not bad, bad


# ---------------------------------------------------------------- the card

def test_lists_signals_without_a_board():
    class NoLink:
        def transfer(self, data):
            raise AssertionError("listing needs no board")
    rc, out = cli(["lab"], NoLink())
    assert rc == 0
    for name in lab.SIGNALS:
        assert name in out


@pytest.mark.parametrize("signal,words", [
    ("uart-random", ["Pmod JB7", "PEMU pin 12", "115,741 baud", "Persistence", "falling",
                     "8.64 us", "20 us/div"]),
    ("uart-text", ["Pmod JB7", "D12", "115200 baud, 8 data bits, no parity, 1 stop bit, idle high",
                   "200 us/div"]),
    ("echo", ["Pmod JC3", "PEMU pin 11", "Pmod JB7", "3.3 V"]),
    ("spi", ["D0 = SCK  on Pmod JA1 (PEMU pin 0", "D1 = MOSI on Pmod JA2", "D3 = CS   on Pmod JA4",
             "CPOL 0, CPHA 0", "1.042 MHz", "10 us/div"]),
    ("i2c", ["D4 = SDA on Pmod JA7", "D5 = SCL on Pmod JA8", "0x50", "NACK", "pull-ups",
             "100 kHz", "100 us/div"]),
    ("eth", ["JXADC2", "JXADC8", "CH1 - CH2", "100 ns", "Persistence"]),
])
def test_card_names_pins_and_settings(signal, words):
    text = "\n".join(lab.describe(signal))
    for w in words:
        assert w in text, (w, text)


def test_impossible_baud_is_refused(link):
    rc, _ = cli(["lab", "uart-random", "--baud", "5000000", "--frames", "1"], link)
    assert rc == 2


# ---------------------------------------------------------------- the signals

def test_uart_random_back_to_back_on_a_fixed_grid(link):
    out = io.StringIO()
    res = lab.run(link, "uart-random", out, baud=781250, frames=300, seed=3)
    assert res["count"] >= 300 and len(res["sent"]) > 128 + 128   # the ring was refilled
    tr = trace(link)
    r = sigrok.decode("uart", tr, {"rx": 12}, CLK, {"baudrate": 781250})
    no_warnings(r)
    got = [int(t, 16) for t in sigrok.texts(r, "rx-data")]
    assert len(got) >= 300
    assert got == res["sent"][:len(got)]
    # The persistence picture: every edge a whole number of bits (64 clocks)
    # after the first, and no gaps: the start bits are exactly 10 bits apart.
    e = edges(tr, 12)[1:]               # [0]: the line set high (idle) before the start
    assert e and all((x - e[0]) % 64 == 0 for x in e)
    starts = [ss for ss, es, name, kind, d in r if kind == "ann" and d[0] == "rx-start"]
    assert set(b - a for a, b in zip(starts, starts[1:])) == {640}


def test_uart_random_at_115200(link):
    rc, out = cli(["lab", "uart-random", "--frames", "4", "--seed", "1"], link)
    assert rc == 0 and "done" in out, out
    tr = trace(link, 10_000)
    r = sigrok.decode("uart", tr, {"rx": 12}, CLK, {"baudrate": 115200})
    no_warnings(r)
    assert len(sigrok.texts(r, "rx-data")) >= 4
    e = edges(tr, 12)[1:]
    assert e and all((x - e[0]) % 432 == 0 for x in e)


def test_uart_text(link):
    out = io.StringIO()
    res = lab.run(link, "uart-text", out, baud=781250, frames=7)
    assert res["sent"] == b"".join(b"PEMU says hello %04d\r\n" % n for n in range(1, 8))
    r = sigrok.decode("uart", trace(link), {"rx": 12}, CLK, {"baudrate": 781250})
    no_warnings(r)
    assert bytes(int(t, 16) for t in sigrok.texts(r, "rx-data")) == res["sent"]


def test_spi(link):
    rc, out = cli(["lab", "spi", "--frames", "3"], link)
    assert rc == 0 and "done: 3 sent" in out, out
    tr = trace(link)
    r = sigrok.decode("spi", tr, {"clk": 0, "mosi": 1, "cs": 3}, CLK, {"cpol": 0, "cpha": 0})
    no_warnings(r)
    assert bytes(int(t, 16) for t in sigrok.texts(r, "mosi-data")) == b"PEMU0001PEMU0002PEMU0003"
    # CS frames each message: three CS-low windows of 64 SCK pulses each
    cs = edges(tr, 3)
    assert len(cs) == 6 and all(tr[i] >> 3 & 1 == 0 for i in cs[::2])
    for lo, hi in zip(cs[::2], cs[1::2]):
        rises = [i for i in edges(tr, 0) if lo < i < hi and tr[i] & 1]
        assert len(rises) == 64
        assert set(b - a for a, b in zip(rises, rises[1:])) == {48}    # 1.042 MHz
    assert all(tr[i] & 1 == 0 for i in cs)                             # mode 0: SCK idles low


def test_i2c_nacks_without_a_device(link):
    rc, out = cli(["lab", "i2c", "--frames", "2"], link)
    assert rc == 0 and "NACK" in out, out
    tr = trace(link)
    r = sigrok.decode("i2c", tr, {"scl": 5, "sda": 4}, CLK)
    no_warnings(r)
    names = {"start", "stop", "ack", "nack", "address-write", "data-write"}
    got = [d[1][0] for *_, kind, d in r if kind == "ann" and d[0] in names]
    one = lambda n: (["Start", "Address write: 50", "Write", "NACK"]
                     + [x for b in b"PEMU" + bytes([n]) for x in ("Data write: %02X" % b, "NACK")]
                     + ["Stop"])
    assert got == one(1) + one(2), got
    periods = collections.Counter(b - a for a, b in zip(*(lambda e: (e, e[1:]))(
        [i for i in edges(tr, 5) if tr[i] >> 5 & 1])))
    assert periods.most_common(1)[0][0] == 500                         # 100 kHz SCL


def test_i2c_other_address(link):
    rc, out = cli(["lab", "i2c", "--frames", "1", "--address", "0x3c", "--khz", "400"], link)
    assert rc == 0, out
    r = sigrok.decode("i2c", trace(link), {"scl": 5, "sda": 4}, CLK)
    assert "Address write: 3C" in sigrok.texts(r, "address-write")


def test_eth_frames(link):
    out = io.StringIO()
    res = lab.run(link, "eth", out, frames=4)
    mon = link.ser.spi.eth
    assert not mon.errors, mon.errors
    assert mon.frames == [eth.with_fcs(f) for f in res["sent"]]
    assert eth.parse_udp(mon.frames[3][:-4])[-1] == b"PEMU eye diagram 000004"
    gaps = [b - a for a, b in zip(mon.frame_times, mon.frame_times[1:])]
    assert min(gaps) * 20e-9 > 9.6e-6 + 70e-6        # inter-frame gap after a ~70 us frame


def test_echo(link):
    class Laptop(UartSource):            # types once PEMU is listening
        t = 0

        def step(self, wires):
            self.t += 1
            if self.t == 40_000:
                self.queue += list(b"Hi PEMU!")
            return super().step(wires)
    link.ser.spi.midi = Laptop(64)       # ui_in[3] = Pmod JC3, 781,250 baud
    rc, out = cli(["lab", "echo", "--baud", "781250", "--frames", "8"], link)
    assert rc == 0 and "Hi PEMU!" in out, out
    link.ser.spi.idle(2000)
    assert tfh.decode_uart(link.ser.spi.tx_trace, 64) == b"Hi PEMU!"


def test_ctrl_c_stops_cleanly(link):
    class Interrupt(fpga.SerialLink):
        calls = 0

        def transfer(self, data):
            Interrupt.calls += 1
            if Interrupt.calls > 400:
                raise KeyboardInterrupt
            return super().transfer(data)
    link.__class__ = Interrupt
    out = io.StringIO()
    assert lab.run(link, "spi", out) is None
    assert "Ctrl-C to stop" in out.getvalue() and "stopped" in out.getvalue()
