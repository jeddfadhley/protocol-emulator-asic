"""Synthetic recordings for testing the real-signal tooling (never the
round's evidence). Each generator builds the lines' edges in continuous
time (seconds), as the device would drive them, with a random clock error
and jitter, then samples them the way the XIAO does (one sample every
1/rate, a random phase). The result is written in the lab's format
(srfile.write_sr: channels D2.., unitsize 1), with a .json beside it like
lab.py's, and the messages it carries, so the tests can check the replay
and the ground-truth extraction end to end.

    python3 stranger/realsig/synth.py DEVICE OUT.sr [--seed N]
"""
import argparse
import json
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import srfile                                   # noqa: E402


class Lines:
    """Edges per line in seconds: line i is level0[i] until its first edge."""

    def __init__(self, n, level0):
        self.ev = [[] for _ in range(n)]
        self.level = list(level0)
        self.level0 = list(level0)
        self.t = 0.0

    def set(self, i, v, t=None):
        t = self.t if t is None else t
        if v != self.level[i]:
            if self.ev[i] and t < self.ev[i][-1]:
                raise ValueError("edges must not go back in time")
            self.ev[i].append(t)
            self.level[i] = v

    def sample(self, rate, duration, rng):
        n = int(duration * rate)
        phase = rng.random()
        vals = np.zeros(n, dtype=np.int64)
        for i, edges in enumerate(self.ev):
            idx = np.ceil(np.asarray(edges) * rate - phase).astype(np.int64)  # first sample at or after the edge
            lv = np.full(n, self.level0[i], dtype=np.int64)
            cur = self.level0[i]
            last = 0
            for k in idx:
                k = min(max(int(k), 0), n)
                lv[last:k] = cur
                cur ^= 1
                last = k
            lv[last:] = cur
            vals |= lv << i
        return vals


# ---------------------------------------------------------------- CAN 2.0 (classic)

def can_crc15(bits):
    crc = 0
    for b in bits:
        nxt = b ^ (crc >> 14 & 1)
        crc = (crc << 1) & 0x7FFF
        if nxt:
            crc ^= 0x4599
    return crc


def can_frame_bits(msg):
    """The frame's bits from SOF to the end of the CRC sequence, unstuffed."""
    ident, ext, rtr, data = msg["id"], msg["ext"], msg["rtr"], msg["data"]
    dlc = msg.get("dlc", len(data))
    b = [0]
    if ext:
        b += [ident >> (28 - k) & 1 for k in range(11)] + [1, 1]
        b += [ident >> (17 - k) & 1 for k in range(18)] + [1 if rtr else 0, 0, 0]
    else:
        b += [ident >> (10 - k) & 1 for k in range(11)] + [1 if rtr else 0, 0, 0]
    b += [dlc >> (3 - k) & 1 for k in range(4)]
    if not rtr:
        for byte in data:
            b += [byte >> (7 - k) & 1 for k in range(8)]
    crc = can_crc15(b)
    return b + [crc >> (14 - k) & 1 for k in range(15)]


def stuff(bits):
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            out.append(1 - b)
            last, run = 1 - b, 1
    return out


def can_messages(rng, k):
    msgs = []
    for _ in range(k):
        ext = rng.random() < 0.3
        rtr = rng.random() < 0.1
        n = 0 if rtr else rng.randint(0, 8)   # sigrok's can decoder reads DLC data bytes even in
        #                                       a remote frame, so only DLC 0 remote frames here
        ident = rng.getrandbits(29 if ext else 11)
        while (ident >> (22 if ext else 4)) & 0x7F == 0x7F:     # CAN forbids identifier bits 10..4 all recessive
            ident = rng.getrandbits(29 if ext else 11)
        msgs.append({"id": ident, "ext": ext, "rtr": rtr,
                     "dlc": n, "data": [] if rtr else [rng.getrandbits(8) for _ in range(n)]})
    return msgs


def gen_can(rng, rate, bitrate=500_000, k=10):
    """Three lines as the lab records them: bus (wired AND), the sender's TX,
    Chronium's TX (it drives only the ACK slot)."""
    msgs = can_messages(rng, k)
    L = Lines(3, [1, 1, 1])
    tb = 1.0 / (bitrate * (1 + rng.uniform(-1e-3, 1e-3)))
    t = 0.002
    for m in msgs:
        bits = stuff(can_frame_bits(m)) + [1]          # + CRC delimiter
        tx = bits + [1, 1] + [1] * 7 + [1] * 3         # ACK slot (recessive from the sender), delimiter, EOF, IFS
        ack = len(bits)
        for j, b in enumerate(tx):
            tt = t + j * tb
            L.set(1, b, tt)
            L.set(2, 0 if j == ack else 1, tt)
            L.set(0, b & (0 if j == ack else 1), tt + 120e-9)   # transceiver loop delay
        t += len(tx) * tb + rng.choice([0, 0, rng.uniform(0, 3e-3)])
    dur = t + 0.002
    vals = L.sample(rate, dur, rng)
    return vals, msgs


# ---------------------------------------------------------------- PS/2 device to host

def gen_ps2(rng, rate, k=24):
    msgs = [rng.getrandbits(8) for _ in range(k)]
    L = Lines(2, [1, 1])                              # clk, data
    half = 1.0 / (2 * rng.uniform(10e3, 16.7e3))
    t = 0.001
    for b in msgs:
        par = 1 ^ (bin(b).count("1") & 1)
        bits = [0] + [b >> i & 1 for i in range(8)] + [par, 1]
        for bit in bits:
            L.set(1, bit, t)                          # data changes while clk is high
            t += half / 2
            L.set(0, 0, t)
            t += half
            L.set(0, 1, t)
            t += half / 2
        t += rng.choice([60e-6, 200e-6, rng.uniform(1e-3, 40e-3)])
    vals = L.sample(rate, t + 0.002, rng)
    return vals, msgs


# ---------------------------------------------------------------- SPI mode 0, CS per byte (PL022 style)

def gen_spi(rng, rate, sck_hz=1_000_000, k=64):
    msgs = [i & 0xFF for i in range(k)]
    L = Lines(3, [0, 0, 1])                           # sck, mosi, cs
    half = 1.0 / (2 * sck_hz)
    t = 0.0005
    for b in msgs:
        L.set(2, 0, t)
        for i in range(8):
            L.set(1, b >> (7 - i) & 1, t)
            t += half
            L.set(0, 1, t)
            t += half
            L.set(0, 0, t)
        t += half
        L.set(2, 1, t)
        t += 2 * half
    vals = L.sample(rate, t + 0.0005, rng)
    return vals, msgs


# ---------------------------------------------------------------- NEC IR (TSOP output, active low)

def gen_nec(rng, rate, k=5):
    addr = rng.getrandbits(8)
    msgs, L, t = [], Lines(1, [1]), 0.02
    u = 562.5e-6 * (1 + rng.uniform(-0.02, 0.02))

    def mark(d):
        nonlocal t
        L.set(0, 0, t)
        t += d
        L.set(0, 1, t)

    for j in range(k):
        cmd = rng.getrandbits(8)
        start = t
        mark(16 * u)
        t += 8 * u
        for byte in (addr, addr ^ 0xFF, cmd, cmd ^ 0xFF):
            for i in range(8):
                mark(u)
                t += (3 if byte >> i & 1 else 1) * u
        mark(u)
        msgs.append({"address": addr, "command": cmd, "repeat": False})
        for _ in range(rng.choice([0, 0, 2])):
            t = start + 192 * u
            start = t
            mark(16 * u)
            t += 4 * u
            mark(u)
            msgs.append({"repeat": True})
        t = start + 192 * u + rng.uniform(0.05, 0.4)
    vals = L.sample(rate, t, rng)
    return vals, msgs


# ---------------------------------------------------------------- 1-Wire (master + DS18B20)

def crc8_maxim(data):
    crc = 0
    for byte in data:
        for _ in range(8):
            mix = (crc ^ byte) & 1
            crc >>= 1
            if mix:
                crc ^= 0x8C
            byte >>= 1
    return crc


def gen_onewire(rng, rate):
    rom = [0x28] + [rng.getrandbits(8) for _ in range(6)]
    rom.append(crc8_maxim(rom))
    pad = [rng.getrandbits(8) for _ in range(8)]
    pad.append(crc8_maxim(pad))
    L, t = Lines(1, [1]), 0.001
    msgs = []

    def low(d):
        nonlocal t
        L.set(0, 0, t)
        t += d
        L.set(0, 1, t)

    def reset():
        nonlocal t
        low(rng.uniform(490e-6, 520e-6))
        w, p = rng.uniform(15e-6, 60e-6), rng.uniform(60e-6, 240e-6)
        t += w
        low(p)
        t += 500e-6 - w - p
        msgs.append({"reset": True, "presence": True})

    def byte(b, read=False):
        nonlocal t
        for i in range(8):
            bit = b >> i & 1
            if bit:
                low(rng.uniform(2e-6, 6e-6) if not read else rng.uniform(2e-6, 4e-6))
                t += 60e-6
            else:
                low(rng.uniform(60e-6, 75e-6) if not read else rng.uniform(25e-6, 45e-6))
                t += 10e-6 if not read else 40e-6
            t += 2e-6
        msgs.append({"byte": b})

    reset()
    byte(0x33)
    for b in rom:
        byte(b, read=True)
    reset()
    byte(0xCC)
    byte(0x44)
    t += 0.01
    reset()
    byte(0xCC)
    byte(0xBE)
    for b in pad:
        byte(b, read=True)
    vals = L.sample(rate, t + 0.002, rng)
    return vals, msgs


# ---------------------------------------------------------------- UART 8N1 (test device only: the receive round's example hand-in)

def gen_uart(rng, rate, baud=115200, k=12):
    msgs = [rng.getrandbits(8) for _ in range(k)]
    L, t = Lines(1, [1]), 0.0003
    tb = 1.0 / (baud * (1 + rng.uniform(-0.01, 0.01)))
    for b in msgs:
        for bit in [0] + [b >> i & 1 for i in range(8)] + [1]:
            L.set(0, bit, t)
            t += tb
        t += rng.choice([0, tb, rng.uniform(1e-4, 3e-3)])
    vals = L.sample(rate, t + 0.0005, rng)
    return vals, msgs


GEN = {"can": gen_can, "ps2": gen_ps2, "spi": gen_spi, "nec": gen_nec, "onewire": gen_onewire,
       "uart": gen_uart}


def make(device, out, seed=1, rate=None, **kw):
    """Write a synthetic recording for `device` (devices.DEVICES) to out
    (.sr + .json + .truth.json); return (Signal, messages)."""
    import devices
    d = devices.DEVICES[device]
    rng = random.Random(f"synthetic-{device}-{seed}")
    rate = int(rate or d["rates"][0])
    vals, msgs = GEN[d["protocol"]](rng, rate, **kw)
    chans = [f"D{k + 2}" for k in range(len(d["lines"]))]
    sig = srfile.Signal.from_samples(rate, vals, chans)
    srfile.write_sr(out, sig)
    meta = dict(device=device, synthetic=True, seed=seed, channels=chans, samplerate=rate,
                samples_in_file=sig.n, truncated=False,
                lines=[dict(signal=s, sigrok_channel=c) for s, c in zip(d["lines"], chans)],
                sr_file=os.path.basename(out), sr_sha256=srfile.sha256(out))
    base = os.path.splitext(out)[0]
    with open(base + ".json", "w") as f:
        json.dump(meta, f, indent=1)
    with open(base + ".truth.json", "w") as f:
        json.dump(msgs, f)
    return sig, msgs


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("device")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--rate", type=float)
    a = ap.parse_args()
    s, m = make(a.device, a.out, a.seed, a.rate)
    print(f"{a.out}: {s.n:,} samples at {s.rate:,} Hz, {len(s.starts):,} runs, {len(m)} messages")
