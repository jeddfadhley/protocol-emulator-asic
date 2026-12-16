"""python3 -m pemu.fpga band (sw/pemu/band.py play_link): the three-engine
band live over the Basys 3's serial link, on the model behind a fake link
that has the real link's throughput (1 Mbaud, 10 us a byte each way) and a
USB serial adapter's latency (replies held back up to a latency-timer
period, the host oversleeping, now and then a long stall). The pins must play
every planned edge exactly, with no underrun."""

import heapq
import io
import os
import random
import sys

import pytest

from pemu import band, fpga
from pemu.bench import ModelBench
from pemu.model import is_port

sys.path.insert(0, os.path.dirname(__file__))
from test_band import _excerpt, _smooth_grooves  # noqa: E402

pytest.importorskip("mido")

US_PER_BYTE = 10            # 1 Mbaud, 8N1


class TimedBridge:
    """A serial port with the PEMU FPGA image on the other end, in model
    time: one model clock is 1 us (the bridge reports a 1 MHz clock, so the
    band runs at CLKDIV 0 with the same 1 us ticks as on the board).

    - PC -> FPGA: each write() reaches the wire after a USB delay of up to
      `usb_ms`, then the bytes go one every 10 us; an SPI word acts when its
      second byte has landed.
    - FPGA -> PC: one reply byte per payload byte, 10 us each on the wire,
      then held back by the adapter for up to `latency_ms` (the FTDI latency
      timer: 16 ms by default on macOS).
    - sleep(s) oversleeps by up to `jitter_ms`; every `stall_every_s` the
      host stalls for `stall_ms` more (a busy OS)."""

    def __init__(self, latency_ms=16, usb_ms=1, jitter_ms=4, stall_every_s=None, stall_ms=0, seed=1):
        self.b = ModelBench()
        self.log = self.b.monitor(band.PinLog())
        self.rng = random.Random(seed)
        self.lat, self.usb, self.jit = latency_ms * 1000, usb_ms * 1000, jitter_ms * 1000
        self.stall_every = stall_every_s and stall_every_s * 1e6
        self.stall = stall_ms * 1000
        self.next_stall = self.stall_every
        self.now = 0                  # host time, us
        self.line = 0                 # when the PC -> FPGA line is next free
        self.tx = 0                   # when the FPGA -> PC line is next free
        self.seen = 0                 # when the last reply byte became visible to the PC
        self.events = []              # (time, seq, kind, data): word actions, in line order
        self.seq = 0
        self.inbuf = bytearray()
        self.out = []                 # [visible time, byte]
        self.bytes_out = 0

    # --- the model, run up to a time, applying what has landed ---

    def _advance(self, t):
        b = self.b
        while self.events and self.events[0][0] <= t:
            et, _, kind, data = heapq.heappop(self.events)
            while b.cycles < et:
                b._cycle()
            if kind == "w":
                addr, value = data
                b._cycle(we=True, addr=addr, wdata=value)
                self._reply(2)
            elif kind == "r":
                b._cycle(pre=True, addr=data)
                v = b._cycle(re=True, addr=data)
                b._cycle(rc=True, addr=data)
                self._reply(2, v)
            elif kind == "raw":                 # 'S' header bytes, 'I', 'C', 'R'
                if data == b"R":
                    b.core.reset()
                self._reply(len(data), data=data)
        while b.cycles < t:
            b._cycle()

    def _reply(self, n, value=None, data=None):
        bs = data if data is not None else (value.to_bytes(2, "big") if value is not None else bytes(n))
        for x in bs:
            self.tx = max(self.tx, self.b.cycles) + US_PER_BYTE
            self.seen = max(self.seen, self.tx + self.rng.randrange(self.lat + 1))
            self.out.append([self.seen, x])

    def _land(self, n):
        """Times at which the next n bytes on the PC -> FPGA line land."""
        start = max(self.line, self.now + self.rng.randrange(self.usb + 1))
        self.line = start + n * US_PER_BYTE
        return [start + (i + 1) * US_PER_BYTE for i in range(n)]

    def _at(self, t, kind, data):
        self.seq += 1
        heapq.heappush(self.events, (t, self.seq, kind, data))

    # --- the serial port ---

    def write(self, data):
        self.bytes_out += len(data)
        self.inbuf += data
        buf = self.inbuf
        while buf:
            c = buf[0]
            if c in b"ICR":
                t = self._land(1)[0]
                del buf[0]
                self._at(t, "raw", {ord("I"): b"PEMU", ord("C"): (1_000_000).to_bytes(4, "big"),
                                    ord("R"): b"R"}[c])
            elif c == ord("S"):
                if len(buf) < 3 or len(buf) < 3 + (buf[1] << 8 | buf[2]):
                    break
                n = buf[1] << 8 | buf[2]
                payload = bytes(buf[3:3 + n])
                del buf[:3 + n]
                times = self._land(3 + n)
                self._at(times[2], "raw", bytes(1))           # the command byte's reply
                addr, rd = payload[0] & 0x7F, payload[0] & 0x80
                for i in range(1, n - 1, 2):
                    t = times[3 + i + 1]
                    if rd:
                        self._at(t, "r", addr)
                    else:
                        self._at(t, "w", (addr, payload[i] << 8 | payload[i + 1]))
                    if not is_port(addr, self.b.core.bank, self.b.core.n):
                        addr = (addr + 1) & 0x7F
            else:
                del buf[0]
        return len(data)

    def read(self, n):
        got = bytearray()
        while len(got) < n:
            if not self.out:
                if not self.events:
                    break                   # nothing more will come: a timeout
                self._advance(self.events[0][0])
                continue
            t, x = self.out.pop(0)
            self.now = max(self.now, t)
            got.append(x)
        self._advance(self.now)
        return bytes(got)

    def sleep(self, seconds):
        self.now += round(seconds * 1e6) + self.rng.randrange(self.jit + 1)
        if self.stall_every and self.now >= self.next_stall:
            self.now += self.stall
            self.next_stall += self.stall_every
        self._advance(self.now)

    def clock(self):
        return self.now / 1e6

    def reset_input_buffer(self):
        self._advance(self.now)
        self.out = [o for o in self.out if o[0] > self.now]

    def close(self):
        pass


def _check_pins(plan, log, t0, end):
    for name, pins in (("chord", band.CHORD_PINS), ("line", band.LINE_PINS)):
        want, last = [], 0
        for t, m in plan[name][1]:
            if m != last:
                want.append((t, m))
                last = m
        n = sum(1 for t, _ in want if t < end - 50_000)
        got = band.group_edges(log, pins, t0)[:n]
        assert n > 1000 and [m for _, m in got] == [m for _, m in want[:n]], name
        assert len({g - w for (g, _), (w, _) in zip(got, want[:n])}) == 1, name   # one constant offset


@pytest.mark.parametrize("latency_ms,jitter_ms,stall_ms", [(1, 2, 0), (16, 10, 80)])
def test_band_over_a_slow_link(latency_ms, jitter_ms, stall_ms):
    """Smooth Grooves' busiest 2 s (16.5 to 18.5 s) over the fake link:
    first a well-tuned adapter (1 ms latency timer), then a bad day (16 ms
    latency timer, the host up to 10 ms late, and an 80 ms stall every
    0.5 s). Every pin change of the chord and the bass/melody plays exactly,
    no ring ever ran out, and the link carried the words."""
    plan = _excerpt(_smooth_grooves(), 16_500_000, 18_500_000)
    plan["end_us"] = 2_000_000
    ser = TimedBridge(latency_ms=latency_ms, jitter_ms=jitter_ms,
                      stall_every_s=0.5 if stall_ms else None, stall_ms=stall_ms)
    link = fpga.SerialLink(ser=ser)
    st = band.play_link(link, plan, clkdiv=0, poll_s=0.01)
    assert st["underruns"] == 0 and not st["interrupted"]
    assert min(st["min_words_left"]) > 100
    if stall_ms:
        assert st["longest_gap_us"] > stall_ms * 1000         # the stall really happened
    # the engines started at the CTRL write; the pins follow the plan from there
    log = ser.log
    quiet = next(i for i, (_, w) in enumerate(log.edges) if i and not w & 0x3FF)   # after the pull-ups
    t0 = next(t for t, w in log.edges[quiet:] if w & 0xFF) - min(
        t for name in ("chord", "line") for t, m in plan[name][1] if m)
    _check_pins(plan, log, t0, 2_000_000)
    # all pins low at the end
    assert log.edges[-1][1] == 0
    kicks = [t for t, w in log.edges if w >> band.KICK_PIN & 1]
    assert kicks                                               # the drums played


def test_band_fits_the_link():
    """Smooth Grooves needs about 7.7 kB a second, 11.5 kB at its busiest
    50 ms: 11.5% of the 1 Mbaud link. The PC must come back within 168 ms."""
    b = band.link_budget(_smooth_grooves())
    assert b["peak_share"] < 0.15 and 7_000 < b["avg"] < 8_000
    assert b["deadline_us"] > 150_000


def test_cli_band_ctrl_c_stops_with_pins_low(monkeypatch):
    """python3 -m pemu.fpga band: prints the wiring and the budget, plays,
    and Ctrl-C leaves every band pin low."""
    plan = _excerpt(_smooth_grooves(), 16_500_000, 17_000_000)
    plan["end_us"] = 500_000
    monkeypatch.setattr(fpga, "band_plan", lambda song: (plan, "Smooth Grooves"))
    ser = TimedBridge(latency_ms=1, jitter_ms=1)
    calls = {"n": 0}
    real_sleep = ser.sleep

    def sleep(s):
        calls["n"] += 1
        if calls["n"] == 20:                     # 0.2 s in: the owner presses Ctrl-C
            raise KeyboardInterrupt
        real_sleep(s)
    ser.sleep = sleep
    out = io.StringIO()
    assert fpga.main(["band"], link=fpga.SerialLink(ser=ser), out=out) == 0
    text = out.getvalue()
    assert "JA10" in text and "JB2" in text and "stopped" in text, text
    ser._advance(ser.now + 10_000)
    pins = ser.b.core.pin_out & 0x3FF
    assert pins == 0 and ser.b.core.pin_oe & 0xFF == 0xFF
    assert any(w & 0x3FF for _, w in ser.log.edges)          # it did play before the stop
