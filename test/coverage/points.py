"""Summarize native Verilator Coverage-3 files for src/*.v (see README.md)."""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple


class Point(NamedTuple):
    file: str
    line: int
    column: int
    kind: str
    module: str
    name: str
    span: str


def read_points(paths):
    points = Counter()
    for path in paths:
        with Path(path).open() as stream:
            if stream.readline().strip() != "# SystemC::Coverage-3":
                raise ValueError(f"{path}: expected Verilator Coverage-3")
            for row in stream:
                fields, count = row.rstrip("\n").removeprefix("C '").rsplit("' ", 1)
                data = dict(s.split("\x02", 1) for s in fields.split("\x01") if s)
                src = Path(data["f"])
                if src.parent.name != "src" or src.suffix != ".v":
                    continue
                kind = data["t"]
                if kind not in ("line", "branch", "toggle"):
                    raise ValueError(f"{path}: unexpected coverage type {kind}")
                module = data["page"].split("/", 1)[1]
                key = Point(src.name, int(data["l"]), int(data["n"]), kind, module,
                            data["o"], data.get("S", ""))
                points[key] += int(count)
    if not points:
        raise ValueError("No src/*.v counters")
    return points


def physical_lines(points):
    """A source line is hit if any line or branch region covering it executed."""
    lines = Counter()
    for point, hits in points.items():
        if point.kind == "toggle":
            continue
        for span in (point.span or str(point.line)).split(","):
            first, _, last = span.partition("-")
            for line in range(int(first), int(last or first) + 1):
                lines[point.file, line] += hits
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", nargs="+")
    parser.add_argument("--zeros", action="store_true", help="print every zero native point")
    args = parser.parse_args()
    points = read_points(args.dat)
    out = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    if args.zeros:
        out.writerow(Point._fields)
        out.writerows(p for p in sorted(points) if points[p] == 0)
    else:
        out.writerow(("file", "physical_lines", "line_points", "branch_arms", "toggle_directions"))
        lines = physical_lines(points)
        src = Path(__file__).resolve().parents[2] / "src"
        for name in [p.name for p in sorted(src.glob("*.v"))] + ["TOTAL"]:
            rows = [[hits for (f, _), hits in lines.items() if name in (f, "TOTAL")]]
            for kind in ("line", "branch", "toggle"):
                rows.append([hits for p, hits in points.items() if name in (p.file, "TOTAL") and p.kind == kind])
            out.writerow([name] + [f"{sum(n > 0 for n in row)}/{len(row)}" for row in rows])


if __name__ == "__main__":
    main()
