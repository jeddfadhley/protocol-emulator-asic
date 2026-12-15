"""Readers for logic-analyser captures in formats other than sigrok .sr
(round 6 data hunt, R6_DATA.md). Every reader is written here from a format
description; nothing from a downloaded capture is ever executed or imported,
and the files are only opened as data (zip / text / binary).

    read(path, max_edges=None) -> Capture

Capture: rate (Hz; edge positions are integer "samples" at this rate),
names {channel: name}, edges {channel: (level before the first edge,
np.int64 array of edge positions)}. Channels are 0-based integers.

Formats:
  .sr         sigrok session (zip: metadata + logic-1[-N]): sigrok_dumps.
  .dsl        DSView session (DSLogic; a libsigrok fork): zip with an ini
              `header` ([header] samplerate, total samples, total blocks,
              probeN = name; N 0-based) and one member `L-<probe>/<block>`
              per probe and block holding that probe's samples, one bit per
              sample, least significant bit first (checked on real files:
              the other bit order breaks every run at byte boundaries).
  .vcd        Value Change Dump (IEEE 1364 section 18): $timescale, scalar
              $var wires, #time and 0/1 value changes (x / z ignored).
              rate = 1 / timescale.
  .csv/.txt   timing exports: Saleae Logic 1 ("Time[s], Channel 0, ...")
              and Logic 2 ("Time [s],Channel 0,...") digital exports (one row
              per change: time in seconds, then every channel's level),
              DSView ("Time(s),..."), and sigrok's CSV output (";" comments
              with the samplerate, one row per sample, no time column).
              Times in seconds are put on a 1 GHz grid (1 ns).
  .bin        Saleae Logic 2 digital binary export, versions 0 and 1 (Saleae
              support article "Binary Export Format - Logic 2" and its 2025
              update): "<SALEAE>", int32 version, int32 type (0 = digital);
              v0: uint32 initial state, double begin, double end, uint64 n,
              n doubles (transition times, s); v1: uint64 chunk count, then
              per chunk uint32 initial state, double sample rate, double
              begin, double end, uint64 n, n doubles. Little endian. One file
              is one channel; read_saleae_bins() groups a directory of them.

  .sal        Saleae Logic 2 session: see read_sal (an MIT-licensed reverse-
              engineering note plus a check against Saleae's own export).

Not supported (no documented or openly licensed description of the format
was found; see R6_DATA.md): Saleae Logic 1 .logicdata.
"""

import collections
import configparser
import io
import os
import re
import struct
import zipfile

import numpy as np

from . import sigrok_dumps as S

NS = 1e9                       # time-in-seconds formats: 1 ns grid


class Unsupported(ValueError):
    pass


class Capture:
    def __init__(self, rate, names, edges, fmt):
        self.rate, self.names, self.edges, self.fmt = float(rate), dict(names), dict(edges), fmt

    def __repr__(self):
        return (f"Capture({self.fmt}, {self.rate:g} Hz, " +
                ", ".join(f"{c}:{self.names.get(c)} {len(e[1])}" for c, e in sorted(self.edges.items())) + ")")


def _cap(a, max_edges):
    a = np.asarray(a, dtype=np.int64)
    return a if max_edges is None else a[:max_edges]


def _from_levels(levels, max_edges=None):
    """(level before the first edge, edge sample indices) of a 0/1 array."""
    lv = np.asarray(levels, dtype=np.int8)
    if len(lv) == 0:
        return None, np.zeros(0, np.int64)
    idx = np.nonzero(np.diff(lv))[0] + 1
    return int(lv[0]), _cap(idx, max_edges)


# ----- sigrok .sr -----

def read_sr(path, max_edges=None):
    old = S.WIDE_UNITS
    S.WIDE_UNITS = True
    try:
        rate, unit, probes, members = S.read_meta(path)
        chans = sorted(probes) or [0]
        rate_, ed = S.edges(path, chans, max_edges=max_edges or 10 ** 9)
    finally:
        S.WIDE_UNITS = old
    return Capture(rate, probes, {c: (ed[c][0], _cap(ed[c][1], max_edges)) for c in chans}, "sr")


# ----- DSView .dsl -----

def read_dsl(path, max_edges=None, chans=None):
    with zipfile.ZipFile(path) as z:
        cp = configparser.ConfigParser(strict=False, interpolation=None)
        cp.read_string(z.read("header").decode("utf-8", "replace"))
        h = cp["header"]
        rate = S._rate(h.get("samplerate", "0 Hz"))
        total = int(h.get("total samples", "0"))
        blocks = int(h.get("total blocks", "1"))
        names = {}
        for k, v in h.items():
            m = re.fullmatch(r"probe\s*(\d+)", k)
            if m:
                names[int(m.group(1))] = v.strip()
        members = set(z.namelist())
        edges = {}
        for c in sorted(names):
            if chans is not None and c not in chans:
                continue
            if any(f"L-{c}/{b}" not in members for b in range(blocks)):
                continue
            l0, found, base, prev = None, [], 0, None
            for b in range(blocks):                  # block by block; stop once max_edges are found
                bits = np.unpackbits(np.frombuffer(z.read(f"L-{c}/{b}"), np.uint8), bitorder="little")
                if total:
                    bits = bits[:max(0, total - base)]
                if len(bits) == 0:
                    break
                if l0 is None:
                    l0, prev = int(bits[0]), int(bits[0])
                lv = np.concatenate(([prev], bits)).astype(np.int8)
                found.append(np.nonzero(np.diff(lv))[0] + base)
                prev, base = int(bits[-1]), base + len(bits)
                if max_edges is not None and sum(len(x) for x in found) >= max_edges:
                    break
            if l0 is not None:
                edges[c] = (l0, _cap(np.concatenate(found) if found else [], max_edges))
    if not rate:
        raise ValueError("no samplerate")
    return Capture(rate, {c: n for c, n in names.items() if c in edges}, edges, "dsl")


# ----- VCD -----

_TS = {"s": 1.0, "ms": 1e-3, "us": 1e-6, "ns": 1e-9, "ps": 1e-12, "fs": 1e-15}


def read_vcd(path, max_edges=None):
    with open(path, "r", errors="replace") as f:
        text = f.read()
    head, sep, body = text.partition("$enddefinitions")
    if not sep:
        raise ValueError("no $enddefinitions")
    m = re.search(r"\$timescale\s+(\d+)\s*([a-z]+)\s*\$end", head)
    unit = int(m.group(1)) * _TS[m.group(2)] if m else 1e-9
    ids, names = {}, {}
    for m in re.finditer(r"\$var\s+\w+\s+(\d+)\s+(\S+)\s+(.+?)\s*\$end", head):
        if int(m.group(1)) != 1 or m.group(2) in ids:
            continue
        c = len(ids)
        ids[m.group(2)] = c
        names[c] = m.group(3).split()[0]
    body = body.split("$end", 1)[1] if "$end" in body[:64] else body
    t = 0
    lv = {c: None for c in names}
    lv0 = {c: None for c in names}
    ed = {c: [] for c in names}
    t0 = None
    for tok in body.split():
        ch = tok[0]
        if ch == "#":
            t = int(tok[1:])
            if t0 is None:
                t0 = t
        elif ch in "01" and tok[1:] in ids:
            c, v = ids[tok[1:]], int(ch)
            if lv[c] is None:
                lv[c] = lv0[c] = v
            elif v != lv[c]:
                lv[c] = v
                if max_edges is None or len(ed[c]) < max_edges:
                    ed[c].append(t - (t0 or 0))
    edges = {c: (lv0[c], np.asarray(ed[c], np.int64)) for c in names if lv0[c] is not None}
    return Capture(1.0 / unit, names, edges, "vcd")


# ----- CSV timing exports -----

_RATE_RX = re.compile(r"(?i)sample ?rate[^0-9]*([\d.]+\s*[kKmMgG]?Hz)")


def read_csv(path, max_edges=None):
    with open(path, "r", errors="replace") as f:
        lines = f.read().splitlines()
    rate, i = None, 0
    while i < len(lines) and (lines[i].startswith((";", "#")) or not lines[i].strip()):   # '#': Digilent WaveForms
        m = _RATE_RX.search(lines[i])
        if m:
            rate = S._rate(m.group(1))
        i += 1
    if i >= len(lines):
        raise ValueError("empty")
    sepc = "," if lines[i].count(",") >= lines[i].count(";") else ";"
    hdr = [h.strip().strip('"') for h in lines[i].split(sepc)]
    timecol = bool(re.match(r"(?i)^time\s*(\[s\]|\(s\)|s)?$", hdr[0]) or re.match(r"(?i)^time", hdr[0]))
    rows = []
    for ln in lines[i + 1:]:
        if not ln.strip() or ln.startswith((";", "#")):
            continue
        rows.append([x.strip().strip('"') for x in ln.split(sepc)])
    if not rows:
        raise ValueError("no rows")
    first = 1 if timecol else 0
    names = {c: hdr[c + first] for c in range(len(hdr) - first)}
    try:
        lv = np.array([[int(float(x)) for x in r[first:len(hdr)]] for r in rows], dtype=np.int64)
    except ValueError:
        raise Unsupported("non-numeric levels (decoded export?)")
    if lv.size == 0 or not np.isin(lv, (0, 1)).all():
        raise Unsupported("levels are not 0/1 (analog or decoded export)")
    if timecol:
        if re.match(r"\d{4}-\d\d-\d\dT", rows[0][0]):      # Logic 2 "absolute time" export
            t = np.array([np.datetime64(r[0].split("+")[0].rstrip("Z"), "ns") for r in rows])
            s = (t - t[0]).astype(np.int64)
        else:
            t = np.array([float(r[0]) for r in rows])
            s = np.round((t - t[0]) * NS).astype(np.int64)
        edges = {}
        for c in names:
            col = lv[:, c]
            d = np.nonzero(np.diff(col))[0] + 1
            edges[c] = (int(col[0]), _cap(s[d], max_edges))
        return Capture(NS, names, edges, "csv")
    if not rate:
        raise ValueError("per-sample CSV without a samplerate")
    return Capture(rate, names, {c: _from_levels(lv[:, c], max_edges) for c in names}, "csv")


# ----- Saleae Logic 2 binary export (documented) -----

def read_saleae_bin(path):
    """(initial level, transition times in s, begin time) of one digital
    channel file (versions 0 and 1; chunks of v1 are concatenated)."""
    with open(path, "rb") as f:
        b = f.read()
    if b[:8] != b"<SALEAE>":
        raise ValueError("not a Saleae binary export")
    ver, typ = struct.unpack_from("<ii", b, 8)
    if typ != 0:
        raise Unsupported(f"type {typ} (0 = digital is documented)")
    if ver == 0:
        init, begin, end, n = struct.unpack_from("<IddQ", b, 16)
        t = np.frombuffer(b, "<f8", n, 44)
        return int(init), t, begin
    if ver == 1:
        (nch,) = struct.unpack_from("<Q", b, 16)
        off, init0, begin0, ts = 24, None, None, []
        for _ in range(nch):
            init, sr, begin, end, n = struct.unpack_from("<IdddQ", b, off)
            off += 36
            ts.append(np.frombuffer(b, "<f8", n, off))
            off += 8 * n
            if init0 is None:
                init0, begin0 = int(init), begin
        return init0, (np.concatenate(ts) if ts else np.zeros(0)), begin0
    raise Unsupported(f"version {ver}")


def read_saleae_bins(paths, names=None, max_edges=None):
    chans = {}
    t0 = None
    for c, p in enumerate(paths):
        init, t, begin = read_saleae_bin(p)
        chans[c] = (init, t)
        t0 = begin if t0 is None else min(t0, begin)
    edges = {c: (init, _cap(np.round((t - t0) * NS), max_edges)) for c, (init, t) in chans.items()}
    nm = names or {c: os.path.basename(p) for c, p in enumerate(paths)}
    return Capture(NS, nm, edges, "saleae-bin")


# ----- Saleae Logic 2 .sal (zip: meta.json + digital-N.bin, "<SALEAE>" type 100) -----
# Reference: nemanjan00/sigrok2sal SAL_FORMAT.md (MIT; reverse-engineered
# from Logic 2.4.44): a digital channel is a list of chunks, each a
# run-length stream of varints (N - 1 < 0x40: one byte; else 0x40 | top
# bits, 0x80 | 7 bits ..., last byte 7 bits); the level alternates from the
# chunk's starting level. File header (all versions seen, 1-4): 0x10 u8,
# 0x11 double sample rate, 0x19 u64 start time (ms), 0x21 double, 0x29 two
# optional<u64> (u8 flag [+ u64]), then u64 chunk count. Chunk framing:
#   versions 2-4 (as the note): u64 start sample, u64 end sample, u16
#     starting level, u64 n bytes, the varints; chunks back to back.
#   version 1 (older Logic 2; read from Saleae's own test capture,
#     saleae/logic2-automation cap1.sal, Apache-2.0, against its CSV and
#     binary exports): u64 start, u64 end, u64 length, u64 rate, u64, u64 n
#     bytes, the varints, then a seek index: u64 k and k entries (u64
#     sample, u64 byte offset into the varints, u32 level there); entry 0 is
#     the chunk start (its level = the starting level).
# Checked per file (any failure rejects it): runs sum to each chunk's
# length, chunks are contiguous, levels are 0/1, and every v1 seek entry
# agrees with the decoded stream (sample position and level).
# A chunk boundary is an edge when the new chunk's level differs from the
# last run's. cap1.sal (v1) and the nandgate/EventOS captures (v3) decode to
# exactly the edges of their CSV exports (tests/test_nn.py checks a
# synthetic v1 and v3 file).

def _sal_vint(b, o):
    x = b[o]
    if x < 0x40:
        return x + 1, o + 1
    if x & 0xC0 != 0x40:
        raise ValueError("bad varint")
    v, o = x & 0x3F, o + 1
    while True:
        x = b[o]
        v, o = (v << 7) | (x & 0x7F), o + 1
        if not x & 0x80:
            return v + 1, o


def _sal_digital(b, max_edges=None):
    """(rate, level at the first sample, edge sample indices, first sample)
    of one digital-N.bin."""
    if b[:8] != b"<SALEAE>":
        raise ValueError("not a Saleae binary")
    ver, typ = struct.unpack_from("<ii", b, 8)
    if typ != 100 or ver not in (1, 2, 3, 4):
        raise Unsupported(f".sal member version {ver} type {typ}")
    (rate,) = struct.unpack_from("<d", b, 0x11)
    o = 0x29
    for _ in range(2):
        o += 9 if b[o] else 1
    (nch,) = struct.unpack_from("<Q", b, o)
    o += 8
    edges, lvl0, first, prev_end, prev_lvl = [], None, None, None, None
    for k in range(nch):
        if ver == 1:
            s, e, n, r, _, nb = struct.unpack_from("<6Q", b, o)
            if e - s != n:
                raise ValueError("chunk length")
            o += 48
        else:
            s, e = struct.unpack_from("<QQ", b, o)
            (lvl,) = struct.unpack_from("<H", b, o + 16)
            (nb,) = struct.unpack_from("<Q", b, o + 18)
            o += 26
        if prev_end is not None and s != prev_end:
            raise ValueError("chunks not contiguous")
        q, pos, marks = o, s, {}
        lv_runs = []
        while q < o + nb:
            marks[q - o] = (pos, len(lv_runs))
            v, q = _sal_vint(b, q)
            lv_runs.append(pos)
            pos += v
        if q != o + nb or pos != e:
            raise ValueError("chunk runs do not sum to its length")
        o += nb
        if ver == 1:
            (kk,) = struct.unpack_from("<Q", b, o)
            ents = [struct.unpack_from("<QQI", b, o + 8 + 20 * i) for i in range(kk)]
            o += 8 + 20 * kk
            if not ents:
                raise ValueError("no seek index")
            lvl = ents[0][2]
            for es, eb, el in ents:
                if eb not in marks:
                    raise ValueError("seek entry off the stream")
                mp, mi = marks[eb]
                if (es != mp and es != mp - s) or el != lvl ^ (mi & 1):
                    raise ValueError("seek entry disagrees with the stream")
        if lvl not in (0, 1):
            raise ValueError("chunk level")
        if k == 0:
            lvl0, first = lvl, s
        elif lvl != prev_lvl:
            edges.append(s)                       # a transition on the chunk boundary
        edges.extend(lv_runs[1:])
        prev_end, prev_lvl = e, lvl ^ ((len(lv_runs) - 1) & 1)
        if max_edges is not None and len(edges) >= max_edges:
            break
    return rate, lvl0, np.asarray(edges, np.int64), first


def read_sal(path, max_edges=None, chans=None):
    import json
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read("meta.json"))
        files = [(d.get("index", d.get("deviceChannel")), d["file"].lstrip("./"))
                 for d in meta.get("binData", []) if d.get("type") == "Digital"]
        names = {}
        for row in meta.get("data", {}).get("rowsSettings", []) or []:
            if not isinstance(row, dict):
                continue
            ch = row.get("channel") if isinstance(row.get("channel"), dict) else row
            if ch.get("type") == "Digital":
                i = ch.get("deviceChannel", ch.get("index"))
                if i is not None:
                    names.setdefault(i, row.get("name") or f"Channel {i}")
        roles = sal_analyzers(meta)
        rate0, edges, raw = None, {}, {}
        for idx, f in files:
            if chans is not None and idx not in chans:
                continue
            rate, l0, e, first = _sal_digital(z.read(f), max_edges)
            if rate0 is not None and rate != rate0:
                raise ValueError("channels at different rates")
            rate0 = rate
            raw[idx] = (l0, e, first)
        t0 = min((x[2] for x in raw.values() if x[2] is not None), default=0)
        for idx, (l0, e, first) in raw.items():
            if l0 is not None:
                edges[idx] = (l0, _cap(e - t0, max_edges))
    cap = Capture(rate0 or 0, {c: names.get(c, f"Channel {c}") for c in edges}, edges, "sal")
    cap.roles = roles
    return cap


def sal_analyzers(meta):
    """[(analyzer name, {setting title: channel})] from a .sal meta.json: the
    protocol decoders the capture's author attached (label evidence)."""
    out = []
    for a in meta.get("data", {}).get("analyzers", []) or []:
        ch = {}
        for st in a.get("settings", []) or []:
            v = st.get("setting", {})
            if v.get("type") == "Channel" and isinstance(v.get("value"), int) and v["value"] >= 0:
                ch[st.get("title")] = v["value"]
        out.append((a.get("type") or a.get("name"), ch))
    return out


# ----- ALIENTEK ATK-Logic .atkdl -----
# Zip (worked out by MichaelMIL/alientek-dl16, docs/protocol.md section 9,
# MIT, from the vendor's sample sessions): `channel.ini` (SamplingFrequency in
# kHz); per channel `<ch>/channel.ini` (line 1 the name, line 3 the sample
# count) and blocks `<ch>/0-<k>.bin` of 1 MiB packed samples, LSB first,
# samples k * 8 Mi ...; a block without an edge is left out and continues the
# surrounding level.

_ATK_BLOCK = 8 << 20


def read_atkdl(path, max_edges=None, chans=None):
    with zipfile.ZipFile(path) as z:
        kv = dict(ln.split("=", 1) for ln in z.read("channel.ini").decode("utf-8", "replace").splitlines() if "=" in ln)
        rate = float(kv["SamplingFrequency"]) * 1e3
        blocks = collections.defaultdict(dict)
        for n in z.namelist():
            m = re.fullmatch(r"(\d+)/0-(\d+)\.bin", n)
            if m:
                blocks[int(m.group(1))][int(m.group(2))] = n
        names, edges = {}, {}
        for c in sorted(blocks):
            if chans is not None and c not in chans:
                continue
            lines = z.read(f"{c}/channel.ini").decode("utf-8", "replace").splitlines()
            total = int(lines[2]) if len(lines) > 2 and lines[2].strip().isdigit() else None
            l0, prev, found = None, None, []
            for k in sorted(blocks[c]):
                bits = np.unpackbits(np.frombuffer(z.read(blocks[c][k]), np.uint8), bitorder="little")
                base = k * _ATK_BLOCK
                if total is not None:
                    bits = bits[:max(0, total - base)]
                if len(bits) == 0:
                    break
                if l0 is None:
                    l0, prev = int(bits[0]), int(bits[0])
                lv = np.concatenate(([prev], bits)).astype(np.int8)
                found.append(np.nonzero(np.diff(lv))[0] + base)
                prev = int(bits[-1])
                if max_edges is not None and sum(len(x) for x in found) >= max_edges:
                    break
            if l0 is not None:
                names[c] = lines[0].strip() if lines else f"channel {c}"
                edges[c] = (l0, _cap(np.concatenate(found) if found else [], max_edges))
    return Capture(rate, names, edges, "atkdl")


# ----- dispatch -----

def read(path, max_edges=None, chans=None):
    """chans: only these channels are needed (a hint: .dsl and .sal skip the
    others; other formats return every channel)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".sr":
        return read_sr(path, max_edges)
    if ext == ".dsl":
        return read_dsl(path, max_edges, chans)
    if ext == ".vcd":
        return read_vcd(path, max_edges)
    if ext in (".csv", ".txt"):
        return read_csv(path, max_edges)
    if ext == ".bin":
        return read_saleae_bins([path], max_edges=max_edges)
    if ext == ".sal":
        return read_sal(path, max_edges, chans)
    if ext == ".atkdl":
        return read_atkdl(path, max_edges, chans)
    if ext == ".logicdata":
        raise Unsupported(".logicdata: no documented format (R6_DATA.md)")
    raise Unsupported(ext)


# ----- record.pasm / chip windows from a Capture -----

def chip_recordings(cap, kind, chans, nmax=128, windows=5, clkdiv="auto", nmin=48):
    """sigrok_dumps._chip_recordings over a Capture: {channel: [words or
    None]}, {("n", channel): total runs}; for a pair, the second channel's
    edges inside each window of the first (same CLKDIV)."""
    from .onchip import capture
    rate = cap.rate
    out = {}
    pair = kind == "pair"
    for ci, c in enumerate(chans):
        if pair and ci == 1:
            continue
        lvl0, samples = cap.edges.get(c, (None, []))
        samples = list(np.asarray(samples)[:windows * (nmax + 2) + 64])
        if lvl0 is None or len(samples) < 3:
            out[c], out[("n", c)] = [], 0
            continue
        div = S._autodiv(samples, rate, nmax) if clkdiv == "auto" else clkdiv
        ticks = S.to_ticks(samples, rate, div).tolist()
        ws = capture(lvl0, ticks, nmin, windows, nmax)
        out[c] = [w if w is None else w[2] for w in ws]
        out[("n", c)] = len(S.record(lvl0, ticks, max_runs=1 << 30) or [0, 0]) - 2
        if pair:
            d = chans[1]
            l1, s1 = cap.edges.get(d, (None, []))
            t1all = S.to_ticks(s1, rate, div).tolist() if l1 is not None else []
            dw = []
            for w in ws:
                if w is None or l1 is None:
                    dw.append(None if w is None else [0, 6])
                    continue
                idx = [k for k, x in enumerate(t1all) if w[0] <= x <= w[1]]
                if len(idx) < 2:
                    dw.append([0, 6])
                    continue
                dw.append(S.record(l1 ^ (idx[0] & 1), [t1all[k] for k in idx], max_runs=1 << 30) or [0, 6])
            out[d] = dw
    return out
