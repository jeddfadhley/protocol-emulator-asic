"""Round 6: the blind attempts on the board (stranger/ROUND6-BOARD.md).

    python3 sw/board/round6.py list                     # the attempt set and its refs
    python3 sw/board/round6.py dry [NAME ...] [-j 4]    # model + simulated capture, no hardware
    python3 sw/board/round6.py plan                     # classes, rates, wiring groups -> plan.json
    python3 sw/board/round6.py rig                      # board: link throughput + wiring check
    python3 sw/board/round6.py run [--group G] [NAME ...]   # board: the pre-registered run

Every attempt is stranger/<NAME>/attempt.py, unchanged (checked against its
source commit before it runs), seeded exactly as its round's judge seeded it
(judge.beacon_for). Its scenario() runs against BoardBench: every host
access goes to pemu_board.Pemu over pemu.fpga.SerialLink, the Basys 3's
UART-to-SPI bridge (1,000,000 Bd over the board's FTDI chip). In the dry run
the same BoardBench, Pemu and SerialLink talk to ModelSerial, a stand-in
for the serial port that runs the reference model behind the bridge's byte
protocol (I, R, C, S) with the wire's timing. So the dry run exercises the
same host code path as the board, end to end.

Capture: the XIAO RP2040 running sigrok-pico (raspberrypi-pico driver)
samples GP0..GP3 = sigrok channels D2..D5. The runner starts sigrok-cli
untriggered with a fixed sample count; the driver logs "Entering fixed
sample mode" just before it starts the device, and the runner starts the
scenario when it sees that line. Two capture kinds (ROUND6-BOARD.md):
  burst   400,000 samples at 10-120 MHz, held in the XIAO's RAM;
  stream  more samples at <= 5 MHz, streamed with run-length encoding.
The raw capture is converted to the judge's trace: channels D2..D5 go to
the Chronium pins they are wired to, the trace is cut to 20 ms before the
first edge and 20 ms after the last, and the decoder gets the capture rate
x SAMPLERATE / 50 MHz (the attempt's own clock declaration, as the rounds).
The verdict is judge.py's rule, unchanged. The dry run makes the raw
capture from the model's pins by sampling them as the XIAO would.

Each attempt gets a witness folder (sw/pemu/witness.py format: raw capture,
judged capture, decode, logs, SHA256SUMS) that tools/check_witness.py
re-checks, and an entry in <out>/manifest.json for
`python -m pemu.sigrok_cli compare` (the sigrok-cli 0.7.2 judge on GitHub).
"""
import argparse
import asyncio
import hashlib
import importlib.util
import itertools
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import traceback
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
STRANGER = os.path.join(ROOT, "stranger")
R6 = os.path.join(STRANGER, "round6")
sys.path.insert(0, STRANGER)
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, HERE)
import judge as J                                         # noqa: E402  the rounds' judge
import pemu_board                                         # noqa: E402
from pemu import sigrok, sigrok_cli, witness              # noqa: E402
from pemu.bench import ModelBench                         # noqa: E402
from pemu.fpga import BAUD, LinkError, SerialLink        # noqa: E402
from pemu.hostapi import HostApi                          # noqa: E402
from pemu.model import A_PIN_OE, A_PIN_OUT, A_RAM_ADDR, A_RAM_DATA, Core  # noqa: E402

# ---------------------------------------------------------------- fixed in ROUND6-BOARD.md
CLOCK = 50e6                       # Chronium's clock on the Basys 3 (bridge 'C' must say so)
XIAO_GP = (0, 1, 2, 3)             # XIAO GPIOs wired, = sigrok-pico channels D2..D5
SIGROK_CH = ("D2", "D3", "D4", "D5")
XIAO_LABEL = {0: "D6", 1: "D7", 2: "D8", 3: "D10"}      # silkscreen of GP0..GP3 on the XIAO
PMOD = {0: "JA1", 1: "JA2", 2: "JA3", 3: "JA4", 4: "JA7", 5: "JA8", 6: "JA9", 7: "JA10",
        8: "JB1", 9: "JB2", 10: "JB3", 11: "JB4", 12: "JB7", 13: "JB8", 14: "JB9"}
BURST_RATES = (120e6, 100e6, 60e6, 40e6, 30e6, 20e6, 15e6, 10e6)   # sigrok-pico rate list
BURST_SAMPLES = 400_000            # fits the RP2040 build's 220,000-byte buffer at 4 channels
STREAM_RATES = (5e6, 2e6, 1e6, 500e3, 200e3, 100e3)  # 5 MHz streamed on this XIAO, 9 Dec
STREAM_MAX_SAMPLES = 50_000_000    # judged trace length cap (after the cut)
USB_BYTES_S = 400_000              # sigrok-pico USER_GUIDE: USB 400-800 KB/s; low end
HALF = 219_968                     # samples per half buffer at 4 channels (pico_sdk_sigrok.c)
USB_MARGIN = 0.5                   # a half may use at most half of its fill time's USB budget
PULSE_SAMPLES = 4                  # the shortest pulse must span >= 4 samples (2x Nyquist)
BURST_MARGIN = 1.5                 # window >= 1.5 x predicted span + SYNC_SLACK_S
SYNC_SLACK_S = 0.005
START_DELAY_S = 0.003              # board: scenario starts 3 ms after the driver's start line
CUT_S = 0.020                      # judged trace: 20 ms before the first edge, after the last
SAMPLE_JITTER_S = 4e-9             # dry run: +-4 ns per sample (fractional PIO divider)
UART_BYTE_CLOCKS = int(10 * CLOCK / BAUD)    # 500: one 8N1 byte at 1,000,000 Bd
READ_LATENCY_S = 0.001             # dry run: USB round trip of a read (rig measures the real one)
RETRIES = 2                        # harness faults only: at most 2 reruns (3 tries)
DRY_CLOCK_CAP = 400_000_000        # dry run: a scenario longer than 8 s of chip time is stopped
SPI_LIMIT_BYTES_S = 490_196        # RTL-SPI-ALL-RESULTS.md: data bytes/s through SPI at clk/8

LIST = os.path.join(R6, "attempts.txt")


def attempts():
    """[(round, name, ref)] from stranger/round6/attempts.txt."""
    out = []
    for ln in open(LIST):
        ln = ln.split("#")[0].split()
        if ln:
            out.append(tuple(ln[:3]))
    return out


def ref_of(name):
    for rnd, n, ref in attempts():
        if n == name:
            return rnd, ref
    raise SystemExit(f"{name}: not in {LIST}")


def unchanged(name):
    """stranger/<name>/ byte-identical to its source commit?"""
    _, ref = ref_of(name)
    r = subprocess.run(["git", "diff", "--quiet", ref, "--", f"stranger/{name}"], cwd=ROOT)
    return ref, r.returncode == 0


def load(name):
    """The attempt module, loaded exactly as judge.judge() loads it."""
    path = os.path.join(STRANGER, name, "attempt.py")
    spec = importlib.util.spec_from_file_location(f"attempt_{name}", path)
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    return att


def seed(name):
    return f"{name}:{J.beacon_for(name)}"


# ---------------------------------------------------------------- the model behind the bridge

def _now(coro):
    """Run a ModelBench coroutine (it never awaits anything real)."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value
    raise RuntimeError("bench coroutine suspended")


def streaming_port(addr):
    """docs/isa.md: a burst's address increments after every word except at
    an engine's FIFO port (offset 0xF of a block) and RAM_DATA."""
    return addr == A_RAM_DATA or (0x40 <= addr < 0x60 and addr & 0xF == 0xF)


class Pins:
    """Bench monitor: (clock, pins 0-14) at every change."""

    def __init__(self, bench):
        self.b, self.last, self.edges = bench, None, []

    def step(self, wires):
        v = wires & 0x7FFF
        if v != self.last:
            self.edges.append((self.b.cycles, v))
            self.last = v


class ModelSerial:
    """A serial port with the Basys 3 bridge and the reference model behind it.

    Bytes cost UART_BYTE_CLOCKS each on the wire (the host is never ahead of
    the wire: posted writes advance the model as they go out). A read's
    reply comes back READ_LATENCY_S after its frame (the USB round trip).
    No devices are attached: the board has none. ui_in[7] (the reset strap,
    JC4) is grounded on the board, so reset uses strap 0, as the judge's
    model does."""

    def __init__(self, read_latency_s=READ_LATENCY_S, cap=DRY_CLOCK_CAP):
        self.b = ModelBench(Core(strap=0))
        self.pins = Pins(self.b)
        self.b.monitor(self.pins)
        self.rx = bytearray()
        self.lat = int(read_latency_s * CLOCK)
        self.cap = cap
        self.timeout = 1.0
        self.writes = self.reads = self.wire_bytes = 0

    def _run(self, n):
        if self.b.cycles + n > self.cap:
            raise TimeoutError(f"dry run: over {self.cap} clocks")
        _now(self.b.run(n))

    def _wire(self, nbytes):
        self.wire_bytes += nbytes
        self._run(nbytes * UART_BYTE_CLOCKS)

    def reset_input_buffer(self):
        self.rx.clear()

    def write(self, data):
        data, i = bytes(data), 0
        while i < len(data):
            c = data[i:i + 1]
            if c == b"I":
                self._wire(1)
                self.rx += b"PEMU"
                i += 1
            elif c == b"C":
                self._wire(1)
                self.rx += int(CLOCK).to_bytes(4, "big")
                i += 1
            elif c == b"R":
                self._wire(1)
                self.b.core.reset(0)
                self.b.cycles += 1
                self.rx += b"R"
                i += 1
            elif c == b"S":
                k = int.from_bytes(data[i + 1:i + 3], "big")
                payload = data[i + 3:i + 3 + k]
                self._wire(3 + k)
                addr, rd = payload[0] & 0x7F, payload[0] & 0x80
                reply = bytearray(1)
                for j in range(1, len(payload) - 1, 2):
                    if rd:
                        v = _now(self.b.read(addr))
                        reply += bytes([v >> 8 & 0xFF, v & 0xFF])
                        self.reads += 1
                    else:
                        _now(self.b.write(addr, payload[j] << 8 | payload[j + 1]))
                        reply += b"\0\0"
                        self.writes += 1
                    if not streaming_port(addr):
                        addr = (addr + 1) & 0x7F
                reply += bytes(len(payload) - len(reply))
                if rd:
                    self._run(self.lat)
                self.rx += reply
                i += 3 + k
            else:
                raise ValueError(f"bridge: unknown command byte {c!r}")
        return len(data)

    def read(self, n):
        out, self.rx = bytes(self.rx[:n]), self.rx[n:]
        return out

    def sleep(self, seconds):
        self._run(int(round(seconds * CLOCK)))

    def clock(self):
        return self.b.cycles / CLOCK

    def close(self):
        pass


# ---------------------------------------------------------------- the bench the scenario sees

class BoardBench(HostApi):
    """HostApi over pemu_board.Pemu (board: SerialLink on the FTDI port; dry
    run: the same SerialLink on ModelSerial). Devices are accepted and never
    connected: the board has none. run(n) waits n / 50 MHz."""

    def __init__(self, chip, link, deadline_s):
        self.chip, self.link = chip, link
        self.writes = self.reads = 0
        self.t0 = link.clock()
        self.deadline = self.t0 + deadline_s
        self.devices = 0
        self.run_untils = 0

    @property
    def cycles(self):
        return int((self.link.clock() - self.t0) * CLOCK)

    def _check(self):
        if self.link.clock() > self.deadline:
            raise TimeoutError("round6: scenario timeout")

    def gpio(self, dev):
        self.devices += 1
        return dev

    def ui(self, dev, ui_bit):
        self.devices += 1
        return dev

    def monitor(self, dev):
        return dev

    async def write(self, addr, value):
        self._check()
        self.writes += 1
        self.chip.write(addr, value)

    async def read(self, addr, pop=True):
        self._check()
        self.reads += 1
        return self.chip.read(addr)

    async def run(self, n):
        self._check()
        self.link.sleep(n / CLOCK)

    async def run_until(self, cond, limit=1_000_000):
        self.run_untils += 1
        raise NotImplementedError("run_until needs a device model; the board has none")


async def _play(att, b, rng):
    return list(await att.scenario(b, rng))


def play(att, b, rng):
    """(want, crashed): the scenario's texts, or a FAIL marker as judge.py makes."""
    try:
        return asyncio.run(_play(att, b, rng)), None
    except Exception as e:                       # noqa: BLE001  a FAIL, as in judge.py
        traceback.print_exc()
        return None, f"scenario raised {e!r}"


# ---------------------------------------------------------------- traces and captures

def pulse_stats(edges, pins):
    """Shortest pulse (clocks) on the attempt's pins: the time between two
    consecutive changes of one pin. None if no pin changes twice."""
    m = None
    for p in pins:
        prev_v, prev_t = None, None
        for t, v in edges:
            b = v >> p & 1
            if prev_v is not None and b != prev_v:
                if prev_t is not None and (m is None or t - prev_t < m):
                    m = t - prev_t
                prev_t = t
            prev_v = b
    return m


def first_change(edges, pins, after=0):
    mask = sum(1 << p for p in pins)
    prev = None
    for t, v in edges:
        if prev is not None and (v ^ prev) & mask and t >= after:
            return t
        prev = v
    return None


def last_change(edges, pins):
    mask = sum(1 << p for p in pins)
    out, prev = None, None
    for t, v in edges:
        if prev is not None and (v ^ prev) & mask:
            out = t
        prev = v
    return out


def sample(edges, pins, t0_clk, rate, n, rng):
    """The XIAO's samples: channel k (bit k) = pin pins[k], sample i at
    t0 + i / rate + phase + jitter (+-SAMPLE_JITTER_S), in chip clocks."""
    et = np.array([t for t, _ in edges], dtype=np.float64)
    ev = np.array([v for _, v in edges], dtype=np.int64)
    packed = np.zeros(len(ev), dtype=np.uint8)
    for k, p in enumerate(pins):
        packed |= ((ev >> p) & 1).astype(np.uint8) << k
    g = np.random.default_rng(rng.getrandbits(32))
    phase = g.random() / rate
    out = np.empty(n, dtype=np.uint8)
    step = 1 << 22
    for a in range(0, n, step):
        i = np.arange(a, min(n, a + step), dtype=np.float64)
        jit = (g.random(len(i)) * 2 - 1) * SAMPLE_JITTER_S
        tc = t0_clk + (i / rate + phase + jit) * CLOCK
        idx = np.searchsorted(et, tc, side="right") - 1
        out[a:a + len(i)] = packed[np.maximum(idx, 0)]
    return out


def rle_bytes_per_half(vals):
    """Bytes sigrok-pico's D4 encoder sends for each half buffer (model of
    send_slices_D4: one byte per value change, one more if the run before it
    is 8 or longer, one per 640 samples of a long run)."""
    out = []
    for a in range(0, len(vals), HALF):
        v = vals[a:a + HALF]
        if len(v) == 0:
            break
        ch = np.flatnonzero(np.diff(v.astype(np.int16))) + 1
        bounds = np.concatenate(([0], ch, [len(v)]))
        runs = np.diff(bounds)
        out.append(int(8 + np.sum(runs // 640) + np.sum((runs % 640) > 7) + len(ch)))
    return out


def write_raw_sr(path, vals, rate):
    """A raw XIAO capture as sigrok-cli writes it: channels D2..D5, unitsize 1."""
    meta = ["[global]", "sigrok version=0.6.0-git (round6 dry run)", "", "[device 1]",
            "capturefile=logic-1", "total probes=4", f"samplerate={int(rate)}",
            "total analog=0"] + [f"probe{k + 1}={c}" for k, c in enumerate(SIGROK_CH)] + \
           ["unitsize=1", ""]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("version", "2")
        z.writestr("metadata", "\n".join(meta))
        chunk = 4 << 20
        for k, a in enumerate(range(0, max(len(vals), 1), chunk)):
            z.writestr(f"logic-1-{k + 1}", vals[a:a + chunk].tobytes())


def read_raw_sr(path):
    """(uint8 array with bit k = channel D(k+2), samplerate) from a sigrok
    session file written by sigrok-cli (any unitsize, chunked members)."""
    with zipfile.ZipFile(path) as z:
        meta = z.read("metadata").decode()
        names = [n for n in z.namelist() if re.match(r"logic-1-\d+$", n)]
        names.sort(key=lambda n: int(n.rsplit("-", 1)[1]))
        us = int(re.search(r"^unitsize=(\d+)$", meta, re.M).group(1))
        rate_s = re.search(r"^samplerate=(.+)$", meta, re.M).group(1).strip()
        probes = {m.group(2).strip(): int(m.group(1)) - 1
                  for m in re.finditer(r"^probe(\d+)=(.+)$", meta, re.M)}
        dtype = {1: np.uint8, 2: np.uint16, 4: np.uint32}.get(us)
        parts = []
        for n in names:
            raw = z.read(n)
            if dtype is None:
                raise ValueError(f"unitsize {us}")
            w = np.frombuffer(raw[:len(raw) - len(raw) % us], dtype=dtype)
            v = np.zeros(len(w), dtype=np.uint8)
            for k, c in enumerate(SIGROK_CH):
                if c in probes:
                    v |= ((w >> probes[c]) & 1).astype(np.uint8) << k
            parts.append(v)
    return (np.concatenate(parts) if parts else np.zeros(0, np.uint8)), parse_rate(rate_s)


def parse_rate(s):
    m = re.match(r"([\d.]+)\s*(G|M|k|K)?Hz$", s.strip())
    if not m:
        return float(s)
    return float(m.group(1)) * {"G": 1e9, "M": 1e6, "k": 1e3, "K": 1e3, None: 1}[m.group(2)]


def judged_trace(vals, pins_by_ch, rate):
    """Cut and map: (trace ints for the judge, first kept sample, edges seen).
    pins_by_ch[k] = the Chronium pin wired to channel k (None: unwired)."""
    ch = np.flatnonzero(np.diff(vals.astype(np.int16))) + 1
    if len(ch) == 0:
        return [], 0, 0
    m = int(CUT_S * rate)
    a, z = max(0, int(ch[0]) - m), min(len(vals), int(ch[-1]) + m)
    lut = np.zeros(16, dtype=np.int64)
    for v in range(16):
        for k, p in enumerate(pins_by_ch):
            if p is not None and v >> k & 1:
                lut[v] |= 1 << p
    return lut[vals[a:z]].tolist(), a, int(len(ch))


def decode(att, trace, rate):
    """The stand-in by judge.py's rule. (res, got, bad). A decoder that raises
    is a FAIL, as in judge.py; a decoder library that cannot load (libirmp)
    is the harness's fault and raises."""
    try:
        res = sigrok.decode(att.DECODER, trace, att.CHANNELS, rate, getattr(att, "OPTIONS", {}),
                            getattr(att, "STACK", ()))
    except Exception as e:                                   # noqa: BLE001  judge.py: FAIL
        if type(e).__name__ == "LibraryError" or isinstance(e, OSError):
            raise
        return [], [], [(0, "error", f"decoder raised {e!r}")]
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [(ss, d[0], d[1][0]) for ss, es, nm, kind, d in res
           if kind == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
    return res, got, bad


def in_order(got, want):
    k = 0
    for t in got:
        if k < len(want) and t == want[k]:
            k += 1
    return k


# ---------------------------------------------------------------- classification (dry run)

def output_pins(att):
    return sorted({p for p in att.CHANNELS.values()})


def static_reasons(att):
    """Reasons visible from attempt.py alone."""
    pins = output_pins(att)
    out = []
    ins = [p for p in pins if p >= 16]
    if ins:
        out.append(("STIMULUS", f"decoder reads ui_in bits {ins}, driven by a device model"))
    if 15 in pins:
        out.append(("CHANNELS", "decoder reads pin 15 (uo_out[7], the SPI MISO: not on a header)"))
    outs = [p for p in pins if p <= 14]
    if len(outs) > len(XIAO_GP):
        out.append(("CHANNELS", f"decoder reads {len(outs)} pins {outs}; the bench has 4 channels"))
    return out


def candidates(min_pw, scen_s):
    """Capture settings that meet the pulse rule, in the order they are tried:
    stream rates from the highest down, then burst rates from the lowest up
    whose 400,000-sample window holds BURST_MARGIN x the predicted span."""
    need = PULSE_SAMPLES / (min_pw / CLOCK) if min_pw else 0
    out = [("stream", r) for r in STREAM_RATES if r >= need]
    out += [("burst", r) for r in sorted(BURST_RATES)
            if r >= need and scen_s * BURST_MARGIN + SYNC_SLACK_S <= BURST_SAMPLES / r]
    return need, out


def full_rate_verdict(att, edges, f0, l0, want, crashed):
    """The dry run's own pins, one sample per clock (no capture): judge.py's rule."""
    a = max(0, f0 - int(0.001 * CLOCK))
    z = l0 + int(0.001 * CLOCK)
    if z - a > 60_000_000:
        return None
    et = np.array([t for t, _ in edges], dtype=np.int64)
    ev = np.array([v for _, v in edges], dtype=np.int64)
    idx = np.searchsorted(et, np.arange(a, z), side="right") - 1
    trace = ev[np.maximum(idx, 0)].tolist()
    _, got, bad = decode(att, trace, att.SAMPLERATE)
    return got == want and not bad and crashed is None if want is not None else False


def quick(att, vals, r, pins_by_ch, want, crashed):
    trace, _, _ = judged_trace(vals, pins_by_ch, r)
    if not trace or want is None:
        return False, 0
    _, got, bad = decode(att, trace, r * att.SAMPLERATE / CLOCK)
    return (got == want and not bad and crashed is None), in_order(got, want)


# ---------------------------------------------------------------- dry run of one attempt

def dry_one(name, out_root, read_latency_s=READ_LATENCY_S):
    t_wall = time.time()
    ref, same = unchanged(name)
    rnd, _ = ref_of(name)
    att = load(name)
    rec = {"name": name, "round": rnd, "ref": ref, "unchanged": same, "decoder": att.DECODER,
           "channels": att.CHANNELS, "declared_samplerate": att.SAMPLERATE,
           "annotation": att.ANNOTATION, "seed": seed(name), "read_latency_s": read_latency_s}
    reasons = static_reasons(att)
    ser = ModelSerial(read_latency_s)
    link = SerialLink(ser=ser)
    chip = pemu_board.Pemu(link)
    chip.check()
    link.reset()
    t_sync = ser.b.cycles                       # the scenario starts here (after the sync line)
    b = BoardBench(chip, link, deadline_s=DRY_CLOCK_CAP / CLOCK)
    want, crashed = play(att, b, random.Random(seed(name)))
    link._drain()
    t_end = ser.b.cycles
    edges = ser.pins.edges
    pins = [p for p in output_pins(att) if p <= 14]
    rec.update(model_clocks=t_end, host_writes=b.writes, host_reads=b.reads,
               devices_ignored=b.devices, run_until_calls=b.run_untils, crashed=crashed,
               wire_bytes=ser.wire_bytes, scenario_s=round((t_end - t_sync) / CLOCK, 6),
               link_model={"baud": BAUD, "byte_clocks": UART_BYTE_CLOCKS,
                           "write_bytes_on_wire": 6,
                           "writes_per_s": round(CLOCK / (6 * UART_BYTE_CLOCKS)),
                           "data_bytes_per_s": round(2 * CLOCK / (6 * UART_BYTE_CLOCKS)),
                           "spi_limit_data_bytes_per_s": SPI_LIMIT_BYTES_S})
    dev = bool(b.devices or b.run_untils)
    if dev and crashed:
        reasons.append(("STIMULUS", f"the scenario needs its device model (attached {b.devices}, "
                                    f"run_until {b.run_untils}); without it: {crashed[:160]}"))
    f0, l0 = first_change(edges, pins, t_sync), last_change(edges, pins)
    mpw = pulse_stats([e for e in edges if e[0] >= t_sync], pins) if pins else None
    rec.update(first_edge=f0, last_edge=l0, min_pulse_clocks=mpw,
               span_s=round(((l0 or 0) - (f0 or 0)) / CLOCK, 6) if f0 else None,
               sync_to_last_s=round(((l0 or t_sync) - t_sync) / CLOCK, 6))
    if f0 is None and not reasons:
        reasons.append(("STIMULUS" if dev else "RATE",
                        "no edge on the decoder's pins" + (" without the device models" if dev else "")))
    full = None
    if not reasons and dev:
        full = full_rate_verdict(att, edges, f0, l0, want, crashed)
        if not full:
            reasons.append(("STIMULUS", "without its device models the model's own pins do not "
                                        "decode (judge.py's rule, one sample per clock): the bench "
                                        "cannot produce the replies"))
    os.makedirs(out_root, exist_ok=True)
    folder = os.path.join(out_root, name)
    rng = random.Random("round6-dry:" + seed(name))
    pins_by_ch = (pins + [None] * 4)[:4]
    tried, chosen = [], None
    if not reasons:
        need, cands = candidates(mpw, rec["sync_to_last_s"])
        rec["pulse_rule_min_rate"] = need
        stream_done = False
        viable = []
        for kind, r in cands:
            if kind == "stream" and stream_done:
                continue
            if kind == "burst":
                n, t0 = BURST_SAMPLES, t_sync - int(0.001 * CLOCK)
            else:
                t0 = max(0, f0 - int(0.05 * CLOCK))
                n = int(((l0 - t0) / CLOCK + 0.05) * r)
                if n > STREAM_MAX_SAMPLES:
                    tried.append({"kind": kind, "rate": r, "why": f"{n} samples over the cap"})
                    continue
            vals = sample(edges, pins, t0, r, n, rng)
            halves = rle_bytes_per_half(vals) if kind == "stream" else []
            budget = USB_BYTES_S * HALF / r * USB_MARGIN
            if halves and max(halves) > budget:
                tried.append({"kind": kind, "rate": r, "why": f"USB: {max(halves)} bytes in a half "
                                                              f"buffer, budget {budget:.0f}"})
                continue
            if kind == "stream":
                stream_done = True
            ok, k = quick(att, vals, r, pins_by_ch, want, crashed)
            c = {"kind": kind, "rate": r, "n": n, "t0": t0, "vals": vals, "halves": halves,
                 "budget": budget, "pass": ok}
            viable.append(c)
            if ok:
                v2 = sample(edges, pins, t0, r / 2, n // 2, rng)
                c["margin"], _ = quick(att, v2, r / 2, pins_by_ch, want, crashed)
            tried.append({"kind": kind, "rate": r, "pass": ok, "in_order": k,
                          "pass_at_half_rate": c.get("margin")})
            if ok and c["margin"]:
                chosen = c
                break
        if chosen is None:
            chosen = next((c for c in viable if c["pass"]), None)
        if chosen is None and viable:
            if full is None:
                full = full_rate_verdict(att, edges, f0, l0, want, crashed)
            if full:
                reasons.append(("RATE", "the model's own pins decode at one sample per clock, but "
                                        "no capture the XIAO can make does (tried: " +
                                "; ".join(f"{t['kind']} {t['rate'] / 1e6:g} MHz" for t in tried) + ")"))
            else:
                chosen = viable[0]          # capturable; fails under board host conditions
                rec["predicted_cause"] = ("the model's own pins fail judge.py's rule under the "
                                          "board's host timing (one sample per clock, no capture)")
        if chosen is None and not viable and not reasons:
            reasons.append(("RATE", f"shortest pulse {mpw} clocks ({mpw / CLOCK * 1e9:.0f} ns) needs "
                                    f">= {need / 1e6:.2f} MHz: above the 5 MHz stream limit, and no "
                                    f"burst window (400,000 samples) holds {BURST_MARGIN} x the "
                                    f"predicted span of {rec['sync_to_last_s'] * 1e3:.1f} ms" +
                            (f" (tried: {tried})" if tried else "")))
    rec["full_rate_verdict"] = full
    cls = reasons[0][0] if reasons else "CAPTURE"
    rec.update(cls=cls, reasons=reasons, tried=tried,
               capture_kind=chosen["kind"] if chosen and not reasons else None)
    verdict = None
    if chosen and not reasons:
        r = chosen["rate"]
        rec.update(rate=r, samples=chosen["n"], margin_2x=chosen.get("margin"),
                   usb_max_half_bytes=max(chosen["halves"]) if chosen["halves"] else None,
                   usb_budget_half_bytes=round(chosen["budget"]) if chosen["halves"] else None,
                   window_s=chosen["n"] / r, pins_by_channel=pins_by_ch)
        meta = judge_capture(name, att, chosen["vals"], r, pins_by_ch, want, crashed, folder, rec,
                             source="dry run: reference model behind ModelSerial, sampled as "
                                    "the XIAO samples", replace=True)
        verdict = meta["verdict"]
    rec["predicted"] = verdict
    rec["wall_s"] = round(time.time() - t_wall, 1)
    with open(os.path.join(out_root, name + ".dry.json"), "w") as f:
        json.dump(rec, f, indent=1, default=str)
    print(f"{name:20s} {rec['cls']:9s} {str(rec.get('capture_kind')):6s} "
          f"{(rec.get('rate') or 0) / 1e6:7.3f} MHz  predicted {verdict}  ({rec['wall_s']} s)",
          flush=True)
    return rec


def judge_capture(name, att, vals, rate, pins_by_ch, want, crashed, folder, rec, source,
                  replace=False, extra_logs=()):
    """Raw capture -> judged trace -> stand-in verdict -> witness folder."""
    w = witness.Witness(folder, f"Round 6: {name} on the board" if "board" in source
                        else f"Round 6 dry run: {name}",
                        f"stranger/{name}/attempt.py unchanged ({rec['ref']}), seed {rec['seed']}; "
                        f"{source}", ledger={
                            "attempt": f"stranger/{name}", "attempt_ref": rec["ref"],
                            "seed": rec["seed"], "decoder": att.DECODER,
                            "capture": f"{rec.get('capture_kind')} {rate / 1e6:g} MHz, "
                                       f"{len(vals)} samples, XIAO GP0-GP3 = D2-D5",
                            "wiring": ", ".join(f"D{k + 2}<-pin {p}" for k, p in enumerate(pins_by_ch)
                                                if p is not None),
                            "source": source}, replace=replace)
    w.w["folder"] = "stranger/round6/" + os.path.basename(os.path.dirname(os.path.abspath(folder))) \
        + "/" + name
    raw_rel = f"captures/raw/{name}.sr"
    write_raw_sr(w.path(raw_rel), vals, rate) if not rec.get("raw_path") else \
        w.add_file(rec["raw_path"], raw_rel)
    trace, first, nch = judged_trace(vals, pins_by_ch, rate)
    dec_rate = rate * att.SAMPLERATE / CLOCK
    meta = {"raw_samples": int(len(vals)), "raw_changes": nch, "first_sample_kept": first,
            "judged_samples": len(trace), "decoder_samplerate": dec_rate}
    if not trace:
        trace = [0] * 16
    res, got, bad = decode(att, trace, dec_rate)
    if want is None:
        want = [f"<{name}: {crashed}>"]
    ok = got == want and not bad and crashed is None
    rel = f"captures/{name}.sr"
    sigrok_cli.write_sr(w.path(rel), trace, dec_rate)
    d = sigrok_cli.describe(att.DECODER, att.CHANNELS, dec_rate, getattr(att, "OPTIONS", {}),
                            getattr(att, "STACK", ()))
    rows = sigrok_cli.ann_rows(res)
    ids = [layer["id"] for layer in d["stack"]]
    lines = [f'{r[0]}-{r[1]} {r[2]}: {r[3]}: "{r[4]}"' for r in sigrok_cli._ordered(rows, ids)]
    w.capture(rel, d["P"], d["A"], [f"*={att.ANNOTATION}"], want, 0,
              note=f"judged trace: raw {raw_rel} cut and mapped by sw/board/round6.py; "
                   f"decoder samplerate {dec_rate:g}; recorded decode from the stand-in",
              decode=lines)
    if crashed:
        w.note(f"scenario: {crashed} (a FAIL by judge.py's rule)")
    run_log = json.dumps({k: v for k, v in rec.items() if k not in ("raw_path",)}, indent=1,
                         default=str)
    w.add_text("logs/record.json", run_log)
    for rel_log, text in extra_logs:
        w.add_text(rel_log, text)
    w.command(f"python3 sw/board/round6.py {'run' if 'board' in source else 'dry'} {name}")
    w.finish()
    meta.update(verdict="PASS" if ok else "FAIL", expected=len(want), decoded=len(got),
                in_order=in_order(got, want), problems=bad[:5])
    if not ok:
        meta.update(want_head=want[:8], got_head=got[:8])
    rec.update(judge=meta)
    entry = {"name": name, "file": f"{name}/{rel}", "samples": len(trace),
             "samplerate_given": dec_rate, **d, "used": [f"*={att.ANNOTATION}"],
             "standin": rows, "check": name, "want": want, "annotation": att.ANNOTATION,
             "standin_verdict": meta["verdict"]}
    with open(os.path.join(folder, "manifest-entry.json.part"), "w") as f:
        json.dump(entry, f)
    os.replace(os.path.join(folder, "manifest-entry.json.part"),
               os.path.join(os.path.dirname(os.path.abspath(folder)), name + ".entry.json"))
    return meta


def write_manifest(out_root):
    entries = []
    for fn in sorted(os.listdir(out_root)):
        if fn.endswith(".entry.json"):
            entries.append(json.load(open(os.path.join(out_root, fn))))
    with open(os.path.join(out_root, "manifest.json"), "w") as f:
        json.dump({"kind": "round6", **sigrok_cli.standin_version(), "entries": entries}, f,
                  indent=1)
    return len(entries)


# ---------------------------------------------------------------- the plan

def wiring_groups(sets):
    """Greedy cover: each group is <= 4 pins; every set must fit one group."""
    left = {n: s for n, s in sets.items()}
    groups = []
    pins = sorted({p for s in sets.values() for p in s})
    while left:
        best, cover = None, []
        for k in range(1, 5):
            for cand in itertools.combinations(pins, k):
                c = set(cand)
                cov = [n for n, s in left.items() if s <= c]
                if len(cov) > len(cover) or (len(cov) == len(cover) and cov and best
                                             and len(c) < len(best)):
                    best, cover = c, cov
        if not cover:
            raise RuntimeError(f"cannot wire {left}")
        used = set().union(*(left[n] for n in cover))
        groups.append((sorted(used), sorted(cover, key=lambda n: [a[1] for a in attempts()].index(n))))
        for n in cover:
            del left[n]
    return groups


def make_plan(dry_root):
    recs = {}
    for _, n, _ in attempts():
        p = os.path.join(dry_root, n + ".dry.json")
        if not os.path.exists(p):
            raise SystemExit(f"no dry run for {n}: run `round6.py dry` first")
        recs[n] = json.load(open(p))
    cap = {n: set(p for p in r["channels"].values()) for n, r in recs.items() if r["cls"] == "CAPTURE"}
    groups = wiring_groups(cap)
    plan = {"pre_registration": "stranger/ROUND6-BOARD.md", "clock_hz": CLOCK,
            "groups": [], "attempts": {}}
    for gi, (gp, names) in enumerate(groups, 1):
        wires = [{"xiao_gpio": XIAO_GP[k], "xiao_pin": XIAO_LABEL[XIAO_GP[k]],
                  "sigrok": SIGROK_CH[k], "chronium_pin": p, "basys3": PMOD[p]}
                 for k, p in enumerate(gp)]
        plan["groups"].append({"group": gi, "pins": gp, "wires": wires, "attempts": names})
        for n in names:
            r = recs[n]
            plan["attempts"][n] = {"group": gi, "pins_by_channel": (gp + [None] * 4)[:4]}
    for n, r in recs.items():
        a = plan["attempts"].setdefault(n, {})
        a.update(round=r["round"], ref=r["ref"], cls=r["cls"], reasons=r["reasons"],
                 decoder=r["decoder"], capture_kind=r.get("capture_kind"), rate=r.get("rate"),
                 predicted=r.get("predicted"), dry_scenario_s=r["scenario_s"],
                 min_pulse_clocks=r.get("min_pulse_clocks"),
                 host_bandwidth_limited=n in ("lfast", "flexray", "dcf77"))
        if r["cls"] == "CAPTURE":
            if r["capture_kind"] == "burst":
                a["samples"] = BURST_SAMPLES
                a["scenario_timeout_s"] = 30.0
            else:
                secs = max(3 * r["scenario_s"], r["scenario_s"] + 5.0)
                a["capture_s"] = round(secs, 1)
                a["samples"] = int(secs * r["rate"])
                a["scenario_timeout_s"] = round(max(60.0, 10 * r["scenario_s"]), 1)
    with open(os.path.join(R6, "plan.json"), "w") as f:
        json.dump(plan, f, indent=1)
    return plan


# ---------------------------------------------------------------- the board

def capture_cli():
    return os.environ.get("ROUND6_SIGROK_CLI", "sigrok-cli")


class Capture:
    """sigrok-cli on the XIAO, untriggered, fixed sample count. start()
    returns when the driver logs that it is starting the device."""

    def __init__(self, port, rate, samples, out):
        self.cmd = [capture_cli(), "-d", f"raspberrypi-pico:conn={port}", "-C", ",".join(SIGROK_CH),
                    "-c", f"samplerate={int(rate)}", "--samples", str(int(samples)), "-o", out,
                    "-l", "3"]
        self.out, self.log = out, []
        self.started = threading.Event()

    def start(self, timeout=20.0):
        self.p = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, errors="replace")
        self.th = threading.Thread(target=self._read, daemon=True)
        self.th.start()
        if not self.started.wait(timeout):
            self.p.kill()
            raise LinkError("harness: sigrok-cli never started the device: " + " | ".join(self.log[-5:]))
        return time.monotonic()

    def _read(self):
        for line in self.p.stdout:
            self.log.append(line.rstrip())
            if "Entering fixed sample mode" in line:
                self.started.set()

    def finish(self, timeout):
        try:
            rc = self.p.wait(timeout)
        except subprocess.TimeoutExpired:
            self.p.kill()
            raise LinkError("harness: sigrok-cli did not finish")
        self.th.join(2)
        if rc or not os.path.exists(self.out):
            raise LinkError(f"harness: sigrok-cli exit {rc}: " + " | ".join(self.log[-5:]))
        return rc


class FakeCapture:
    """--fake: the XIAO replaced by sampling ModelSerial's pins (tests the
    board path without hardware). After the scenario the model runs on for at
    most 50 ms; later samples repeat the last level."""

    def __init__(self, ser, rate, samples, out):
        self.ser, self.rate, self.n, self.out = ser, rate, int(samples), out
        self.log = ["(fake capture: ModelSerial pins)"]

    def start(self, timeout=20.0):
        self.t0 = self.ser.b.cycles
        self.log.append("Entering fixed sample mode")

    def finish(self, timeout):
        end = self.t0 + int(self.n / self.rate * CLOCK)
        more = min(end - self.ser.b.cycles, int(0.05 * CLOCK))
        if more > 0:
            self.ser._run(more)
        edges = self.ser.pins.edges or [(0, 0)]
        vals = sample(edges, list(self.pins), self.t0, self.rate, self.n, random.Random(self.out))
        write_raw_sr(self.out, vals, self.rate)
        return 0


class Board:
    def __init__(self, port, xiao, fake=False):
        self.fake = fake
        if fake:
            self.ser = ModelSerial()
            self.link = SerialLink(ser=self.ser)
            self.chip = pemu_board.Pemu(self.link)
            self.chip.check()
            self.xiao = "fake"
            self.pins = [None] * 4
            return
        self.link = SerialLink(port)
        self.chip = pemu_board.Pemu(self.link)
        self.chip.check()
        hz = self.link.clock_hz()
        if hz is not None and abs(hz - CLOCK) > CLOCK * 1e-4:
            raise SystemExit(f"bridge reports {hz} Hz, not 50 MHz")
        self.xiao = xiao

    def capture(self, rate, samples, out, pins):
        if self.fake:
            c = FakeCapture(self.ser, rate, samples, out)
            c.pins = [p if p is not None else 15 for p in pins]
            return c
        return Capture(self.xiao, rate, samples, out)


def link_throughput(bd, n_writes=2000, n_reads=200):
    """Measured: posted writes/s, data bytes/s, reads/s, read round trip."""
    link, chip = bd.link, bd.chip
    link.reset()
    t = link.clock()
    for i in range(n_writes):
        chip.write(A_RAM_ADDR, i & 0x3FF)
    link._drain()
    tw = link.clock() - t
    t = link.clock()
    for _ in range(n_reads):
        chip.read(A_RAM_ADDR)
    tr = link.clock() - t
    link.reset()
    return {"writes": n_writes, "write_s": round(tw, 4), "writes_per_s": round(n_writes / tw, 1),
            "data_bytes_per_s": round(2 * n_writes / tw, 1),
            "spi_limit_data_bytes_per_s": SPI_LIMIT_BYTES_S,
            "fraction_of_spi_limit": round(2 * n_writes / tw / SPI_LIMIT_BYTES_S, 4),
            "reads": n_reads, "read_s": round(tr, 4), "read_round_trip_ms": round(tr / n_reads * 1e3, 3)}


def wiring_check(bd, group, out_dir):
    """Each wired pin high alone for 30 ms, in channel order, captured at 1 MHz
    (stream). PASS when channel k shows exactly its own pulse."""
    pins = group["pins"]
    link, chip = bd.link, bd.chip
    link.reset()
    path = os.path.join(out_dir, f"wiring-group{group['group']}.sr")
    cap = bd.capture(1e6, int(1e6 * (0.2 + 0.06 * len(pins) + 0.3)), path, (pins + [None] * 4)[:4])
    cap.start()
    link.sleep(0.1)
    oe = sum(1 << p for p in pins if p < 8)
    chip.write(A_PIN_OUT, 0)
    chip.write(A_PIN_OE, oe)
    link._drain()
    for p in pins:
        chip.write(A_PIN_OUT, 1 << p)
        link.sleep(0.03)
        chip.write(A_PIN_OUT, 0)
        link.sleep(0.03)
    cap.finish(30)
    link.reset()
    vals, _ = read_raw_sr(path)
    seen = []
    for k in range(len(pins)):
        b = (vals >> k) & 1
        rises = np.flatnonzero(np.diff(b.astype(np.int8)) == 1)
        seen.append([int(x) for x in rises])
    order = [s[0] if len(s) == 1 else None for s in seen]
    wired = (1 << len(pins)) - 1
    ok = all(o is not None for o in order) and order == sorted(order) and all(
        ((vals[o + 5] if o + 5 < len(vals) else 0) & wired) == 1 << k for k, o in enumerate(order))
    return ok, {"pins": pins, "rises": seen, "file": os.path.basename(path)}


def board_one(name, bd, plan, out_root, attempt_no):
    pa = plan["attempts"][name]
    ref, same = unchanged(name)
    if not same:
        raise SystemExit(f"stranger/{name} differs from {ref}: refusing (not the blind attempt)")
    att = load(name)
    rec = {"name": name, "round": pa["round"], "ref": ref, "seed": seed(name),
           "capture_kind": pa["capture_kind"], "rate": pa["rate"], "samples": pa["samples"],
           "try": attempt_no, "decoder": att.DECODER}
    folder = os.path.join(out_root, name if attempt_no == 1 else f"{name}.try{attempt_no}")
    raw = os.path.join(out_root, f".{name}.try{attempt_no}.raw.sr")
    link, chip = bd.link, bd.chip
    link.reset()
    cap = bd.capture(pa["rate"], pa["samples"], raw, pa["pins_by_channel"])
    cap.start()
    t_sync = link.clock()
    link.sleep(START_DELAY_S)            # the start command reaches the XIAO
    b = BoardBench(chip, link, pa["scenario_timeout_s"])
    t_a = link.clock()
    want, crashed = play(att, b, random.Random(seed(name)))
    harness = None
    if crashed and ("LinkError" in crashed or "SerialException" in crashed):
        harness = crashed
    try:
        link._drain()
    except LinkError as e:
        harness = harness or f"link: {e}"
    t_b = link.clock()
    window = pa["samples"] / pa["rate"]
    rec.update(scenario_s=round(t_b - t_a, 3), sync_to_scenario_start_s=round(t_a - t_sync, 4),
               sync_to_scenario_end_s=round(t_b - t_sync, 3), capture_window_s=window,
               host_writes=b.writes, host_reads=b.reads, crashed=crashed,
               devices_ignored=b.devices)
    try:
        cap.finish(window + 60)
    except LinkError as e:
        harness = harness or str(e)
    if harness is None and (t_b - t_sync) > window:
        harness = (f"harness: capture too short: the scenario ended {t_b - t_sync:.3f} s after "
                   f"the capture started, the window is {window:.3f} s")
    rec["harness_fault"] = harness
    rec["sigrok_cli_log"] = cap.log[-30:]
    if harness:
        os.makedirs(out_root, exist_ok=True)
        with open(os.path.join(out_root, f"{name}.try{attempt_no}.harness.json"), "w") as f:
            json.dump(rec, f, indent=1, default=str)
        return rec
    vals, rate = read_raw_sr(raw)
    rec["raw_path"] = raw
    meta = judge_capture(name, att, vals, rate, pa["pins_by_channel"], want, crashed, folder, rec,
                         source=("fake board (--fake): ModelSerial, simulated capture" if bd.fake else
                                 "board: Basys 3 (lock bitstream) captured by XIAO RP2040 (sigrok-pico)"),
                         extra_logs=[("logs/sigrok-cli.txt", "\n".join(cap.log) + "\n")])
    os.remove(raw)
    rec.pop("raw_path", None)
    ch = np.flatnonzero(np.diff(vals.astype(np.int16)))
    if len(ch) and ch[-1] > 0.99 * len(vals):
        rec["window_warning"] = "edges up to the end of the capture"
    with open(os.path.join(out_root, f"{name}.board.json"), "w") as f:
        json.dump(rec, f, indent=1, default=str)
    print(f"{name:20s} {meta['verdict']}  {meta['in_order']}/{meta['expected']} in order, "
          f"{len(meta['problems'])} warnings, {pa['rate'] / 1e6:g} MHz", flush=True)
    return rec


def check_frozen():
    """The plan and this runner must equal the pre-registration commit."""
    p = os.path.join(R6, "PREREG")
    if not os.path.exists(p):
        raise SystemExit("stranger/round6/PREREG missing: the pre-registration is not recorded")
    commit = open(p).read().split()[0]
    files = ["sw/board/round6.py", "sw/board/round6_start.sh", "stranger/round6/plan.json",
             "stranger/round6/attempts.txt",
             "stranger/judge.py", "sw/pemu/sigrok.py", "sw/pemu/sigrok_cli.py"]
    r = subprocess.run(["git", "diff", "--quiet", commit, "--"] + files, cwd=ROOT)
    if r.returncode:
        raise SystemExit(f"{files} differ from the pre-registration commit {commit}: refusing")
    return commit


def find_xiao():
    import glob
    ports = sorted(glob.glob("/dev/cu.usbmodem*"))
    if not ports:
        raise SystemExit("no XIAO (/dev/cu.usbmodem*)")
    return ports[0]


def cmd_run(a):
    commit = "fake (no pre-registration check)" if a.fake else check_frozen()
    plan = json.load(open(os.path.join(R6, "plan.json")))
    out = a.out or os.path.join(R6, "fake" if a.fake else "board")
    os.makedirs(out, exist_ok=True)
    bd = Board(a.port, None, fake=True) if a.fake else Board(a.port, a.xiao or find_xiao())
    log = open(os.path.join(out, "run.log"), "a")

    def say(s):
        print(s, flush=True)
        log.write(time.strftime("%Y-%m-%d %H:%M:%S ") + s + "\n")
        log.flush()
    say(f"round6 run, pre-registration {commit}")
    thr = link_throughput(bd, *((200, 20) if bd.fake else ()))
    say("link: " + json.dumps(thr))
    with open(os.path.join(out, "link.json"), "w") as f:
        json.dump(thr, f, indent=1)
    groups = [g for g in plan["groups"] if not a.group or g["group"] in a.group]
    for g in groups:
        names = [n for n in g["attempts"] if not a.names or n in a.names]
        if not names:
            continue
        say(f"group {g['group']}: wire " + ", ".join(
            f"XIAO {w['xiao_pin']} (GP{w['xiao_gpio']}, {w['sigrok']}) <- {w['basys3']} (pin {w['chronium_pin']})"
            for w in g["wires"]) + f"; attempts {names}")
        if not a.yes:
            input("wired? press Enter ")
        for k in range(RETRIES + 1):
            ok, info = wiring_check(bd, g, out)
            say(f"group {g['group']} wiring check {'PASS' if ok else 'FAIL'}: {info}")
            if ok:
                break
            if not a.yes:
                input("fix the wiring, press Enter ")
        if not ok:
            say(f"group {g['group']}: HARNESS FAULT (wiring), attempts not run: {names}")
            for n in names:
                with open(os.path.join(out, f"{n}.try0.harness.json"), "w") as f:
                    json.dump({"name": n, "harness_fault": "wiring check failed"}, f)
            continue
        for n in names:
            if os.path.exists(os.path.join(out, f"{n}.board.json")):
                say(f"{n}: already judged, skipped")
                continue
            for k in range(1, RETRIES + 2):
                try:
                    rec = board_one(n, bd, plan, out, k)
                except LinkError as e:
                    rec = {"name": n, "harness_fault": f"link: {e}", "try": k}
                    with open(os.path.join(out, f"{n}.try{k}.harness.json"), "w") as f:
                        json.dump(rec, f, indent=1)
                    try:
                        bd.link._sync()
                    except Exception:                   # noqa: BLE001
                        pass
                if not rec.get("harness_fault"):
                    break
                say(f"{n}: try {k}: {rec['harness_fault']}")
            else:
                say(f"{n}: HARNESS FAULT after {RETRIES + 1} tries (counted in M, not in N)")
    n = write_manifest(out)
    say(f"manifest: {n} entries in {out}/manifest.json")
    bd.link.close()


def cmd_rig(a):
    bd = Board(a.port, a.xiao or find_xiao())
    out = a.out or os.path.join(R6, "rig")
    os.makedirs(out, exist_ok=True)
    thr = link_throughput(bd)
    print(json.dumps(thr, indent=1))
    plan = json.load(open(os.path.join(R6, "plan.json")))
    g = plan["groups"][0]
    print("wire group 1:", g["wires"])
    if not a.yes:
        input("wired? press Enter ")
    ok, info = wiring_check(bd, g, out)
    print("wiring", "PASS" if ok else "FAIL", info)
    with open(os.path.join(out, "rig.json"), "w") as f:
        json.dump({"link": thr, "wiring_group1": info, "wiring_ok": ok}, f, indent=1)


def _dry_worker(args):
    name, out, lat = args
    try:
        return dry_one(name, out, lat)
    except Exception as e:                               # noqa: BLE001  report, go on
        traceback.print_exc()
        return {"name": name, "error": repr(e)}


def cmd_dry(a):
    names = a.names or [n for _, n, _ in attempts()]
    out = a.out or os.path.join(R6, "dry")
    jobs = [(n, out, a.read_ms / 1e3) for n in names]
    if a.jobs > 1 and len(jobs) > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(a.jobs) as pool:
            res = list(pool.map(_dry_worker, jobs))
    else:
        res = [_dry_worker(j) for j in jobs]
    write_manifest(out)
    bad = [r["name"] for r in res if "error" in r]
    if bad:
        print("dry run raised (harness):", bad)
    return 1 if bad else 0


def report(out, judge_txt=None, run_id=None):
    """The results table (ROUND6-BOARD.md "Headline")."""
    plan = json.load(open(os.path.join(R6, "plan.json")))
    cli = {}
    if judge_txt and os.path.exists(judge_txt):
        for ln in open(judge_txt):
            if ln.startswith("Stranger verdicts"):
                for part in ln.split(":", 1)[1].split(","):
                    if ":" in part:
                        n, v = part.rsplit(":", 1)
                        cli[n.strip()] = v.strip()
            m = re.match(r"\*\*(\S+)\*\* \(stranger verdict\): stand-in (\w+), sigrok-cli (\w+)", ln)
            if m:
                cli[m.group(1)] = m.group(3)
    rows, n_pass, m_cap = [], 0, 0
    for n, a in plan["attempts"].items():
        if a["cls"] != "CAPTURE":
            continue
        m_cap += 1
        bj = os.path.join(out, f"{n}.board.json")
        tries = sorted(f for f in os.listdir(out) if f.startswith(n + ".try") and f.endswith(".harness.json"))
        if os.path.exists(bj):
            r = json.load(open(bj))
            j = r["judge"]
            s_v, c_v = j["verdict"], cli.get(n, "not run")
            v = "PASS" if s_v == "PASS" and c_v == "PASS" else "FAIL"
            n_pass += v == "PASS"
            note = f"{j['in_order']}/{j['expected']} in order, {len(j['problems'])} warnings"
            if tries:
                note += f"; {len(tries)} harness-fault tries before"
            rows.append((n, a["capture_kind"], a["rate"], s_v, c_v, v, note))
        else:
            rows.append((n, a["capture_kind"], a["rate"], "-", "-", "HARNESS FAULT" if tries else "NOT RUN",
                         f"{len(tries)} tries" if tries else ""))
    lines = [f"**{n_pass} of {m_cap} capturable attempts decode from the board's pins.**"
             + (f" (run {run_id})" if run_id else ""), "",
             "| attempt | capture | stand-in | sigrok-cli 0.7.2 | verdict | notes |", "|---|---|---|---|---|---|"]
    for n, k, r, s_v, c_v, v, note in rows:
        lines.append(f"| `{n}` | {k} {r / 1e6:g} MHz | {s_v} | {c_v} | **{v}** | {note} |")
    lines += ["", "Cannot capture (declared in advance, not counted in M):", "",
              "| attempt | class | reason |", "|---|---|---|"]
    for n, a in plan["attempts"].items():
        if a["cls"] != "CAPTURE":
            lines.append(f"| `{n}` | {a['cls']} | {a['reasons'][0][1]} |")
    return "\n".join(lines)


def tables(plan, dry_root):
    """Markdown for ROUND6-BOARD.md, from plan.json and the dry-run records."""
    out = ["| group | XIAO pin (GPIO, sigrok channel) <- Basys 3 (Chronium pin) | attempts |",
           "|---|---|---|"]
    for g in plan["groups"]:
        w = "; ".join(f"{x['xiao_pin']} (GP{x['xiao_gpio']}, {x['sigrok']}) <- {x['basys3']} "
                      f"(pin {x['chronium_pin']})" for x in g["wires"])
        out.append(f"| {g['group']} | {w} | {', '.join('`%s`' % n for n in g['attempts'])} |")
    out += ["", "| round | attempt | class | capture | samples | min pulse (clocks) | "
            "dry-run board span | prediction | reason / note |", "|---|---|---|---|---|---|---|---|---|"]
    for rnd, n, _ in attempts():
        a = plan["attempts"][n]
        r = json.load(open(os.path.join(dry_root, n + ".dry.json")))
        cap = f"{a['capture_kind']} {a['rate'] / 1e6:g} MHz" if a.get("capture_kind") else "-"
        why = a["reasons"][0][1] if a["reasons"] else (r.get("predicted_cause") or "")
        if a.get("host_bandwidth_limited"):
            why = "host-bandwidth limited (RTL-SPI-ALL-RESULTS.md). " + why
        if r.get("capture_kind") and r.get("margin_2x") is False:
            why += " (passes the dry run at this rate but not at half of it)"
        j = r.get("judge") or {}
        pred = (f"{r['predicted']} ({j.get('in_order')}/{j.get('expected')})"
                if r.get("predicted") else "-")
        out.append(f"| {rnd} | `{n}` | {a['cls']} | {cap} | {a.get('samples') or '-'} | "
                   f"{r.get('min_pulse_clocks') or '-'} | "
                   f"{r['sync_to_last_s'] * 1e3:.1f} ms | {pred} | {why} |")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="round6.py")
    ap.add_argument("cmd", choices=("list", "dry", "plan", "rig", "run", "report"))
    ap.add_argument("--judge", help="report: sigrok_cli compare output")
    ap.add_argument("--run", help="report: the judge's run id")
    ap.add_argument("names", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("-j", "--jobs", type=int, default=1)
    ap.add_argument("--read-ms", type=float, default=READ_LATENCY_S * 1e3)
    ap.add_argument("--port", default=os.environ.get("PEMU_PORT"))
    ap.add_argument("--xiao")
    ap.add_argument("--group", type=int, action="append")
    ap.add_argument("--yes", action="store_true", help="no prompts (wiring already right)")
    ap.add_argument("--fake", action="store_true",
                    help="run: the board path on ModelSerial with a simulated capture (no hardware)")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for rnd, n, ref in attempts():
            print(f"{rnd:8s} {n:20s} {ref}  unchanged={unchanged(n)[1]}")
        return 0
    if a.cmd == "dry":
        return cmd_dry(a)
    if a.cmd == "plan":
        plan = make_plan(a.out or os.path.join(R6, "dry"))
        print(tables(plan, a.out or os.path.join(R6, "dry")))
        return 0
    if a.cmd == "rig":
        return cmd_rig(a)
    if a.cmd == "report":
        print(report(a.out or os.path.join(R6, "board"), a.judge, a.run))
        return 0
    return cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
