"""Compare one or two digital captures against the checked-in pin edge table."""
import argparse
import csv
import math
import re
from collections import defaultdict
from itertools import chain
from pathlib import Path

from session import CASES, LAB, PINS

PADS = tuple(PINS.values())
UNITS = {"s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1, "ps": 1e-3}


def samples(stream):
    """Read generic timestamped levels or sigrok CSV with sample-rate metadata."""
    rate = None
    channels = None
    for line in stream:
        if not line.strip():
            continue
        if line.lstrip().startswith(("#", ";")):
            m = re.search(r"Samplerate:\s*([\d.]+)\s*([kMG]?)Hz", line, re.I)
            if m:
                rate = float(m[1]) * {"": 1, "K": 1e3, "M": 1e6, "G": 1e9}[m[2].upper()]
            m = re.search(r"Channels\s*\([^)]+\):\s*(.*)", line, re.I)
            if m:
                channels = m[1].strip().split(",")
            continue
        break
    else:
        raise ValueError("empty capture")
    header = next(csv.reader([line]))
    rows = csv.reader(stream)
    if all(v.strip() in ("0", "1") for v in header) and channels:
        rows = chain([header], rows)
        header = channels
    header = [s.strip().upper() for s in header]
    # Default libsigrok labels identify units. The comment above the table
    # lists the enabled channels in the same order as the logic columns.
    if channels and header.count("LOGIC") == len(channels):
        names = iter(n.strip().upper() for n in channels)
        header = [next(names) if h == "LOGIC" else h for h in header]
    sigrok_units = {"SECONDS": "s", "MILLISECONDS": "ms", "MICROSECONDS": "us",
                    "NANOSECONDS": "ns", "PICOSECONDS": "ps"}
    if header[0] in sigrok_units:
        header[0] = "TIME_" + sigrok_units[header[0]]
    indices = []
    for i, pin in enumerate(PADS):
        matches = [j for j, h in enumerate(header) if h in (pin, f"D{i}")]
        if len(matches) != 1:
            raise ValueError(f"expected one column named {pin} or D{i}")
        indices.append(matches[0])

    has_time = header[0].startswith("TIME")
    if has_time:
        unit = header[0][4:].lower().strip(" _()[]").replace("µ", "u")
        if unit:
            if unit not in UNITS:
                raise ValueError(f"unknown time unit {unit!r}")
            scale = UNITS[unit]
        elif rate and channels:
            # libsigrok label=channel uses 'Time' and scales the counter to
            # the first SI time unit fine enough for the acquisition rate.
            scale = next((s for s in UNITS.values() if rate * s <= 1e9), None)
            if scale is None:
                raise ValueError("unsupported sigrok timestamp scale")
        else:
            scale = UNITS["s"]
    elif not rate or not math.isfinite(rate) or rate <= 0:
        raise ValueError("need a time column or sigrok Samplerate metadata")
    prev = -math.inf
    for i, row in enumerate(row for row in rows if row):
        if len(row) != len(header):
            raise ValueError(f"sample {i}: wrong number of columns")
        t = float(row[0]) * scale if has_time else i * 1e9 / rate
        if not math.isfinite(t) or t <= prev:
            raise ValueError(f"sample {i}: times must be finite and increasing")
        values = tuple(row[j].strip() for j in indices)
        if any(v not in ("0", "1") for v in values):
            raise ValueError(f"sample {i}: export digital levels 0/1")
        yield t, values
        prev = t


def capture(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = samples(f)
        first = next(rows, None)
        if first is None:
            raise ValueError("no samples")
        _, old = first
        baseline = dict(zip(PADS, old))
        edges = []
        origin = None
        for t, values in rows:
            for pin, prev, curr in zip(PADS, old, values):
                if curr != prev:
                    direction = "rise" if curr == "1" else "fall"
                    if pin == "JB1" and direction == "rise" and origin is None:
                        origin = t
                    edges.append((pin, t, direction))
            old = values
    if origin is None:
        raise ValueError("missing JB1 rising trigger or pretrigger sample")
    return baseline, [(pin, t - origin, d) for pin, t, d in edges]


def check(path, dataset, table, column, tol):
    baseline, edges = capture(path)
    expected = {(r["pin"], float(r[column])): r[dataset] for r in table
                if r["half_clock"] != "idle" and r[dataset] != "-"}
    ok = True
    for row in table:
        if row["half_clock"] == "idle" and baseline[row["pin"]] != row[dataset]:
            print(f"FAIL {dataset} {row['pin']} pretrigger level should be {row[dataset]}")
            ok = False

    # Nearest slot on this wire, regardless of polarity. Keep all collisions
    # so an extra glitch or missing pulse cannot silently shift the alignment.
    groups = defaultdict(list)
    extra = []
    for pin, t, direction in edges:
        slot = min((s for s in expected if s[0] == pin),
                   key=lambda s: abs(s[1] - t), default=None)
        if slot is None:
            extra.append((pin, t, direction))
        else:
            groups[slot].append((t, direction))
    measured = {}
    residuals = []
    print(f"{dataset} pin expected_edge measured_edge predicted_ns measured_ns jitter_ns result")
    for slot, direction in expected.items():
        pin, target = slot
        hits = sorted(groups[slot], key=lambda hit: abs(hit[0] - target))
        if not hits:
            print(f"{dataset} {pin} {direction} - {target:.3f} - - FAIL missing")
            ok = False
            continue
        t, actual = hits[0]
        extra.extend((pin, time, d) for time, d in hits[1:])
        measured[slot] = t
        error = t - target
        residuals.append(error)
        good = actual == direction and abs(error) <= tol + 1e-6
        result = "PASS" if good else "FAIL"
        if good and slot == ("JB1", 0):
            result = "REF"
        print(f"{dataset} {pin} {direction} {actual} {target:.3f} {t:.3f} {error:+.3f} {result}")
        ok &= good
    for pin, t, direction in extra:
        print(f"{dataset} {pin} - {direction} - {t:.3f} - FAIL extra")
    if residuals:
        print(f"{dataset} residual peak-to-peak {max(residuals) - min(residuals):.3f} ns")
    return ok and not extra, measured


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("case", choices=CASES)
    ap.add_argument("first", type=Path, help="run A CSV (or use --dataset B)")
    ap.add_argument("second", type=Path, nargs="?", help="run B CSV for the paired check")
    ap.add_argument("--dataset", choices=("A", "B"), default="A")
    ap.add_argument("--clock", choices=("basys3", "chip50", "chip60"), default="basys3")
    ap.add_argument("--tol-ns", type=float, default=4, help="inclusive edge and A/B difference budget")
    args = ap.parse_args(argv)
    if not math.isfinite(args.tol_ns) or args.tol_ns < 0:
        ap.error("tolerance must be finite and non-negative")
    if args.second and args.dataset != "A":
        ap.error("supply the A capture first and the B capture second")
    col = args.clock + "_ns"
    try:
        with (LAB / "predicted" / f"{args.case}.csv").open() as f:
            table = list(csv.DictReader(f))
        passed, a = check(args.first, args.dataset, table, col, args.tol_ns)
        if args.second:
            good, b = check(args.second, "B", table, col, args.tol_ns)
            shared = [(r["pin"], float(r[col])) for r in table if r["half_clock"] not in ("idle", "0")
                      and r["A"] != "-" and r["B"] != "-"]
            deltas = []
            for s in shared:
                if s in a and s in b:
                    delta = abs(a[s] - b[s])
                    deltas.append(delta)
                    if delta > args.tol_ns + 1e-6:
                        print(f"FAIL A/B {s[0]} at {s[1]:.3f} ns: "
                              f"A {a[s]:.3f}, B {b[s]:.3f}, difference {delta:.3f} ns")
            worst = max(deltas, default=math.inf)
            passed &= good and len(deltas) == len(shared) and worst <= args.tol_ns + 1e-6
            only_one = sum("-" in (r["A"], r["B"]) for r in table)
            print(f"{'PASS' if passed else 'FAIL'} data independence: {len(deltas)}/{len(shared)} "
                  f"shared transitions, max A/B difference {worst:.3f} ns, "
                  f"{only_one} predicted payload-only transitions")
        print("PASS" if passed else "FAIL")
        return 0 if passed else 1
    except (OSError, ValueError, csv.Error) as exc:
        ap.exit(2, f"capture error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
