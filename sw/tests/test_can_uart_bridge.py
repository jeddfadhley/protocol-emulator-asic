"""CAN -> UART through the packet RAM (pemu/can_bridge.py), on the Python
model: Chronium acknowledges every good CAN data frame (standard or
extended) as a real node, forwards it as a UART record with no host action
after setup, and every latency is inside the predicted window.
docs/can-uart-bridge.md describes the bridge."""

import asyncio
import random

import pytest

from pemu import can_bridge as C
from pemu.bench import ModelBench

# The unmodified STM32_CAN example "Write" (pazi88/STM32_CAN @ 3fe2247): five
# frames per loop at 500 kbit/s, two of them extended, DLC 8, a counter.
# buf[2] of the second frame keeps 0x11 from the first (the example does not
# set it).


def blue_pill_write(counter):
    c = counter & 0xFF
    return [C.Frame(0x1A5, bytes([0x03, 0x41, 0x11, c, 0, 0, 0, 0])),
            C.Frame(0x1AC32CF5, bytes([0x03, 0x41, 0x11, 0x21, 0, c, 0, 0xFF]), ext=True),
            C.Frame(0xA63, bytes([0x63, 0x49, 0x11, 0x22, 0, 0, c, 0]), ext=True),
            C.Frame(0x23, bytes([0x03, 0x41, 0x11, 0x33, 0, 0, 0, c])),
            C.Frame(0x55, bytes([0x03, 0x44, 0x31, 0x53, 0, c, 0, 0]))]


def run(frames, rate=500_000, **kw):
    b = ModelBench()
    src, uart, txd = asyncio.run(C.run(b, frames, rate, **kw))
    return src, uart, txd, C.check(src, uart, txd, frames, rate=rate)


def test_blue_pill_write_example():
    """Monday's peer: the Write example's frames, back to back, three loops,
    sent by a controller that samples at 88.9 % (bxCAN at 36 MHz, 500 kbit/s:
    prescaler 4, BS1 15, BS2 2, the library's table). Every frame, the two
    extended ones included, is acknowledged and forwarded; every latency is
    inside the window; the UART is never behind at 500 kbit/s."""
    frames = [f for c in (0x00, 0x7F, 0xFF) for f in blue_pill_write(c)]
    src, uart, txd, lat = run(frames, sp=16 / 18, ppm=300)
    assert len(lat) == 15 and not any(busy for _, busy in lat)
    lo, hi = C.latency_window(500_000)
    assert {t for t, _ in lat} <= set(range(lo, hi + 1))


@pytest.mark.parametrize("rate", [1_000_000, 500_000, 250_000])
@pytest.mark.parametrize("seed", [1, 2])
def test_random_frames(rate, seed):
    """Random standard and extended frames, DLC 0-8, stuff-heavy data half
    the time, random gaps (2 in 3 back to back), a clock error of up to
    +-0.15 %, a random ring base."""
    rng = random.Random(f"{rate}-{seed}")
    frames = C.random_frames(rng, 16)
    gaps = [rng.choice([0, 0, rng.randint(1, 30)]) for _ in frames]
    _, _, _, lat = run(frames, rate, gaps=gaps, ppm=rng.uniform(-1500, 1500),
                       sp=rng.choice([0.75, 0.875]), base=rng.randrange(1024),
                       junk=sum(len(f.record()) + 8 for f in frames) + 16)
    assert len(lat) == 16
    if rate <= 250_000:     # at 500 kbit/s an extended 8-byte record can outlast a 0-byte frame
        assert not any(busy for _, busy in lat)


def test_edge_frames():
    """DLC 0, 8, 9 and 15 (9-15 carry 8 bytes), the lowest and highest IDs
    in both formats, and data that stuffs on every fifth bit."""
    frames = [C.Frame(0x000, b""), C.Frame(0x7EF, b"\xff" * 8), C.Frame(0x000, b"\x00" * 8, dlc=9),
              C.Frame(0x555, bytes(range(8)), dlc=15), C.Frame(0, b"", ext=True),
              C.Frame(0x1FFFFFFF, b"\xff" * 8, ext=True), C.Frame(0x0F0F0F0F, b"\x0f\xf0", ext=True, dlc=15 - 13),
              C.Frame(0x12345678, b"\x00" * 8, ext=True, dlc=12), C.Frame(0x7EF, b"\x80")]
    _, _, _, lat = run(frames)
    assert len(lat) == len(frames)


def test_errors_are_reported_and_not_acknowledged():
    """A frame with a bad CRC and a remote frame are not acknowledged (the
    sender sends an error flag); their records end in 0xFE, and the frames
    after them arrive whole."""
    frames = [C.Frame(0x2A5, b"\x01\x02", bad_crc=True), C.Frame(0x123, b"PEMU"),
              C.Frame(0x321, b"", dlc=4, rtr=True), C.Frame(0x1ABCDEF, b"\x55" * 3, ext=True, bad_crc=True),
              C.Frame(0x7EF, b"\xaa" * 8)]
    src, _, _, lat = run(frames)
    assert src.acked == [False, True, False, False, True]
    assert len(lat) == 2


def test_uart_behind_at_1mbit():
    """At 1 Mbit/s a long record (extended, 8 bytes: 17 UART bytes) can
    outlast the next frame (standard, 0 bytes). The transmitter then starts
    the next record TX_TURN ticks after the last one: nothing is lost, and the
    two doorbells keep the order."""
    frames = [C.Frame(0x1000000 + k, b"\xa5" * 8, ext=True) if k % 2 == 0 else C.Frame(k, b"")
              for k in range(10)]
    _, _, _, lat = run(frames, 1_000_000)
    assert sum(busy for _, busy in lat) >= 3


def test_window_values():
    """The window from the program counts (docs/can-uart-bridge.md)."""
    assert C.latency_window(1_000_000) == (89, 92)
    assert C.latency_window(500_000) == (149, 152)
    assert C.latency_window(250_000) == (269, 272)
    assert C.baud() == 1_562_500


def test_random_case_matches_window():
    rate, lat, _ = asyncio.run(C.case_on(ModelBench(), 5, 8))
    assert len(lat) == 8


def test_sigrok_agrees():
    """sigrok's own `can` decoder (on the bus as RXD sees it) and `uart`
    decoder (on the UART pin) agree with the frames sent: every frame
    acknowledged, each with one UART record of the same ID, format, DLC and
    data; and the latencies read from the trace are inside the window."""
    from pemu import sigrok
    rng = random.Random(11)
    frames = C.random_frames(rng, 8) + blue_pill_write(0x42)
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    src, uart, txd = asyncio.run(C.run(b, frames, 500_000))
    C.check(src, uart, txd, frames)
    samples = tr.samples
    rxd = sigrok.Trace.ui(C.RXD - 8)
    first = next(i for i, v in enumerate(samples) if (v >> rxd) & 1 and (v >> C.UART) & 1)
    samples = samples[first:]
    cf, ub, problems = C.sigrok_decode(samples, C.CLOCK, rxd, C.UART, 500_000, C.baud())
    assert not problems, problems[:5]
    res = C.judge(cf, ub, C.CLOCK, want=frames)
    assert res["acked"] == len(frames) and res["mismatches"] == 0 and res["want_ok"], res
    assert res["error_records"] == 0 and res["extra_records"] == 0
    lat = C.capture_latencies(samples, C.CLOCK, C.TXD, ub, 500_000)
    lo, hi = C.latency_window(500_000)
    assert len(lat) == len(frames)
    assert all(lo <= round(s * C.CLOCK) <= hi for s, _ in lat), lat


# ----- the board tool, on the model behind the fake serial bridge -----

class _Probe:
    """A logic analyser on the fake board: D0 = the bus (RXD), D1 = TXD,
    D2 = the UART pin, one sample per clock."""

    def __init__(self, src):
        self.src, self.samples = src, []

    def step(self, wires):
        bus = getattr(self.src, "last_bus", 1)
        self.samples.append(bus | ((wires >> C.TXD) & 1) << 1 | ((wires >> C.UART) & 1) << 2)
        return 0


class _Sender(C.CanSender):
    def step(self, wires):
        self.last_bus = super().step(wires)
        return self.last_bus


def _board(tmp_path, frames, args, lead=150_000):
    import io
    import json

    import test_fpga_host as tfh
    from pemu import can_uart_bridge as T
    from pemu import fpga
    from pemu.sigrok_cli import write_sr
    link = fpga.SerialLink(ser=tfh.FakeBridge())
    src = _Sender(frames, C.CLOCK / 500_000, [0] * len(frames), lead=lead, sp=16 / 18)
    probe = _Probe(src)
    if frames:
        link.ser.spi.ui_devs.append((src, C.RXD - 8))
    link.ser.spi.gpio_devs.append(probe)
    sr = tmp_path / "cap.sr"

    def wait():
        write_sr(str(sr), probe.samples, C.CLOCK, [f"D{k}" for k in range(24)])
    out = io.StringIO()
    code = T.main(args + ["--capture", str(sr), "--out", str(tmp_path / "w")], link=link, out=out,
                  wait=wait)
    with open(tmp_path / "w" / "run.json") as f:
        return code, json.load(f)["result"], out.getvalue(), src


def test_board_tool_write_example(tmp_path):
    """pemu.can_uart_bridge end to end on the model: two loops of the Write
    example; the ring readback, the counter check, and the capture judged
    by sigrok with every latency in the window. The witness re-checks."""
    from pemu import can_uart_bridge as T
    from pemu import witness
    frames = T.write_example(0xFE) + T.write_example(0xFF) + T.write_example(0x00)[:2]
    code, res, text, src = _board(tmp_path, frames, ["--seconds", "0.007"])
    assert code == 0, text
    assert all(src.acked) and len(src.acked) == len(frames)
    assert res["records_good"] == len(frames) and res["missing"] == 0 and res["first_counter"] == 0xFE
    cap = res["capture"]
    assert cap["acked"] == len(frames) and cap["mismatches"] == 0 and cap["outside_window"] == 0
    lo, hi = C.latency_window()
    assert all(lo <= round(s * C.CLOCK) <= hi for s in cap["latencies_s"]), cap["latencies_s"]
    problems, _ = witness.check(str(tmp_path / "w"), decode=False)
    assert not problems, problems


def test_board_tool_no_peer_is_no_go(tmp_path):
    code, res, text, _ = _board(tmp_path, [], ["--seconds", "0.001"])
    assert code == 1 and res["records_good"] == 0


def test_ring_records_after_wrap():
    """The readback parses a ring that has wrapped: the oldest, cut record
    is dropped and the rest come out in order."""
    from pemu import can_uart_bridge as T
    recs = [f.record() for f in T.write_example(1) * 20]
    words = []
    for r in recs:
        words += r[:-1] + [0xFF00 | r[-1]] + [0xFFFF] * 4
    ring = [0] * 1024
    for i, w in enumerate(words):
        ring[i % 1024] = w
    wp = len(words) % 1024
    got = T.ring_records(ring, wp)
    assert got == recs[-len(got):] and len(got) >= 40
