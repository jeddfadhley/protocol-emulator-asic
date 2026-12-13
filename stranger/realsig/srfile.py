"""Sigrok session files (.sr) as run lists, for the real-signal round.

A recording from the lab (sigrok-cli with the raspberrypi-pico driver on
the XIAO: channels D2..D5, one bit each, unitsize 1, the samples split
over logic-1-1, logic-1-2, ... chunks) is read into a `Signal`: the sample
rate, the total number of samples, the channel names and the run list
(the sample index where the value of the chosen channels changes, and the
new value; bit i of a value is channel i of the requested order). Nothing
is decoded. A 20 s recording at 1 MHz is 20 M samples; it is read chunk by
chunk with numpy and never held as one Python list.

`write_sr` writes the same format (used for the synthetic test recordings
only: the tooling is tested on recordings it made itself, never on a
sealed one).
"""
import configparser
import hashlib
import re
import zipfile

import numpy as np

_DT = {1: np.uint8, 2: np.uint16, 4: np.uint32, 8: np.uint64}


class Signal:
    """rate (Hz), n (samples), names (the lines, bit i = names[i]),
    starts (np.int64, first is 0, strictly increasing), values (np.int64)."""

    def __init__(self, rate, n, names, starts, values):
        self.rate, self.n, self.names = int(rate), int(n), list(names)
        self.starts = np.asarray(starts, dtype=np.int64)
        self.values = np.asarray(values, dtype=np.int64)
        if not len(self.starts) or self.starts[0] != 0:
            raise ValueError("a signal starts at sample 0")
        if len(self.starts) != len(self.values) or np.any(np.diff(self.starts) <= 0):
            raise ValueError("starts must increase and match values")
        if self.starts[-1] >= self.n:
            raise ValueError("a run starts past the end")

    def lengths(self):
        return np.diff(np.append(self.starts, self.n))

    def edges(self, line):
        """Sample indices where line `line` changes (its first value excluded)."""
        bits = (self.values >> line) & 1
        return self.starts[1:][np.diff(bits) != 0]

    def level0(self, line):
        return int(self.values[0] >> line & 1)

    def samples(self):
        """The whole signal, one value per sample (small signals only: tests)."""
        return np.repeat(self.values, self.lengths())

    @classmethod
    def from_samples(cls, rate, samples, names):
        s = np.asarray(samples, dtype=np.int64)
        idx = np.concatenate(([0], np.nonzero(np.diff(s))[0] + 1))
        return cls(rate, len(s), names, idx, s[idx])


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def read_meta(path):
    """(samplerate, unitsize, {name: bit}, chunk names in order)."""
    with zipfile.ZipFile(path) as z:
        text = z.read("metadata").decode("utf-8", "replace")
        names = z.namelist()
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.read_string(text)
    dev = cp["device 1"]
    rate = _rate(dev["samplerate"])
    us = int(dev.get("unitsize", "1"))
    probes = {}
    for k, v in dev.items():
        m = re.fullmatch(r"probe(\d+)", k)
        if m:
            probes[v.strip()] = int(m.group(1)) - 1
    cap = dev.get("capturefile", "logic-1")
    chunks = sorted((n for n in names if n == cap or n.startswith(cap + "-")),
                    key=lambda n: int(n.rsplit("-", 1)[1]) if n != cap else 0)
    return rate, us, probes, chunks


def _rate(s):
    m = re.match(r"\s*([\d.]+)\s*([kKmMgG]?)", s)
    mult = {"": 1, "k": 1e3, "m": 1e6, "g": 1e9}[m.group(2).lower()]
    return int(round(float(m.group(1)) * mult))


def read_sr(path, channels):
    """The recording's `channels` (names, e.g. ["D2", "D3"]) as a Signal."""
    rate, us, probes, chunks = read_meta(path)
    missing = [c for c in channels if c not in probes]
    if missing:
        raise KeyError(f"{path}: no channel {missing} (has {sorted(probes)})")
    starts, values, n, last = [], [], 0, None
    with zipfile.ZipFile(path) as z:
        for name in chunks:
            raw = z.read(name)
            raw = raw[:len(raw) - len(raw) % us]
            if not raw:
                continue
            w = np.frombuffer(raw, dtype=_DT[us]).astype(np.int64)
            v = np.zeros(len(w), dtype=np.int64)
            for i, c in enumerate(channels):
                v |= ((w >> probes[c]) & 1) << i
            ch = np.nonzero(np.diff(v))[0] + 1
            if last is None or v[0] != last:
                starts.append(np.array([n], dtype=np.int64))
                values.append(v[:1])
            starts.append(ch + n)
            values.append(v[ch])
            last = int(v[-1])
            n += len(v)
    if n == 0:
        raise ValueError(f"{path}: no samples")
    return Signal(rate, n, channels, np.concatenate(starts), np.concatenate(values))


def write_sr(path, sig, chunk_samples=1 << 22, names=None):
    """Write `sig` as srzip v2 with unitsize 1, probes named names (default
    sig.names), split into chunks as sigrok-cli does."""
    names = list(names or sig.names)
    if len(names) > 8:
        raise ValueError("unitsize 1 holds 8 channels")
    meta = ["[global]", "sigrok version=0.6.0-git", "", "[device 1]", "capturefile=logic-1",
            f"total probes={len(names)}", f"samplerate={_rate_text(sig.rate)}", "total analog=0"]
    meta += [f"probe{k + 1}={nm}" for k, nm in enumerate(names)]
    meta += ["unitsize=1", ""]
    data = sig.samples().astype(np.uint8)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("version", "2")
        z.writestr("metadata", "\n".join(meta))
        for k, i in enumerate(range(0, len(data), chunk_samples)):
            z.writestr(f"logic-1-{k + 1}", data[i:i + chunk_samples].tobytes())


def _rate_text(r):
    for unit, mult in (("MHz", 10**6), ("kHz", 10**3)):
        if r % mult == 0:
            return f"{r // mult} {unit}"
    return f"{r} Hz"
