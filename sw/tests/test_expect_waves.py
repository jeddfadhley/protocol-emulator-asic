"""Expect tests: ASCII waveforms of real firmware on the Python model.

Each test runs a program from sw/programs, draws the pins with
pemu.wave.render and compares the text with sw/tests/expect/<name>.expected.
After a deliberate change, rewrite the files with

    pytest sw/tests/test_expect_waves.py --update

and review the diff. Each test also asserts the timing numerically, from
the rule it cites, so --update cannot quietly accept a wrong waveform.
See docs/expect-tests.md.
"""

import asyncio
import difflib
import os
from pathlib import Path

import pytest

from pemu import can
from pemu.bench import ModelBench
from pemu.host import EngineConfig, ModelHost
from pemu.model import A_PIN_CLR, A_PIN_OE, A_PIN_OUT, A_PIN_SET, Core
from pemu.periph import I2cTarget, SpiSlave
from pemu.periph_ext import CanNode
from pemu.scenarios import (CS, ETH_TD, MISO, MOSI, SCK, SCL, SDA, eth_hello, eth_send,
                            eth_tx_cfg, i2c_cfg, i2c_word, program, spi_cfg)
from pemu.scenarios_ext import CAN_BIT, CAN_DIV, CAN_TXD, can_send, can_setup
from pemu.wave import Probe, VcdProbe, drive, extra, oe, out, pad, render, runs

EXPECT = Path(__file__).parent / "expect"


@pytest.fixture
def expect(request):
    def check(name, text):
        path = EXPECT / f"{name}.expected"
        if request.config.getoption("--update", default=False):
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
            return
        assert path.exists(), f"{path} missing: run with --update to create it"
        want = path.read_text()
        if text != want:
            diff = "".join(difflib.unified_diff(want.splitlines(True), text.splitlines(True),
                                                f"{name}.expected", "now"))
            pytest.fail(f"waveform differs from {path.name} (pytest --update to accept):\n{diff}")
    return check


def bench():
    b = ModelBench()
    return b, b.monitor(Probe(b.core, b))


def run(coro):
    return asyncio.run(coro)


# ----- UART -----

UART_PIN = 12  # uo_out[4]


def test_uart_tx_byte(expect):
    """uart_tx at CLKDIV 1: one bit = 8 ticks = 8 x (CLKDIV + 1) = 16 clocks
    (uart_tx.pasm; docs/isa.md 2.1, a tick every CLKDIV + 1 clocks)."""
    div, byte = 1, 0x4B
    cpb = 8 * (div + 1)

    async def go():
        b, p = bench()
        await b.setup(0, program("uart_tx"), 0, EngineConfig(
            clkdiv=div, out_base=UART_PIN, set_base=UART_PIN, set_count=1, out_right=True, x=7))
        await b.write(A_PIN_SET, 1 << UART_PIN)
        await b.start(1)
        await b.run(4)
        pushed = b.cycles
        await b.push(0, byte)
        await b.run(200)
        return p, pushed

    p, pushed = run(go())
    tx = pad(UART_PIN)
    start = p.edges(tx, pushed)[0]
    bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
    want = [start + i * cpb for i in range(1, 10) if bits[i] != bits[i - 1]]
    assert p.edges(tx, start, start + 10 * cpb + 20) == want
    assert p.values(tx, start, start + 10 * cpb) == [b for b in bits for _ in range(cpb)]

    notes = [(i * cpb + cpb // 2 - 1, t) for i, t in
             enumerate(["S"] + [str(b) for b in bits[1:9]] + ["P"])]
    text = render(p, [("TX", tx)], start - 6, start + 10 * cpb + 6, origin=start, scale=2,
                  notes=notes, title=(
                      f"uart_tx, CLKDIV {div}, byte 0x{byte:02X}, 8N1, LSB first. 1 bit = 8 ticks = {cpb} clocks.\n"
                      f"Clock 0 is the start bit; the byte was pushed at clock {pushed - start}.\n"
                      "bits: S start, data bits LSB first, P stop"))
    expect("uart_tx_byte", text)


# ----- SPI -----

def test_spi_master_mode0(expect):
    """spi_master at CLKDIV 0: SCK period 4 ticks (2 low, 2 high); MOSI
    changes 1 tick before each rise; the device shifts MISO on falls
    (spi_master.pasm)."""
    async def go():
        b, p = bench()
        dev = b.gpio(SpiSlave(SCK, MOSI, MISO, CS, responses=[0xA5]))
        await b.setup(0, program("spi_master"), 0, spi_cfg(clkdiv=0))
        await b.write(A_PIN_SET, 1 << CS)
        await b.write(A_PIN_OE, (1 << SCK) | (1 << MOSI) | (1 << CS))
        await b.start(1)
        await b.write(A_PIN_CLR, 1 << CS)
        pushed = b.cycles
        await b.push(0, 0x9F << 8)
        await b.run(40)
        return p, pushed, dev.received, await b.drain(0, 1)

    p, t0, received, got = run(go())
    assert received == [0x9F] and got == [0xA5]
    rises = [e for e in p.edges(pad(SCK), t0) if p.values(pad(SCK), e, e + 1) == [1]]
    assert len(rises) == 8 and all(b - a == 4 for a, b in zip(rises, rises[1:]))
    sck = runs(p.values(pad(SCK), rises[0], rises[-1] + 2))
    assert sck == [(1, 2), (0, 2)] * 7 + [(1, 2)]
    for e in p.edges(pad(MOSI), t0 + 1):
        assert e + 1 in rises, e

    sig = [("CS_N", pad(CS)), ("SCK", pad(SCK)), ("MOSI", pad(MOSI)), ("MISO", pad(MISO))]
    notes = [(r - t0, str(7 - i)) for i, r in enumerate(rises)]
    text = render(p, sig, t0 - 2, t0 + 38, origin=t0, notes=notes, title=(
        "spi_master, mode 0, CLKDIV 0: SCK period 4 clocks (2 low, 2 high).\n"
        "Clock 0: the host pushes 0x9F00; the device answers 0xA5.\n"
        "bits: bit number at each SCK rise (MSB first)"))
    expect("spi_master_mode0", text)


# ----- I2C -----

def test_i2c_start_address_ack(expect):
    """i2c_master at CLKDIV 0: START held 4 ticks before SCL falls, SCL low 5
    ticks, high 7 (the WAIT sees SCL high 3 clocks after releasing it: one
    clock for the pad, two for the input synchronizer, docs/isa.md 1), so
    one bit is 12 clocks; the target ACKs address 0x50 (i2c_master.pasm)."""
    async def go():
        b, p = bench()
        dev = b.gpio(I2cTarget(SDA, SCL, address=0x50))
        cfg = i2c_cfg()
        cfg.clkdiv = 0
        await b.setup(0, program("i2c_master"), 0, cfg)
        await b.start(1)
        pushed = b.cycles
        await b.push(0, i2c_word(0xA0, start=True))
        await b.run(130)
        return p, pushed, dev.log, await b.drain(0, 1)

    p, t0, log, got = run(go())
    assert log == ["start", ("byte", 0xA0, True)] and got == [0xA0 << 1 | 0]
    scl, sda = pad(SCL), pad(SDA)
    sda_fall = p.edges(sda, t0)[0]
    scl_edges = p.edges(scl, t0)
    assert p.values(scl, sda_fall, sda_fall + 1) == [1]      # SDA falls while SCL is high
    assert scl_edges[0] - sda_fall == 4                     # t_HD;STA
    lows = [b - a for a, b in zip(scl_edges[0::2], scl_edges[1::2])]
    highs = [b - a for a, b in zip(scl_edges[1::2], scl_edges[2::2])]
    assert lows == [5] * 9 and highs == [7] * 9
    rises = scl_edges[1::2]
    target_pull = lambda s: int(not (s.wires >> SDA) & 1 and not (s.oe >> SDA) & 1)
    assert p.values(target_pull, rises[8], rises[8] + 7) == [1] * 7   # the ACK

    sig = [("SCL", scl), ("SDA", sda), ("SDA low (chip)", oe(SDA)), ("SDA low (target)", target_pull)]
    notes = [(sda_fall - t0, "S")] + [(r - t0, t) for r, t in zip(rises, "10100000A")]
    text = render(p, sig, t0, t0 + 125, origin=t0, notes=notes, title=(
        "i2c_master, CLKDIV 0: START, address 0x50 + W (byte 0xA0), ACK from the target.\n"
        "Open drain: a pin is pulled low while its 'low' row is 1. SCL low 5, high 7 clocks.\n"
        "bits: S start, then the bit sampled at each SCL rise, A the ACK slot"))
    expect("i2c_start_address_ack", text)


# ----- CAN -----

def test_can_frame_start_stuffing(expect):
    """can_tx at CLKDIV 1: one bit = 25 ticks = 50 clocks (can_tx.pasm).
    Identifier 0x000 gives runs of dominant bits; after 5 equal bits the
    host-built stream (sw/pemu/can.py) has a recessive stuff bit."""
    async def go():
        b, p = bench()
        rx = CanNode(CAN_BIT, name="rx")
        await can_setup(b, [rx])
        tail = await can_send(b, 0x000, b"")
        return p, rx.frames, tail

    p, frames, tail = run(go())
    assert frames == [(0, b"")] and (tail >> 7) & 1 == 0
    assert CAN_BIT == 25 * (CAN_DIV + 1) == 50
    txd = pad(CAN_TXD)
    sof = p.edges(txd)[0]
    levels = can.stuff(can.frame_fields(0x000))
    nbits = 20
    assert p.values(txd, sof, sof + nbits * CAN_BIT) == [v for v in levels[:nbits] for _ in range(CAN_BIT)]

    # which bits are stuff bits: walk the stream as can.stuff builds it
    kinds, run_, last = [], 0, None
    for v in levels[:nbits]:
        if run_ == 5:
            kinds.append("S")
            run_, last = 1, v
            continue
        run_ = run_ + 1 if v == last else 1
        last = v
        kinds.append(str(v))
    assert kinds.count("S") == 3
    notes = [(k * CAN_BIT + 20, t) for k, t in enumerate(kinds)]
    sig = [("TXD", txd)]
    text = render(p, sig, sof - 2 * CAN_BIT, sof + nbits * CAN_BIT, origin=sof, scale=10,
                  label_every=100, notes=notes, title=(
                      "can_tx, CLKDIV 1 (1 Mbit/s at 50 MHz): 1 bit = 25 ticks = 50 clocks.\n"
                      "Frame start, identifier 0x000: SOF, identifier, RTR, IDE, r0, DLC, all dominant (0).\n"
                      "bits: the level of each bit; S a stuff bit (after 5 equal bits)"))
    expect("can_frame_start", text)


# ----- Ethernet -----

def test_eth_link_pulse(expect):
    """eth_tx: a normal link pulse is 5 ticks = 100 ns at CLKDIV 0 (`nop side 1
    [4]`), every (nlp_div + 1) x (TIMEOUT + 2) + 8 ticks (scenarios.eth_tx_cfg);
    TIMEOUT 20 and nlp_div 0 here give 30 ticks."""
    async def go():
        b, p = bench()
        await b.setup(0, program("eth_tx"), 0, eth_tx_cfg(timeout=20, nlp_div=0))
        await b.start(1)
        t0 = b.cycles
        await b.run(100)
        return p, t0

    p, t0 = run(go())
    e = p.edges(oe(ETH_TD), t0)
    assert [b - a for a, b in zip(e, e[1:])] == [5, 25, 5, 25, 5]
    sig = [("TD+", drive(ETH_TD)), ("TD-", drive(ETH_TD + 1))]
    text = render(p, sig, e[0] - 5, e[0] + 70, origin=e[0], title=(
        "eth_tx, link pulses with TIMEOUT 20, nlp_div 0: 5 clocks (100 ns) every 30 clocks.\n"
        "TD- is TD+ inverted (PINCFG.DIFF); '-' is released (both wires idle)."))
    expect("eth_link_pulse", text)


def test_eth_preamble(expect):
    """eth_tx: each 10BASE-T bit is 5 clocks, each half 2.5 clocks: the
    mid-bit write is `mov pins, x late` (docs/isa.md 1, half-clock timing;
    docs/ethernet.md). Drawn in half clocks."""
    async def go():
        b, p = bench()
        await b.setup(0, program("eth_tx"), 0, eth_tx_cfg())
        await b.start(1)
        await b.run(3)
        await eth_send(b, eth_hello())
        await b.run(200)
        return p

    p = run(go())
    first = p.edges(oe(ETH_TD))[0]
    td = drive(ETH_TD)
    halves = p.values(td, first, first + 40, half=True)   # 8 bits of 1010...
    assert runs(halves, 2) == [(0, 2.5)] + [(1, 5), (0, 5)] * 3 + [(1, 5), (0, 2.5)]
    sig = [("TD+", td), ("TD-", drive(ETH_TD + 1))]
    notes = [(i * 5, t) for i, t in enumerate("10101010")]
    text = render(p, sig, first - 3, first + 40, origin=first, half=True, label_every=5,
                  notes=notes, title=(
                      "eth_tx, start of a frame: the preamble 1010..., LSB first, at 10 Mbit/s (CLKDIV 0).\n"
                      "Manchester: each bit is its inverse, then itself. 1 bit = 5 clocks; every half 2.5.\n"
                      "bits: the bit each 5-clock cell carries"))
    expect("eth_preamble", text)


# ----- Pad release at reset -----

def test_pad_release_at_reset(expect):
    """A GPIO driven high, with a pull-up, through a reset: PIN_OUT and
    PIN_OE clear on the same clock edge, so the wire never goes low (ISA 1:
    PIN_OE resets to 0; the RTL check is test/test.py
    test_a16_reset_drive_to_release). The reset strap (ui_in[7] = 1) sets
    uo_out[6:0] high on the first reset clock."""
    core = Core()
    host = ModelHost(core, ui_in=0x80)
    host.write(A_PIN_OUT, 1)
    host.write(A_PIN_OE, 1)
    p = Probe(core)
    for rst_n in [1, 1, 0, 0, 0, 1, 1, 1]:
        p.sample(core, ui_drive=0x80, rst_n=rst_n)
        if rst_n:
            core.clock(ui_in=0x80)
        else:
            core.reset(strap=1)
    gpio0 = pad(0)
    assert p.values(gpio0, 0, p.clock, half=True) == [1] * 2 * p.clock
    assert p.edges(out(0)) == p.edges(oe(0)) == [3]   # the clock after the first reset edge
    sig = [("rst_n", extra("rst_n")), ("uio_out[0]", out(0)), ("uio_oe[0]", oe(0)),
           ("GPIO0 wire", gpio0), ("uo_out[0]", out(8))]
    text = render(p, sig, 0, p.clock, half=True, label_every=1, title=(
        "Pad release at reset (model). GPIO0 driven high, with a pull-up; ui_in[7] (strap) = 1.\n"
        "uio_out[0] and uio_oe[0] fall on the same edge, so the wire stays high."))
    expect("pad_release_model", text)


def test_pad_release_rtl_vcd(expect):
    """The same case from the RTL: a VCD of test/test.py
    test_a16_reset_drive_to_release. Skipped unless PEMU_WAVE_VCD names
    the file (run in test/: make FST= COCOTB_TEST_FILTER=test_a16_reset_drive_to_release,
    which writes VCD text to test/tb.fst)."""
    path = os.environ.get("PEMU_WAVE_VCD")
    if not path:
        pytest.skip("PEMU_WAVE_VCD not set")
    p = VcdProbe(path, extra_wires=("rst_n", "uio0_pulled_up"))
    rst = p.values(extra("rst_n"), 0, p.clock)
    falls = [c for c in range(1, len(rst)) if rst[c - 1] == 1 and rst[c] == 0]
    assert len(falls) == 1, falls  # the bench's power-on reset starts low; then the test's reset
    t = falls[0]
    gpio0 = extra("uio0_pulled_up")
    end = min(t + 6, p.clock)
    assert p.values(gpio0, t - 3, end, half=True) == [1] * 2 * (end - t + 3)
    sig = [("rst_n", extra("rst_n")), ("uio_out[0]", out(0)), ("uio_oe[0]", oe(0)),
           ("GPIO0 wire", gpio0), ("uo_out[0]", out(8))]
    text = render(p, sig, t - 3, end, origin=t, half=True, label_every=1, title=(
        "Pad release at reset (RTL, Icarus). The cocotb test lowers rst_n 2 ns after a falling edge:\n"
        "clock 0 is that clock. Reset is synchronous, so the pins change at the next rising edge.\n"
        "GPIO0 wire: tb.uio0_pulled_up (uio_out[0] through a buffer enabled by uio_oe[0], tri1)."))
    expect("pad_release_rtl", text)
