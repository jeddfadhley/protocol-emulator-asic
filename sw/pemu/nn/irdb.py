"""Real IR remotes from Flipper Zero's IR database (github.com/flipperdevices/irdb,
MIT licence, (c) Flipper Zero), a separate real-world set for the
classifier: cloned shallow into a scratch directory, never committed.

Only `type: raw` entries carry real timings (microseconds: mark, space,
mark, ...; the carrier already removed, so this is what an IR receiver
module's output looks like: active low, idle high). `type: parsed` entries
are only a protocol name and an address/command (no timing) and are not
used. Raw entries carry no protocol name, so they are labelled by a
rule-based decode (label()), stated here because it is a choice:

  marks and spaces of the frame (the leader pair and gaps over 10 ms left
  out), each set summarised by how many distinct widths it has (widths
  within +-30% of each other are one):
    marks one width, spaces two or three          -> PULSE (pulse distance:
                                                     NEC, Samsung, Kaseikyo, AC remotes)
    spaces one width, marks two or three          -> PULSE (pulse width: SIRC)
    marks and spaces each in {T, 2T} (both used)  -> MANCH (RC-5, RC-6)
    anything else                                 -> not labelled (counted)

The recording is the raw sequence on PEMU's clock (1 us = 50 clocks), at
the same "auto" CLKDIV as the sigrok-dumps captures.
"""

import glob
import os
import zlib

import numpy as np

from . import sigrok_dumps as S


def entries(root, per_file=3, sub="database"):
    """[(relpath, name, [durations us])] for raw entries (first per_file per file)."""
    out = []
    for p in sorted(glob.glob(os.path.join(root, sub, "**", "*.ir"), recursive=True)):
        rel = os.path.relpath(p, root)
        n, name, raw = 0, None, False
        try:
            lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
        except OSError:
            continue
        for ln in lines:
            if ln.startswith("name:"):
                name, raw = ln[5:].strip(), False
            elif ln.startswith("type:"):
                raw = ln[5:].strip() == "raw"
            elif ln.startswith("data:") and raw and n < per_file:
                try:
                    d = [int(v) for v in ln[5:].split()]
                except ValueError:
                    continue
                out.append((rel, name, d))
                n += 1
    return out


def _widths(v):
    v = sorted(v)
    groups = []
    for x in v:
        if groups and x <= groups[-1][0] * 1.3:
            groups[-1].append(x)
        else:
            groups.append([x])
    big = [g for g in groups if len(g) >= max(2, len(v) // 20)]
    return [float(np.median(g)) for g in big]


def label(d):
    marks = [x for i, x in enumerate(d) if i % 2 == 0][1:]
    spaces = [x for i, x in enumerate(d) if i % 2 == 1 and x < 10000][1:]
    if len(marks) < 8 or len(spaces) < 8:
        return None
    wm, ws = _widths(marks), _widths(spaces)
    if len(wm) == 1 and len(ws) in (2, 3):
        return "PULSE"
    if len(ws) == 1 and len(wm) in (2, 3):
        return "PULSE"
    if len(wm) == 2 and len(ws) == 2:
        rm, rs = wm[1] / wm[0], ws[1] / ws[0]
        if 1.6 < rm < 2.4 and 1.6 < rs < 2.4 and 0.6 < wm[0] / ws[0] < 1.6:
            return "MANCH"
    return None


def split(rel):
    """By brand directory (the path below database/categories/<kind>/):
    VAL (crc % 2 == 0) or TRAIN."""
    parts = rel.split(os.sep)
    key = os.sep.join(parts[:4])
    return "VAL" if zlib.crc32(key.encode()) % 2 == 0 else "TRAIN"


def recording(d, clkdiv="auto", nmax=1022):
    """record.pasm words of one raw entry (marks low, idle high)."""
    t = np.cumsum([0] + list(d))                     # every edge, from the first mark
    samples = np.asarray(t, dtype=np.float64)          # us = samples at 1 MHz
    rate = 1e6
    div = clkdiv
    if clkdiv == "auto":
        clocks = samples * S.CLK_HZ / rate
        dd = np.diff(clocks)
        div = next((v for v in [0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023]
                    if np.sum(dd / (v + 1) > 65535) <= len(dd) // 32), 1023)
    ticks = S.to_ticks(samples, rate, div).tolist()
    return S.record(1, ticks, max_runs=nmax)


def dataset(root, per_file=3):
    """[(relpath, family, words, split)] for every labelled raw entry, and
    the number left unlabelled."""
    out, skipped = [], 0
    for rel, name, d in entries(root, per_file):
        fam = label(d)
        if fam is None:
            skipped += 1
            continue
        w = recording(d)
        if w is None:
            skipped += 1
            continue
        out.append((rel, fam, w, split(rel)))
    return out, skipped


# ----- round 3: FRESH-IR, from UberGuidoZ/Flipper-IRDB (CC0 1.0) -----
# Raw entries whose brand (the directory below the category) is not a brand
# directory of the official database and whose timing string is not in it.
# Loading it needs R3_FINAL=1 (ROUND3.md).

def _brand_official(rel):
    p = rel.split(os.sep)
    return p[3].lower() if len(p) > 4 else ""


def _brand_uber(rel):
    p = rel.split(os.sep)
    return p[1].lower() if len(p) > 2 else ""


def fresh_entries(uber_root, official_root, per_file=3):
    off = entries(official_root, per_file=10**6)
    brands = {_brand_official(r) for r, _, _ in off}
    seen = {tuple(d) for _, _, d in off}
    return [(r, n, d) for r, n, d in entries(uber_root, per_file, sub="")
            if _brand_uber(r) not in brands and tuple(d) not in seen]


def fresh_dataset(uber_root, official_root, per_file=3):
    if os.environ.get("R3_FINAL") != "1":
        raise PermissionError("FRESH-IR is locked until the final run (set R3_FINAL=1)")
    out, skipped = [], 0
    for rel, name, d in fresh_entries(uber_root, official_root, per_file):
        fam = label(d)
        w = recording(d) if fam else None
        if w is None:
            skipped += 1
            continue
        out.append((rel, fam, w, "FRESH"))
    return out, skipped
