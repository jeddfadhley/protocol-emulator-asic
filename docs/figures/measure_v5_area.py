#!/usr/bin/env python3
"""Measure the signed-off Chronium layout (gds run 48222617918). Requires gdstk (pip install gdstk).

Usage: python measure_v5_area.py /path/to/tt_submission/tt_submission
Reads the signed-off GDS, LEF, routed Verilog, SPEF and run metrics. Emits an
exact nm² partition, plus decimal mm² and percentages for presentation.
In the site checkout, run docs/figures/make_v5_figures.py next to redraw the SVG.
"""
import argparse
import csv
import hashlib
import json
import math
import re
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from pathlib import Path

import gdstk

FUNCTIONS = {
    **{f"engine{i}": f"Engine {i} logic" for i in range(3)},
    **{f"imem{i}": f"Instruction SRAM {i}" for i in range(3)},
    "pram": "Packet RAM SRAM", "dma": "DMA", "mac": "MAC", "crc": "CRC units",
    "line": "Line decoders", "spi": "SPI host interface",
    "other": "Other glue and shared logic", "unused": "Unused space",
}
KINDS = {
    "flops": "Flip-flops", "logic": "Logic gates", "repair": "Timing and slew buffers / inverters",
    "hold": "Hold buffers", "clock": "Clock tree", "tie": "Tie cells",
    "antenna": "Antenna diodes", "fill": "Fill / decap / tap", "macros": "SRAM macros",
    "empty": "Empty space",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def boundary_nm(cell):
    # IHP prBoundary.boundary, not a bounding box over metal and implant shapes.
    polygons = [p for p in cell.polygons if (p.layer, p.datatype) == (189, 4)]
    require(len(polygons) == 1, f"{cell.name}: expected one placement boundary")
    corners = [(round(x * 1000), round(y * 1000)) for x, y in polygons[0].points]
    width, height = max(x for x, _ in corners), max(y for _, y in corners)
    require(set(corners) == {(0, 0), (0, height), (width, 0), (width, height)}
            and len(corners) == 4, f"{cell.name}: unexpected placement boundary")
    return width, height


def layout_footprints(gds_path, lef_path):
    lib = gdstk.read_gds(gds_path)
    require(lib.unit == 1e-6 and lib.precision == 1e-9, "Expected µm units and a 1 nm grid")
    top, = lib.top_level()
    tile = boundary_nm(top)
    lef = lef_path.read_text()
    lef_tile = re.search(r'^\s*SIZE ([.\d]+) BY ([.\d]+) ;', lef, re.M)
    require(tuple(Decimal(v) * 1000 for v in lef_tile.groups()) == tile
            and f"MACRO {top.name}\n" in lef, "LEF/GDS outlines differ")

    sizes = {}
    counts = Counter()
    rectangles = []
    for ref in top.references:
        name = ref.cell_name
        if name.startswith("VIA_"):  # Routing vias can sit over placement footprints.
            continue
        if name not in sizes:
            sizes[name] = boundary_nm(ref.cell)
        w, h = sizes[name]
        require(ref.magnification == 1 and ref.repetition.size == 0 and
                ref.rotation in (0, math.pi), f"{name}: unexpected placement transform")
        x, y = (round(n * 1000) for n in ref.origin)
        if ref.rotation == math.pi:
            w = -w
        if ref.x_reflection != (ref.rotation == math.pi):
            h = -h
        left, right = sorted((x, x + w))
        bottom, top_y = sorted((y, y + h))
        require(0 <= left < right <= tile[0] and 0 <= bottom < top_y <= tile[1],
                f"{name}: cell outside tile")
        rectangles.append((left, bottom, right, top_y))
        counts[name] += 1

    # Sweep the placement rows at every distinct Y boundary. No two rectangles
    # may overlap inside any strip, so die area minus their sum is truly empty.
    ys = sorted({y for _, lo, _, hi in rectangles for y in (lo, hi)})
    strips = [[] for _ in ys[:-1]]
    for left, lo, right, hi in rectangles:
        for row in range(bisect_left(ys, lo), bisect_left(ys, hi)):
            strips[row].append((left, right))
    for intervals in strips:
        end = 0
        for left, right in sorted(intervals):
            require(left >= end, "Overlapping cell placement boundaries")
            end = right
    return top.name, tile, sizes, counts


@dataclass
class Cell:
    master: str
    inputs: tuple
    outputs: tuple
    clock: tuple


def read_netlist(path, top):
    source = path.read_text()
    require(re.findall(r'^module\s+(\w+)', source, re.M) == [top]
            and not re.search(r'^\s*assign\b', source, re.M),
            "Expected one flat, assign-free routed netlist")
    cells = {}
    # Output pins of the masters in this netlist. Buses at macro ports have
    # comma-separated scalar nets inside Verilog concatenations.
    for m in re.finditer(r'^ (\w+) (\S+) +\((.*?)\);', source, re.M | re.S):
        master, name, ports = m.groups()
        name = name.lstrip("\\")
        inputs, outputs, clock = [], [], []
        for pin, value in re.findall(r'\.(\w+)\(([^()]*)\)', ports):
            nets = [net.lstrip("\\") for net in re.findall(r'[^\s{},]+', value)]
            if pin in ("CLK", "A_CLK"):
                clock.extend(nets)
            if pin in ("X", "Y", "Q", "L_HI", "L_LO", "A_DOUT"):
                outputs.extend(nets)
            else:
                inputs.extend(nets)
        require(name not in cells, f"Duplicate instance {name}")
        cells[name] = Cell(master, tuple(inputs), tuple(outputs), tuple(clock))
    return cells


def verify_spef(path, top, cells):
    names, connected = {}, set()
    design = None
    with path.open() as f:
        for line in f:
            if line.startswith("*DESIGN "):
                design = line.split('"')[1]
            elif line.startswith("*I "):
                _, endpoint, _, _, master = line.split()
                name = names[endpoint.split(":")[0]]
                require(cells[name].master == master, f"{name}: SPEF/master mismatch")
                connected.add(name)
            elif line.startswith("*") and line[1].isdigit():
                key, name = line.split()
                names[key] = name.replace("\\", "")
    expected = {name for name, cell in cells.items() if cell.inputs or cell.outputs}
    require(design == top and connected == expected,
            "SPEF must cover exactly the electrically connected netlist instances")
    return len(connected)


def clock_tree(cells):
    # Include unnamed inverters on clock paths as well as CTS dummy loads.
    driver = {net: name for name, cell in cells.items() for net in cell.outputs}
    clocks = {net for cell in cells.values() for net in cell.clock}
    tree = {n for n in cells if n.startswith(("clkbuf_", "clkload", "delaybuf_"))}
    while clocks:
        net = clocks.pop()
        if net == "clk":
            continue
        name = driver[net]
        cell = cells[name]
        require(re.search(r'_(buf|inv)_', cell.master) and len(cell.inputs) == 1,
                f"Unexpected clock driver {name}")
        tree.add(name)
        clocks.add(cell.inputs[0])
    return tree


def kind_of(name, master, tree):
    if master.startswith("RM_IHPSG13_"):
        return "macros"
    family = master.removeprefix("sg13cmos5l_").split("_")[0]
    if family in ("fill", "decap", "tap"):
        return "fill"
    if name in tree:
        return "clock"
    if name.startswith("hold"):
        return "hold"
    if family in ("buf", "inv"):
        if re.fullmatch(r'_\d+_', name):
            return "logic"  # Synthesis-created logic, including functional NOTs.
        require(re.fullmatch(r'(?:place|wire|rebuffer|max_length|max_cap|fanout|input|sram_(?:in|out)_buf_)\d+', name),
                f"Unknown buffer purpose: {name}")
        return "repair"
    if family in ("tiehi", "tielo"):
        return "tie"
    if family == "antennanp":
        return "antenna"
    if family == "dfrbpq":
        return "flops"
    require(family in {"a21o", "a21oi", "a221oi", "a22oi", "and2", "and3", "and4",
                       "mux2", "mux4", "nand2", "nand2b", "nand3", "nand3b", "nand4",
                       "nor2", "nor2b", "nor3", "nor4", "o21ai", "or2", "or3", "or4",
                       "xor2", "xnor2"}, f"Unknown cell family {master}")
    return "logic"


def named_owner(signal):
    """Use surviving instance paths and output aliases from pe_core.v/project.v."""
    net = signal.split("[")[0]
    m = re.match(r'u_core\.u_e([012])\.(.*)', net)
    if m:
        return "crc" if m[2].startswith("crc") else f"engine{m[1]}"
    m = re.fullmatch(r'u_core\.(?:pc|txl|rxl)([012])', net)
    if m:
        return f"engine{m[1]}"
    if re.match(r'u_core\.(?:u_dma\.|(?:dma[01]|dma_chs|dpush[012])$)', net):
        return "dma"
    if re.match(r'u_core\.(?:u_mac\.|mac_(?:acc|en|owner|wd)$)', net):
        return "mac"
    if re.match(r'u_core\.(?:u_l[012]\.|len[012]$)', net):
        return "line"
    if net.startswith(("u_spi.", "u_dec.")) or net in {
            "miso", "bus_we", "bus_re", "bus_pre", "bus_rc", "bus_addr",
            "bus_addr_d", "bus_we_d", "bus_wdata", "bus_dec"}:
        return "spi"
    # An anonymous synthesis/repair net can be traced to all downstream users.
    # Other explicit names (e.g. pin_out or dma_rdata, an SRAM output feeding
    # the DMA) mark a boundary, so they cannot leak into an unrelated block.
    if re.fullmatch(r'_\d+_|net\d*', net):
        return None
    return "other"


def functional_owners(cells, kinds):
    sinks = defaultdict(set)
    for name, cell in cells.items():
        if kinds[name] != "antenna":  # No digital fanout through a protection diode.
            for net in cell.inputs:
                sinks[net].add(name)

    @cache
    def owner(name):
        cell, kind = cells[name], kinds[name]
        if kind == "macros":
            m = re.fullmatch(r'u_core\.u_(imem[012]|pram)\.g\d+\.sram', name)
            require(m, f"Unknown macro instance {name}")
            return m[1], "macro path"
        if kind == "fill":
            return "unused", "physical fill"
        if kind in ("clock", "antenna") or not cell.outputs:
            return "other", "physical support"
        if "." in name:
            # The emitted hierarchy also names SRAM tie cells. SRAM rows in
            # this view are the four hard-macro footprints only.
            return named_owner(name), "instance path"
        output, = cell.outputs
        block = named_owner(output)
        if block is not None:
            return block, "named output"
        if kind == "flops":
            return "other", "anonymous register"
        users = {owner(n)[0] for n in sinks[output]}
        if len(users) == 1:
            block, = users
            if block in ("engine0", "engine1", "engine2", "dma", "mac", "crc", "line", "spi"):
                return block, "exclusive fanout"
        return "other", "shared or unattributed"

    return {name: owner(name) for name in cells}


def rows(title, labels, areas, tile_area):
    require(set(labels) == set(areas) and sum(areas.values()) == tile_area, f"{title}: bad sum")
    return {"title": title, "rows": [
        {"id": key, "label": label, "area_nm2": areas[key], "area_mm2": areas[key] / 10**12,
         "percent": round(100 * areas[key] / tile_area, 8)}
        for key, label in labels.items()]}


def measure(submission):
    gds, = submission.glob("*.gds")
    lef = gds.with_suffix(".lef")
    verilog = gds.with_suffix(".v")
    spef = gds.with_suffix(".nom.spef")
    metrics_file = submission / "stats/metrics.csv"
    top, (width, height), sizes, counts = layout_footprints(gds, lef)
    cells = read_netlist(verilog, top)
    require(Counter(c.master for c in cells.values()) == counts, "Verilog/GDS counts differ")
    spef_count = verify_spef(spef, top, cells)
    with metrics_file.open() as f:
        metrics = {r["Metric"]: r["Value"] for r in csv.DictReader(f)}
    require(len(cells) == int(metrics["design__instance__count"]), "Run metrics count differs")

    tree = clock_tree(cells)
    kinds = {name: kind_of(name, c.master, tree) for name, c in cells.items()}
    owners = functional_owners(cells, kinds)
    by_kind, by_block, coverage = Counter(), Counter(), Counter()
    for name, cell in cells.items():
        area = math.prod(sizes[cell.master])
        block, basis = owners[name]
        by_block[block] += area
        by_kind[kinds[name]] += area
        coverage[basis] += area
    total = width * height
    empty = total - sum(by_kind.values())
    require(empty >= 0, "Placed area exceeds tile")
    by_kind["empty"] = empty
    by_block["unused"] += empty
    bars = [rows("What the tile is used for", FUNCTIONS, by_block, total),
            rows("What kind of cells", KINDS, by_kind, total)]

    nominal = 1_724_000 * 711_000
    require((round(width / 1000), round(height / 1000)) == (1724, 711),
            "Rounded tile dimensions differ from the published dimensions")
    sums = [sum(row["area_nm2"] for row in bar["rows"]) for bar in bars]
    rounding = nominal - total
    require(all(value + rounding == nominal for value in sums), "Nominal area reconciliation failed")
    manifest = json.loads((submission / "commit_id.json").read_text())
    return {
        "source": {"top": top, **manifest, "sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (gds, lef, verilog, spef, metrics_file)}},
        "tile": {"width_um": width / 1000, "height_um": height / 1000, "area_nm2": total,
                 "area_um2": total / 10**6, "area_mm2": total / 10**12},
        "bars": bars,
        "routing": {"wirelength_um": int(metrics["route__wirelength"]),
                    "vias": int(metrics["route__vias"]), "drc_errors": int(metrics["route__drc_errors"]),
                    "track_use_percent": None},
        "method": [
            "Cell and macro footprints use GDS prBoundary.boundary (189/4). Top-level routing vias do not occupy placement area. Empty is the die minus the union of all placed footprints.",
            "The routed Verilog is flat. The SRAMs retain hierarchical instance names. For standard cells, use surviving instance or output signal paths and RTL output aliases, including DMA channel state and SPI host bus decode.",
            "For an anonymous combinational output, follow every digital fanout to the next named output or register. Assign the cell only when all those destinations have the same functional owner. CRC register and output names take precedence over their enclosing engine.",
            "Shared and untraceable logic, clock distribution, antenna protection and SRAM support cells are other glue. SRAM rows contain only the four macro footprints. The allocation describes circuit use; original per-module standard-cell areas cannot be reconstructed after flattening.",
            "The cell-kind view separates CTS, explicit hold repair and other inserted buffers (including SRAM-pin and input buffers). Original synthesis buffers and inverters count as logic gates. Antenna diodes are shown separately.",
            "Routing uses the final route__wirelength and route__vias metrics. The submitted metrics do not give a routing-track utilization percentage.",
        ],
        "checks": {"gds_netlist_metrics_instances": len(cells),
                   "spef_connected_instances_verified": spef_count,
                   "overlap_nm2": 0, "outside_tile_nm2": 0,
                   "bar_sums_nm2": sums,
                   "nominal_dimensions_um": [1724, 711], "nominal_area_nm2": nominal,
                   "nominal_minus_measured_nm2": rounding,
                   "bar_sums_plus_dimension_rounding_nm2": [value + rounding for value in sums],
                   "attribution_basis_nm2_excluding_empty": dict(sorted(coverage.items()))},
        "gds_masters": {name: {"count": counts[name], "width_nm": size[0], "height_nm": size[1]}
                        for name, size in sorted(sizes.items())},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("submission", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("v5-area.json"))
    args = parser.parse_args()
    report = measure(args.submission)
    for bar in report["bars"]:
        print(f"\n{bar['title']}\n{'':32} {'mm²':>16} {'% of tile':>12}")
        for row in bar["rows"]:
            print(f"{row['label']:32} {row['area_mm2']:16.10f} {row['percent']:12.6f}")
        total = sum(r["area_nm2"] for r in bar["rows"])
        print(f"{'Total':32} {total / 10**12:16.10f} {100:12.6f}  ({total:,} nm²)")
    checks = report["checks"]
    print(f"\nRounded dimensions: 1,724 × 711 µm = {checks['nominal_area_nm2'] / 10**12:.6f} mm², "
          f"{checks['nominal_minus_measured_nm2'] / 10**6:.4f} µm² more than the signed-off LEF/GDS.")
    route = report["routing"]
    print(f"Detailed routing: {route['wirelength_um']:,} µm, {route['vias']:,} vias, "
          f"{route['drc_errors']} route DRC errors. Track utilization percentage unavailable.")
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
