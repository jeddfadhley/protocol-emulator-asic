"""The new instruments on the Basys 3 (pemu.fpga xray / bert / wire /
demo-all), run end to end through SerialLink and the bridge's byte protocol
on the Python model (FakeBridge from test_fpga_host). The fake bridge also
runs the model while the host sleeps, so waits take chip time as they do on
the board."""

import asyncio
import io

import pytest

from pemu import fpga, instruments
from pemu.more import bert
from test_fpga_host import FakeBridge


@pytest.fixture
def link():
    return fpga.SerialLink(ser=FakeBridge())


def run(argv, link):
    out = io.StringIO()
    rc = fpga.main(argv, link=link, out=out)
    return rc, out.getvalue()


# ----- xray -----

def test_xray_self(link):
    rc, out = run(["xray", "self", "--quick"], link)
    assert rc == 0, out
    assert "0 shots differ from the prediction" in out, out


def test_xray_calibrate_with_a_wire(link):
    """A plain wire from JB1 (pin 8) to JC1 (ui_in[1]): the path delay."""
    from pemu.more.xray_devices import Wire
    link.ser.spi.ui_devs.append((Wire(), 1))
    rc, out = run(["xray", "calibrate"], link)
    assert rc == 0 and "path delay:" in out, out


def test_xray_uart_device(link):
    """A simulated UART that echoes (8x oversampling, one sample on tick 4),
    on JB1 -> JC1: the X-ray finds its sampling, through the serial link."""
    from pemu.more.xray_devices import UartEcho
    link.ser.spi.ui_devs.append((UartEcho(50e6 / 230400, n=8, taps=(4,)), 1))
    rc, out = run(["xray", "--offset", "8", "uart", "--baud", "230400", "--shots", "4"], link)
    assert rc == 0 and "8 ticks per bit" in out and "single sample, on tick 4" in out, out


def test_xray_help_passes_through(link, capsys):
    with pytest.raises(SystemExit):
        run(["xray", "--help"], link)
    assert "calibrate" in capsys.readouterr().out


# ----- bert -----

def test_bert_loopback(link):
    rc, out = run(["bert", "--bits", "3000", "--clkdiv", "0"], link)
    assert rc == 0 and "BERT PASSED" in out, out
    assert "on-chip loopback" in out and "95 % upper bound" in out, out


def test_bert_prbs15(link):
    rc, out = run(["bert", "--bits", "2000", "--clkdiv", "1", "--prbs", "15"], link)
    assert rc == 0 and "PRBS-15" in out, out


def test_bert_external_wire_finds_the_flipped_bits(link):
    """--external: a wire from JB1 to JC1 that flips three bits."""
    flips = [40, 300, 1100]
    link.ser.spi.ui_devs.append((bert.Wire(bert.TX_PIN, bert.bit_clocks(1), delay=3,
                                           flips=flips), 1))
    rc, out = run(["bert", "--external", "--bits", "1500", "--clkdiv", "1"], link)
    assert rc == 1 and "BERT FAILED" in out, out
    assert "errors            3" in out and "40, 300, 1,100" in out, out
    assert "JB1" in out and "JC1" in out


def test_bert_external_nothing_connected(link):
    """--external with no wire: nothing arrives, and the result says so."""
    rc, out = run(["bert", "--external", "--bits", "1500", "--clkdiv", "0"], link)
    assert rc == 1 and "Nothing arrived on Pmod JC1" in out, out


def test_bert_over_a_link_slower_than_a_time_period():
    """Every SPI transaction costs 70,000 clocks, more than a whole TIME
    period (65,536 ticks at CLKDIV 0): TIME wraps between any two reads.
    The host clock counts the wraps, so the bit count is still right."""
    link = fpga.SerialLink(ser=FakeBridge(latency=70_000))
    b = instruments.board_bench(link)
    r = asyncio.run(instruments.bert_run(b, 2000, clkdiv=0, clock=link.clock))
    spi = link.ser.spi
    assert r.errors == [] and r.events == [] and r.lost_after is None
    # the checker ran from its start to the stop write: about all the time
    # since then, far more than one TIME period
    assert r.nbits * 11 > 4 * 65536, r.nbits
    assert r.nbits * 11 <= spi.cycles, (r.nbits, spi.cycles)


def test_ber_upper_bound():
    assert instruments.ber_upper(0, 1_000_000) == pytest.approx(3.0e-6, rel=0.01)
    # Clopper-Pearson: 1 error in 1000 bits -> 0.00474; 10 in 10^6 -> 1.70e-5
    assert instruments.ber_upper(1, 1000) == pytest.approx(0.00474, rel=0.01)
    assert instruments.ber_upper(10, 1_000_000) == pytest.approx(1.70e-5, rel=0.01)
    assert instruments.ber_upper(0, 0) == 1.0


# ----- wire -----

def test_wire_demo_uart(link, tmp_path):
    vcd = tmp_path / "demo.vcd"
    rc, out = run(["wire", "--demo", "uart", "--vcd", str(vcd)], link)
    assert rc == 0 and "wire demo PASSED" in out, out
    assert "Protocol: UART" in out and "std_baud: 115200" in out, out
    assert "decoder: uart_rx" in out, out
    from pemu.autodetect import from_vcd
    sig, _ = from_vcd(vcd.read_text())
    assert len(sig["ui_in[1]"][1]) == 127


def test_wire_demo_prbs(link):
    rc, out = run(["wire", "--demo", "prbs"], link)
    assert rc == 0 and "Protocol: PRBS-7" in out and "live: [0]" in out, out


class TextSource:
    """A device sending text forever at 57,600 baud 8N1, resting 15 bits
    between bytes."""

    def __init__(self, text, baud=57600, idle=15):
        self.bit, self.t = round(50e6 / baud), 0
        self.bits = []
        for c in text:
            self.bits += [0] + [(c >> k) & 1 for k in range(8)] + [1] * (1 + idle)

    def step(self, wires):
        v = self.bits[(self.t // self.bit) % len(self.bits)]
        self.t += 1
        return v


def test_wire_records_a_real_pin(link):
    """No demo: a UART device on JC2 (ui_in[2])."""
    link.ser.spi.ui_devs.append((TextSource(b"Hello, PEMU! "), 2))
    rc, out = run(["wire", "--pin", "JC2", "--seconds", "0.004"], link)
    assert rc == 0, out
    assert "Protocol: UART" in out and "std_baud: 57600" in out, out
    assert "decoder: uart_rx" in out and "live as text: '! Hello, '" in out, out
    assert "PEMU pin 10 = ui_in[2] = Pmod JC2" in out


def test_wire_nothing_connected(link):
    rc, out = run(["wire", "--pin", "jc4", "--seconds", "0.002"], link)
    assert rc == 1 and "No edges recorded" in out and "Pmod JC4" in out, out


def test_wire_demo_name_checked(link):
    with pytest.raises(SystemExit):
        run(["wire", "--demo", "morse"], link)


# ----- the first hour -----

def test_demo_all(link):
    rc, out = run(["demo-all", "--bits", "3000", "--clkdiv", "0"], link)
    lines = out.splitlines()
    assert rc == 0 and lines[-1].startswith("ALL 7 PASSED"), out
    assert sum(ln.startswith("  PASS") for ln in lines) == 7, out
    assert len(lines) <= 24                   # one screen


def test_demo_all_reports_a_failure(monkeypatch):
    """A check that fails (here: the BERT step raises): that line says
    FAIL with its output, the others still run, and the summary names it."""
    link = fpga.SerialLink(ser=FakeBridge())
    steps = fpga.demo_all_steps(3000, 0)
    assert steps[0][0] == "chip ID" and len(steps) == 7
    calls = []

    def broken_bert(args, out):
        calls.append(args)
        raise RuntimeError("simulated failure")
    monkeypatch.setattr(fpga, "cmd_bert", broken_bert)
    rc, out = run(["demo-all", "--bits", "3000", "--clkdiv", "0"], link)
    assert rc == 1 and len(calls) == 1, out
    assert "FAIL  BERT, on-chip loopback" in out and "1 of 7 FAILED" in out, out
    assert "simulated failure" in out and "PASS  What is this wire?" in out, out


def test_bert_link_slow_poller_needs_the_clock():
    """Without the host clock (plain bert.Poller), the same slow link loses
    whole TIME periods: the reason ClockPoller exists."""
    link = fpga.SerialLink(ser=FakeBridge(latency=70_000))
    b = instruments.board_bench(link)
    r = asyncio.run(bert.run_bert(b, 2032 * 11, poll_bits=2000))
    assert r.nbits * 11 < 65536, r.nbits


def test_uart_count_program_sends_consecutive_bytes():
    """The demo generator itself (on the model bench, read on its pin)."""
    from pemu.bench import ModelBench
    from pemu.more.bert import PinSampler
    b = ModelBench()
    mon = b.monitor(PinSampler(instruments.DEMO_PIN))
    asyncio.run(instruments.start_demo(b, "uart"))
    asyncio.run(b.run(432 * 22 * 5))
    lv = mon.levels
    bit = 432
    t = lv.index(0)                     # first start bit
    got = []
    for _ in range(4):
        mid = t + bit // 2
        got.append(sum(lv[mid + (k + 1) * bit] << k for k in range(8)))
        assert all(lv[mid + k * bit] == 1 for k in range(9, 21)), "stop + 12 idle bits"
        t = lv.index(0, mid + 9 * bit)
    assert bytes(got) == b"ABCD"
