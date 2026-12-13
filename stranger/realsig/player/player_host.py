"""FPGA replay: a Raspberry Pi Pico plays a recording into Chronium's
input pins on the Basys 3 (Pmod JC1..JC4), at the recorded timing.

Why an external player: the Basys 3 keeps the locked bitstream (the
Chronium image of every board run since 9 Dec) untouched; a player in the
FPGA fabric would make a different image. The Pico's PIO times each run in
whole cycles of its 200 MHz clock, so a run of s samples at rate R lasts
exactly s * (200 MHz / R) cycles (40, 100, 200, 400 cycles per sample at
5, 2, 1, 0.5 MHz).

Error budget (edge to edge, on the Basys 3's JC pins, then inside the chip):

| source                                   | size                                   |
|------------------------------------------|----------------------------------------|
| run length in the player                 | 0: whole PIO cycles, no rounding       |
| player vs Basys 3 crystals (Pico 12 MHz, | <= 100 ppm of the interval (0.2 ns per |
|  Basys 3 100 MHz; datasheet tolerances    |  2 us CAN bit; 11 us over a 108 ms NEC |
|  to be read off the parts, 50 ppm each)   |  repeat period)                        |
| pin-to-pin skew (one PIO `out` sets all   | < 2 ns (same cycle; < 20 cm wires)     |
|  pins in the same cycle)                  |                                        |
| Chronium's input synchroniser (50 MHz)    | each edge lands on the next clock: 0 to|
|                                          |  1 clock (20 ns), random alignment     |
| reloads between chunks                   | only inside idle gaps of at least G:   |
|                                          |  the gap gets longer, nothing else     |
Total: every edge within 1 chip clock + 100 ppm of the interval from the
previous edge, the same class as the model's phase sweep. The model's own
quantisation (the recorded sample period) is in the recording, so both
replays carry it identically.

Proof per run: the XIAO (sigrok-pico, its own crystal) records the JC pins
during the FPGA run as a witness; `witness` compares it edge by edge with
the plan (counts per line equal; each interval within 2 witness samples +
100 ppm).

    python3 stranger/realsig/player/player_host.py plan REC.sr --device D [--max-words 32768]
    python3 stranger/realsig/player/player_host.py verify REC.sr --device D
    python3 stranger/realsig/player/player_host.py play REC.sr --device D --port /dev/cu.usbmodemXXXX
    python3 stranger/realsig/player/player_host.py witness WITNESS.sr REC.sr --device D [--channels D2,D3]
"""
import argparse
import os
import struct
import sys
import time
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import devices                                  # noqa: E402
import replay                                   # noqa: E402
import srfile                                   # noqa: E402

SYSCLK = 200_000_000
OVERHEAD = 3            # cycles of the PIO loop outside the x+1 jumps (out, out); checked on hardware
MAX_WORDS = 32 * 1024


def cycles_per_sample(rate):
    if SYSCLK % rate:
        raise ValueError(f"{rate} Hz does not divide {SYSCLK} Hz")
    return SYSCLK // rate


def encode(sig, n_lines):
    """Words for the player: one per run (long runs split into several words
    of the same level). Every word lasts exactly (x + OVERHEAD) cycles."""
    q = cycles_per_sample(sig.rate)
    xbits = 32 - n_lines
    xmax = (1 << xbits) - 1
    words = []
    for v, ln in zip(sig.values.tolist(), sig.lengths().tolist()):
        cyc = q * ln
        while cyc:
            take = cyc if cyc - OVERHEAD <= xmax else xmax + OVERHEAD
            if cyc - take and cyc - take < OVERHEAD + 1:      # never leave a tail shorter than a word
                take -= OVERHEAD + 1
            words.append(((take - OVERHEAD) << n_lines) | v)
            cyc -= take
    return np.array(words, dtype=np.uint32)


def decode(words, n_lines):
    """What the PIO program does with `words`: (level, cycles) per word."""
    w = words.astype(np.int64)
    return w & ((1 << n_lines) - 1), (w >> n_lines) + OVERHEAD


def verify(sig, words, n_lines):
    """The decoded player output must equal the signal exactly, in PIO cycles."""
    lv, cyc = decode(words, n_lines)
    q = cycles_per_sample(sig.rate)
    ends = np.cumsum(cyc)
    starts = np.concatenate(([0], ends[:-1]))
    keep = np.concatenate(([True], lv[1:] != lv[:-1]))          # merge split runs
    got_starts, got_vals = starts[keep], lv[keep]
    ok = (np.array_equal(got_vals, sig.values) and np.array_equal(got_starts, sig.starts * q)
          and int(ends[-1]) == sig.n * q)
    return ok


def chunks(sig, device, n_lines, max_words=MAX_WORDS):
    """Split the (gap-shortened) signal into chunks that fit the player's
    RAM. A chunk may end only with a run of at least G (an idle gap), so a
    reload only ever lengthens an idle gap. Returns [(first run, end run)]
    or raises if a stretch without such a gap does not fit."""
    g = devices.gap_samples(device, sig.rate)
    lengths = sig.lengths()
    xmax = (1 << (32 - n_lines)) - 1
    q = cycles_per_sample(sig.rate)
    words_of = np.maximum(1, np.ceil((q * lengths) / (xmax + OVERHEAD)).astype(np.int64))
    out, a, used, last_gap = [], 0, 0, None
    for i, w in enumerate(words_of.tolist()):
        if used + w > max_words:
            if last_gap is None:
                raise ValueError(f"runs {a}..{i}: {used + w} words with no idle gap of {g} samples to reload in")
            out.append((a, last_gap + 1))
            a = last_gap + 1
            used = int(words_of[a:i].sum())
            last_gap = None
        used += w
        if lengths[i] >= g and i + 1 < len(lengths):
            last_gap = i
    out.append((a, len(lengths)))
    return out


def plan(sr, device, max_words=MAX_WORDS):
    d = devices.DEVICES[device]
    n = len(d["rx_lines"])
    sig = replay.rx_signal(sr, device)
    cs, cuts = replay.compress_gaps(sig, devices.gap_samples(device, sig.rate))
    words = encode(cs, n)
    ch = chunks(cs, device, n, max_words)
    return dict(signal=cs, n_lines=n, words=words, chunks=ch, cuts=cuts,
                ok=verify(cs, words, n))


class Player:
    """The Pico running pico_player.py, over its USB serial port."""

    def __init__(self, port):
        import serial
        self.s = serial.Serial(port, 115200, timeout=10)
        self.s.reset_input_buffer()
        self.s.write(b"I")
        self.ident = self.s.readline().decode().split()
        if not self.ident or self.ident[0] != "RSP1" or int(self.ident[1]) != SYSCLK:
            raise RuntimeError(f"not the player, or another clock: {self.ident}")

    def load(self, words, n_lines, first):
        raw = words.astype("<u4").tobytes()
        self.s.write(b"L" + struct.pack("<BBI", n_lines, first, len(words)) + raw)
        r = self.s.read(5)
        if r[:1] != b"K" or struct.unpack("<I", r[1:])[0] != zlib.crc32(raw):
            raise RuntimeError(f"load failed: {r!r}")

    def go(self, timeout):
        self.s.timeout = timeout
        self.s.write(b"G")
        r = self.s.read(6)
        if r[:1] != b"D":
            raise RuntimeError(f"play failed: {r!r}")
        stall, us = struct.unpack("<BI", r[1:])
        return bool(stall), us


def play(sr, device, port, between=None):
    """Play the whole recording, chunk by chunk (no hand-in: a bench check
    with the witness). `between` is called after each chunk."""
    p = plan(sr, device)
    if not p["ok"]:
        raise SystemExit("encoding does not reproduce the signal: not played")
    pl = Player(port)
    cs, n = p["signal"], p["n_lines"]
    log = []
    for a, b in p["chunks"]:
        sub = srfile.Signal(cs.rate, int(cs.starts[b] if b < len(cs.starts) else cs.n) - int(cs.starts[a]),
                            cs.names, cs.starts[a:b] - cs.starts[a], cs.values[a:b])
        w = encode(sub, n)
        t0 = time.time()
        pl.load(w, n, int(sub.values[0]))
        stall, us = pl.go(timeout=sub.n / cs.rate + 5)
        log.append(dict(runs=(a, b), words=len(w), load_s=round(time.time() - t0, 3), play_us=us, stall=stall))
        if between:
            between(log[-1])
    return log


def witness_compare(witness_sr, sr, device, channels=None, ppm=100):
    """The XIAO's recording of the JC pins against the plan: same edge
    count per line; every interval between consecutive edges of a line
    within 2 witness samples + ppm, except intervals that contain a reload
    (idle gaps of at least G, which may be longer)."""
    d = devices.DEVICES[device]
    n = len(d["rx_lines"])
    cs = plan(sr, device)["signal"]
    chans = channels or [f"D{k + 2}" for k in range(n)]
    w = srfile.read_sr(witness_sr, chans)
    g = devices.gap_samples(device, cs.rate) / cs.rate
    res = []
    for k in range(n):
        want = cs.edges(k) / cs.rate
        got = w.edges(k) / w.rate
        if len(want) != len(got):
            res.append((k, False, f"{len(got)} edges witnessed, {len(want)} planned"))
            continue
        dw, dg = np.diff(want), np.diff(got)
        tol = 2 / w.rate + dw * ppm * 1e-6
        bad = (np.abs(dg - dw) > tol) & ~((dw >= g - 1e-12) & (dg >= dw - tol))
        res.append((k, not bad.any(), f"{int(bad.sum())} intervals out of tolerance of {len(dw)}"))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "verify", "play"):
        c = sub.add_parser(name)
        c.add_argument("sr")
        c.add_argument("--device", required=True)
        c.add_argument("--max-words", type=int, default=MAX_WORDS)
        if name == "play":
            c.add_argument("--port", required=True)
    c = sub.add_parser("witness")
    c.add_argument("witness")
    c.add_argument("sr")
    c.add_argument("--device", required=True)
    c.add_argument("--channels")
    a = ap.parse_args(argv)
    if a.cmd == "witness":
        res = witness_compare(a.witness, a.sr, a.device, a.channels.split(",") if a.channels else None)
        for k, ok, det in res:
            print(f"line {k}: {'OK' if ok else 'FAIL'} {det}")
        return 0 if all(ok for _, ok, _ in res) else 1
    if a.cmd == "play":
        for e in play(a.sr, a.device, a.port, between=print):
            pass
        return 0
    try:
        p = plan(a.sr, a.device, a.max_words)
    except ValueError as e:
        print(f"{a.sr}: does not fit the player's RAM in chunks: {e} (needs the streaming player)")
        return 2
    cs = p["signal"]
    print(f"{a.sr}: {len(cs.starts):,} runs -> {len(p['words']):,} words, {len(p['chunks'])} chunk(s) of at most "
          f"{a.max_words:,} words; {cycles_per_sample(cs.rate)} PIO cycles per sample; "
          f"encoding reproduces the signal exactly: {'yes' if p['ok'] else 'NO'}")
    return 0 if p["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
