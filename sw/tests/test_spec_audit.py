"""pemu.spec_audit: the measuring helpers, the fast protocol audits, and the
fixed / proposed programs (spec limits and sigrok). The full audit (every
protocol at both clocks, minutes of model time) runs in
.github/workflows/spec-audit.yaml."""

import pytest

from pemu import sigrok
from pemu import spec_audit as a


# ----- helpers --------------------------------------------------------------------

def test_runs_and_edges():
    s = [1, 1, 0, 0, 0, 1, 0]
    assert a.runs(s, 0) == [(1, 0, 2), (0, 2, 3), (1, 5, 1), (0, 6, 1)]
    assert a.inner_runs(s, 0) == [(0, 2, 3), (1, 5, 1)]
    assert a.edges(s, 0) == [(2, 0), (5, 1), (6, 0)]


def test_setup_hold():
    # clk (bit 0) rises at 4 and 12; data (bit 1) changes at 2 and 7
    s = []
    for i in range(16):
        clk = 1 if 4 <= i < 8 or i >= 12 else 0
        d = 1 if 2 <= i < 7 else 0
        s.append(clk | d << 1)
    st, hd = a.setup_hold(s, 0, 1)
    assert st == [2, 5] and hd == [3]


def test_row_judgement():
    lim = a.Limit("x", 1.0, 2.0, "us", "UM10204", "t")
    r = a.Row("p", 50e6, "prog", "", lim, [1.5, 1.1, 1.95]).judge()
    assert r.ok and r.worst == 1.95 and abs(r.margin - 0.05) < 1e-12
    r = a.Row("p", 50e6, "prog", "", lim, [0.9]).judge()
    assert r.ok is False and abs(r.margin + 0.1) < 1e-12
    assert a.Row("p", 50e6, "prog", "", lim, []).judge().ok is None


def test_every_limit_cites_a_document():
    for key, p in a.PROTOCOLS.items():
        assert p["spec"] in a.DOCS, key
        for c in p["cases"]:
            for lim in c.limits:
                assert lim.doc in a.DOCS and lim.where, (key, lim.param)
                assert lim.lo is not None or lim.hi is not None, (key, lim.param)
    assert len({k for k in a.PROTOCOLS}) >= 18


def test_known_findings_have_a_severity():
    for v in a.KNOWN:
        assert (v[0], v[4]) in a.SEVERITY, v


def test_div_rules():
    assert a.div_max(50e6, 10, 100e3) == 49
    assert a.div_max(66e6, 10, 400e3) == 16
    assert a.div_rate(50e6, 8, 115200) == 53
    assert a.div_rate(50e6, 25, 1e6) == 1


# ----- fast audits: the model run and the limits ------------------------------------

def audit(proto, clocks=(50e6, 66e6), proposed=False):
    rows = a.run_all([proto], clocks, proposed)
    assert rows
    return rows


def out(rows):
    return {(r.program, r.setting, round(r.clock / 1e6), r.limit.param) for r in rows if r.ok is False}


def test_i2c_audit():
    rows = audit("i2c")
    assert out(rows) == {("i2c_master", "Fast-mode 400 kHz", 66, "tLOW")}
    sm = {r.limit.param: r for r in rows if r.program == "i2c_master" and r.clock == 50e6 and r.setting.startswith("Standard")}
    assert sm["tLOW"].worst == pytest.approx(5.0) and sm["tHD;STA"].worst == pytest.approx(4.0)


def test_ws2812_audit_after_fix():
    """The shipped ws2812 met the earlier WS2812B table but not the V5 one
    (T1L 480 ns). After the fix both are met at 50 MHz; at 66 MHz the V5
    table is met and the earlier one misses by 6 ns (606 > 600 ns)."""
    rows = audit("ws2812", clocks=(50e6, 66e6))
    assert out(rows) == {("ws2812", "earlier WS2812B limits", 66, "T1L")}
    t1l = [r for r in rows if r.program == "ws2812" and r.limit.param == "T1L"
           and r.clock == 50e6 and "V5" in r.setting][0]
    assert t1l.worst == pytest.approx(600.0)


def test_can_and_usb_66mhz_findings():
    assert out(audit("can")) == {("can_tx", "1 Mbit/s", 66, "bit rate error"),
                                 ("can_tx", "500 kbit/s", 66, "bit rate error")}
    rows = a.run_all(["usb"], (50e6, 66e6))
    assert {v for v in out(rows) if v[0] == "usb_ls_tx"} == {("usb_ls_tx", "1.5 Mbit/s", 66, "data rate")}


def test_clocked_buses_within_spec():
    for proto in ("spi", "i2s", "jtag", "swd", "hdlc"):
        assert not out(audit(proto)), proto


def test_added_programs_within_spec():
    """The programs added for the brief (sw/programs/added): SPI modes 1-3
    against the W25Q128JV and the I2C target against UM10204, every
    parameter measured and within its limit."""
    for proto in ("spi_modes", "i2c_target"):
        rows = audit(proto)
        assert not out(rows), proto
        assert all(r.n for r in rows), [(r.program, r.limit.param) for r in rows if not r.n]


def test_i2c_target_audit_can_fail():
    """Negative control: an SDA change 1 clock after SCL falls is caught
    by the 300 ns hold row, and one while SCL is high by the data-validity row."""
    from pemu.spec_audit import OE
    sda, scl = 4, 5
    oe = 1 << OE(sda)
    hi_scl = 1 << scl | 1 << sda
    s = [hi_scl, hi_scl, 1 << sda, 0 | oe, 0 | oe, 1 << scl | oe, 1 << scl | oe, 1 << scl | 1 << sda]
    m = a.i2c_target_measure(s, sda, scl, 50e6)
    assert m["internal SDA hold"] == [20.0]
    assert m["SDA changes while SCL is high"] == [1]


def test_dmx_receiver_negative_control():
    """The receiver check can fail: bits 15% off are not decoded."""
    assert a.dmx_case(50e6, 88, 8, 4.0)[1] == 1
    assert a.dmx_case(50e6, 88, 8, 4.6)[1] == 0


# ----- the fixed ws2812 and the proposed programs pass sigrok ------------------------

def test_ws2812_fixed_sigrok():
    div, s = a.ws2812_trace(50e6, "ws2812")
    s = s + [s[-1]] * 3000          # 60 us low: the decoder reports the last LED at the reset
    r = sigrok.decode("rgb_led_ws281x", s, {"din": a.LED_PIN}, 50e6,
                      {"wireorder": "grb", "textorder": "grb"})
    got = sigrok.texts(r, "rgb")
    data = [0x00, 0xFF, 0x55, 0xAA, 0x0F, 0xF0, 0x01, 0x80, 0x5A]
    assert got == ["#%02x%02x%02x" % tuple(data[i:i + 3]) for i in range(0, 9, 3)], got
    assert not [d for *_, kind, d in r if kind == "ann" and d[0] in ("warning", "error")]


def test_i2c_proposed_within_spec_and_sigrok():
    rows = audit("i2c", proposed=True)
    assert not out(rows), out(rows)
    tr = []
    a.i2c_run(50e6, "Fm", "i2c_master", True, ticks=11, trace=tr)
    r = sigrok.decode("i2c", tr[0], {"scl": 5, "sda": 4}, 50e6)
    got = [t for *_, kind, d in r if kind == "ann" for t in d[1][:1]
           if t.startswith(("Address ", "Data "))]
    assert got[:5] == ["Address write: 50", "Data write: 10", "Data write: 00",
                       "Data write: FF", "Data write: 55"], got
    assert not [d for *_, kind, d in r if kind == "ann" and d[0] in ("warning", "warnings", "error")]


def test_uart_8n2_proposed_within_spec_and_sigrok():
    from pemu.stacked import MB_READ
    rows = audit("modbus", clocks=(50e6,), proposed=True)
    assert not out(rows), out(rows)
    tr = []
    a.modbus_measure(50e6, False, "uart_tx_8n2", True, trace=tr)
    rate = 50e6 / (8 * (a.div_rate(50e6, 8, 19200) + 1))
    r = sigrok.decode("uart", tr[0], {"tx": a.UART_PIN}, 50e6,
                      {"baudrate": rate, "stop_bits": 2.0}, stack=[("modbus", {})])
    assert sigrok.texts(r, "tx-data") == ["%02X" % x for x in MB_READ * 2]
    assert "CRC correct" in sigrok.texts(r, decoder="modbus")
    assert not [d for *_, kind, d in r if kind == "ann" and d[0] in ("tx-warning", "error")]
