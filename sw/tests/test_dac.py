"""The sound card (sw/programs/dac.pasm, sw/pemu/dac.py): the model runs
the program and its pin is the stream, bit for bit; the Basys 3 streaming
plan keeps the ring fed over a simulated UART bridge; the modulator is
as good as claimed."""

import asyncio
import os
import random
import sys

import pytest

from pemu import dac, music
from pemu.bench import ModelBench

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "board"))

import midi2pemu  # noqa: E402

np = pytest.importorskip("numpy")


def _edges_match(log, words, clkdiv):
    """The pin's edges after the start are the stream's bit changes, each
    exactly (clkdiv + 1) clocks per bit from the first."""
    bits = dac.unpack(words).tolist()
    want = [i for i in range(1, len(bits)) if bits[i] != bits[i - 1]]
    if bits[0]:
        want = [0] + want
    got = [t for t, _ in log.edges[1:] if t >= log.t_start]
    assert len(got) == len(want)
    t0 = got[0] - want[0] * (clkdiv + 1)
    assert all(g == t0 + k * (clkdiv + 1) for g, k in zip(got, want))


async def _play(words, clkdiv):
    b = ModelBench()
    log = b.monitor(midi2pemu.EdgeLog(1 << music.SPEAKER_PIN))
    written = await dac.start(b, words, clkdiv)
    log.t_start = b.cycles
    await dac.feed(b, words, written)
    await b.run(16 * (clkdiv + 1) * (dac.RING + 8))
    return log


@pytest.mark.parametrize("clkdiv,n", [(3, 400), (63, 40)])
def test_pin_is_the_stream(clkdiv, n):
    """Random words (every bit pattern), the ring topped up by a host
    that polls DMA0: the pin plays every bit, one per tick, no gaps."""
    random.seed(clkdiv)
    words = [random.getrandbits(16) for _ in range(n)] + dac.silence_words()
    _edges_match(asyncio.run(_play(words, clkdiv)), words, clkdiv)


def test_pin_is_the_song():
    """The real thing, a short excerpt: Smooth Grooves' first 30 ms
    through the modulator, played by the model at CLKDIV 3."""
    perf = dac.performance(os.path.join(midi2pemu.__file__.rsplit("/", 1)[0], "songs",
                                        "smooth-grooves.mid"))
    words = dac.render(perf)[0][:1500] + dac.silence_words()
    _edges_match(asyncio.run(_play(words, 3)), words, 3)


def streaming_port(addr):
    """docs/isa.md: a burst's address increments after every word except at
    an engine's FIFO port (offset 0xF of a block) and RAM_DATA."""
    from pemu.model import A_RAM_DATA
    return addr == A_RAM_DATA or (0x40 <= addr < 0x60 and addr & 0xF == 0xF)


class BridgeSim:
    """The Basys 3's UART bridge, on the model: byte k of the stream lands
    at k * byte_clocks; each SPI word acts when its second byte is in. The
    host stays up to `ahead` bytes in front of the wire and hears each
    read's reply `latency` bytes after it happened."""

    def __init__(self, b, byte_clocks, ahead=800, latency=600):
        self.b, self.bc, self.ahead, self.latency = b, byte_clocks, ahead, latency

    async def run(self, st):
        b = self.b
        queue, replies = [], []
        t0, line = b.cycles, 0
        queue.append((st.start_bytes(), None))
        done = False
        while queue or not done:
            while not done and st.pos - line < self.ahead:
                now = line
                for r in [r for r in replies if r[0] <= now]:
                    replies.remove(r)
                    st.reply(r[1], r[2])
                nxt = st.next()
                if nxt is None:
                    done = True
                else:
                    queue.append(nxt)
            if not queue:
                break
            data, tag = queue.pop(0)
            j = 0
            while j < len(data):                 # one or more 'S' frames
                k = int.from_bytes(data[j + 1:j + 3], "big")
                payload = data[j + 3:j + 3 + k]
                addr, rd = payload[0] & 0x7F, payload[0] & 0x80
                for i in range(1, len(payload), 2):
                    t = t0 + (line + j + 3 + i + 2) * self.bc
                    if t > b.cycles:
                        await b.run(t - b.cycles)
                    if rd:
                        replies.append((line + len(data) + self.latency, tag,
                                        await b.read(addr, pop=False)))
                    else:
                        await b.write(addr, payload[i] << 8 | payload[i + 1])
                    if not streaming_port(addr):
                        addr = (addr + 1) & 0x7F   # the SPI slave's address increment
                j += 3 + k
            line += len(data)


@pytest.mark.parametrize("byte_clocks", [125, 124, 126])
def test_bridge_stream_keeps_the_ring_fed(byte_clocks):
    """Scaled down 4x (CLKDIV 15, 4 Mbaud: the same words per wire byte as
    CLKDIV 63 at 1 Mbaud). The host plans by byte count alone, with replies
    that come back late; the wire is also run 0.8% fast and slow (the
    crystals never agree exactly). Every bit is played in order: no
    underrun, no overrun."""
    random.seed(byte_clocks)
    words = [random.getrandbits(16) for _ in range(2000)] + dac.silence_words()

    async def go():
        b = ModelBench()
        log = b.monitor(midi2pemu.EdgeLog(1 << music.SPEAKER_PIN))
        written = await dac.start(b, words, 15, run=False)
        st = dac.BridgeStream(words, written, clkdiv=15, clk_hz=50e6, baud=4e6)
        log.t_start = b.cycles
        await BridgeSim(b, byte_clocks).run(st)
        await b.run(16 * 16 * (dac.RING + 8))
        return log, st
    log, st = asyncio.run(go())
    t = dac.BridgeStream.TARGET
    assert st.fills and min(f for _, f in st.fills) > 8 and max(f for _, f in st.fills) < t + 56
    _edges_match(log, words, 15)


def test_bridge_padding_writes_nothing_else():
    """Regression (board, 9 Dec 2026): padding was one long write burst to
    0x7F; the address increments, wraps to 0x00 and the burst overwrote the
    instruction memory and the registers with zeros. Every padding frame
    must be a single-word write to the unused register."""
    words = [0x5555] * 5000
    st = dac.BridgeStream(words, 64)
    st.start_bytes()
    st.fix = (st.pos, st.w, 900)                 # a full ring: padding next
    data, tag = st.next()
    assert tag is None and len(data) % 6 == 0 and len(data) >= 6
    for i in range(0, len(data), 6):
        assert data[i:i + 6] == b"S\x00\x03" + bytes([dac.BridgeStream.PAD_ADDR, 0, 0])
    assert dac.reply_len(data) == len(data) // 2


def test_drums_in_the_mix():
    """The band's pattern synthesised under the music: each kind where it
    belongs in the spectrum, hits at the pattern's times, peak LEVEL."""
    import numpy as np
    rate = 48_000
    for kind, (lo, hi) in {dac.KICK: (30, 200), dac.SNARE: (150, 12000), dac.HAT: (5000, 24000)}.items():
        x = dac.drum_sound(kind, rate)
        sp = np.abs(np.fft.rfft(x)) ** 2
        f = np.fft.rfftfreq(len(x), 1 / rate)
        assert sp[(f >= lo) & (f <= hi)].sum() > 0.6 * sp.sum(), kind
    song = {"bpm": 120}
    hits = dac.song_hits(song, 2.0)
    assert [k for _, k in hits[:4]] == [dac.KICK, dac.HAT, dac.SNARE, dac.HAT]
    assert hits[2][0] == 500_000 and all(t < 2e6 for t, _ in hits)
    music = 0.01 * np.sin(np.arange(2 * rate) * 0.05)
    x = dac.with_drums(music * dac.LEVEL / np.max(np.abs(music)), hits, rate)
    assert abs(np.max(np.abs(x)) - dac.LEVEL) < 1e-9
    d = dac.drums(hits, rate, 2 * rate)
    for t_us, _ in hits:                      # every hit starts where the pattern puts it
        k = int(t_us * 1e-6 * rate)
        assert np.abs(d[k + 16:k + 400]).max() > 0.05


def test_wire_budget():
    """CLKDIV 63 needs 97.7% of the Basys 3's 1 Mbaud UART."""
    assert dac.bytes_per_second(63) == 97_656.25
    assert dac.bytes_per_second(63) < 100_000 * dac.BridgeStream.BURST * 2 / (
        dac.BridgeStream.BURST * 2 + 4 + 6 / dac.BridgeStream.READ_EVERY)


def test_modulator_quality():
    """Half a second of three notes: in 20 Hz-10 kHz, the RC-filtered pin
    is within -55 dB of the mix (the whole of Smooth Grooves: 63.8 dB)."""
    perf = [(0.0, 0.5, 60, 100), (0.1, 0.5, 64, 90), (0.2, 0.5, 67, 80)]
    words, x, _ = dac.render(perf)
    assert dac.snr_db(words, x) > 55


class _PinLink:
    """test_board_driver's ModelLink, also recording the speaker pin's edges."""

    def __init__(self):
        from pemu.model import Core
        self.core, self.t, self.level, self.edges = Core(), 0, 0, [(0, 0)]
        self.t_start = 0

    def _clock(self, **kw):
        r = self.core.clock(ui_in=0xFF, uio_in=0xFF, **kw)
        self.t += 1
        lv = self.core.pin_out >> music.SPEAKER_PIN & 1
        if lv != self.level:
            self.level = lv
            self.edges.append((self.t, lv << music.SPEAKER_PIN))
        return r

    def transfer(self, data):
        from pemu.model import is_port
        cmd, payload = data[0], data[1:]
        addr, rd = cmd & 0x7F, cmd & 0x80
        rx = bytearray(1)
        for i in range(0, len(payload), 2):
            if rd:
                w = self._clock(re=True, addr=addr)
                self._clock(rc=True, addr=addr)
                rx += bytes((w >> 8, w & 0xFF))
            else:
                self._clock(we=True, addr=addr, wdata=payload[i] << 8 | payload[i + 1])
            if not is_port(addr, self.core.bank, self.core.n):
                addr = (addr + 1) & 0x7F
        for _ in range(200):           # a slow host between transactions
            self._clock()
        return rx


def test_board_dac_play():
    """The demo board's Pemu.dac_play (MicroPython) streams a file's words:
    the pin plays them all, bit for bit (CLKDIV 15 here, so the model
    needs fewer clocks)."""
    import pemu_board
    random.seed(7)
    words = [random.getrandbits(16) for _ in range(700)]
    data = b"".join(w.to_bytes(2, "big") for w in words)
    link = _PinLink()
    n = pemu_board.Pemu(link).dac_play(data, clkdiv=15)
    assert n >= len(words) + 128      # the board driver keeps a 128-word ring
    assert link.core.ctrl & 1 == 0
    _edges_match(link, words + [0] * (n - len(words)), 15)


def test_cli_dac(monkeypatch):
    """python3 -m pemu.fpga dac: loads dac.pasm and streams the words over
    the bridge protocol (the fake bridge is not timed: this checks the
    plumbing, test_bridge_stream_keeps_the_ring_fed the timing)."""
    import io
    from test_fpga_host import FakeBridge
    from pemu import fpga
    random.seed(3)
    words = [random.getrandbits(16) for _ in range(900)]
    monkeypatch.setattr(dac, "render", lambda perf, clkdiv, clk, hits=None: (words, None, 781250.0))
    ser = FakeBridge(clk_hz=50_000_000)
    out = io.StringIO()
    assert fpga.main(["dac", "--song", "gut-genug"], link=fpga.SerialLink(ser=ser), out=out) == 0
    text = out.getvalue()
    assert "Gut Genug" in text and "97.7% of the link" in text, text
    core = ser.spi.core
    assert core.engines[0].clkdiv == 63 and core.ctrl & 1 == 0
    assert ser.transactions > 900 * 2 // 512


class _PortBridge:
    """FakeBridge as a real port looks to the host: it says how many reply
    bytes are waiting, and (`drop`) loses one reply byte, as a full receive
    queue does on macOS."""

    def __new__(cls, drop=None):
        from test_fpga_host import FakeBridge

        class Port(FakeBridge):
            baudrate = 1_000_000

            def __init__(self):
                super().__init__(clk_hz=50_000_000)
                self.sent, self.drop = 0, drop

            def write(self, data):
                n = len(self.outbuf)
                super().write(data)
                if self.drop is not None and self.sent <= self.drop < self.sent + len(self.outbuf) - n:
                    del self.outbuf[n + self.drop - self.sent]
                    self.drop = None
                self.sent += len(self.outbuf) - n
                return len(data)

            @property
            def in_waiting(self):
                return len(self.outbuf)

            def read(self, n):
                if not self.outbuf:
                    import time
                    time.sleep(0.001)
                return super().read(n)
        return Port()


def _play_port(ser, words, seconds, log=None):
    """play_bridge on `ser` in a thread: -> (finished, result or exception)."""
    import threading
    from pemu import fpga
    res = []

    def go():
        try:
            res.append(dac.play_bridge(fpga.SerialLink(ser=ser), words, 63, log=log))
        except Exception as e:
            res.append(e)
    th = threading.Thread(target=go, daemon=True)
    th.start()
    th.join(seconds)
    return not th.is_alive(), res[0] if res else None


def test_bridge_lost_reply_byte_does_not_hang(monkeypatch):
    """Regression (board, 9 Dec 2026): the v2 run of `pemu.fpga dac` never
    ended. play_bridge read the replies only between writes, and its last
    wait looped for ever on a port that has in_waiting once a reply byte had
    been lost. Now a thread reads the replies, and a lost byte ends the
    stream with ReplyLost (the engine stopped) within STALL_S."""
    monkeypatch.setattr(dac._Replies, "STALL_S", 0.5)
    random.seed(5)
    words = [random.getrandbits(16) for _ in range(1500)]
    done, res = _play_port(_PortBridge(drop=700), words, 20)
    assert done, "play_bridge hung"
    assert isinstance(res, dac.ReplyLost) and res.missing == 1, res


def test_bridge_threaded_replies():
    """A port with in_waiting: the reply thread takes every byte, every DMA0
    read comes back as a fill fix, and the engine is stopped at the end."""
    random.seed(6)
    words = [random.getrandbits(16) for _ in range(1500)]
    ser, log = _PortBridge(), {}
    done, res = _play_port(ser, words, 20, log)
    assert done and isinstance(res, float), res
    assert ser.spi.core.ctrl & 1 == 0
    assert len(log["fills"]) >= 2            # every DMA0 read came back
