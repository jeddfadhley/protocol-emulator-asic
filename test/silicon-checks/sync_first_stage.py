"""Find input flops in the flat IHP netlist and remove only their SDF TIMINGCHECKs.

    python3 sync_first_stage.py NETLIST SDF LIST.tsv EDITED.sdf [--sync1-reset]
"""
import argparse
import re
import sys
from pathlib import Path

EXAMPLES = {"_46373_", "_47473_", "_47154_", "_47156_", "_47595_"}
SYNC1 = {f"u_core.sync1[{i}]": f"{bus}[{i % 8}]"
         for i, bus in enumerate(["uio_in"] * 8 + ["ui_in"] * 8)}


def first_stages(netlist, sync1_reset=False):
    netlist = re.sub(r"//[^\n]*|/\*.*?\*/", "", netlist, flags=re.S)
    ports = set()
    for decl in re.findall(r"\binput\s+([^;)]+?)(?=[;)]|,\s*(?:input|output|inout)\b)", netlist):
        width = re.search(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", decl)
        for name in decl.split(","):
            port = name.split()[-1]
            if width:
                lo, hi = sorted(map(int, width.groups()))
                ports.update(f"{port}[{i}]" for i in range(lo, hi + 1))
            else:
                ports.add(port)

    links, flops, ands = {}, {}, {}
    cells = re.findall(r"\bsg13cmos5l_(\w+)\s+([^\s(]+)\s*\(([^;]*)\)\s*;", netlist)
    for kind, inst, body in cells:
        pins = {p: n.strip() for p, n in re.findall(r"\.(\w+)\s*\(([^()]*)\)", body)}
        # Dummy clock loads have no output pin. Require positive polarity in reset mode.
        if re.fullmatch(r"(buf|dlygate4sd[123])_\d+", kind) and pins.get("X"):
            links[pins["X"]] = pins["A"]
        elif not sync1_reset and re.fullmatch(r"inv_\d+", kind) and pins.get("Y"):
            links[pins["Y"]] = pins["A"]
        elif sync1_reset and re.fullmatch(r"and2_\d+", kind):
            ands[pins["X"]] = (pins["A"], pins["B"])
        elif re.fullmatch(r"dfrbpq?_\d+", kind):
            flops[inst.removeprefix("\\")] = pins

    def source(net):
        seen = set()
        while net in links:
            if net in seen:
                sys.exit(f"cycle in buffer chain at {net}")
            seen.add(net)
            net = links[net]
        return net

    selected = {}
    for inst, pins in flops.items():
        data = source(pins["D"])
        if sync1_reset:
            # Optional lock-layout experiment. Check both the RTL bit mapping
            # and the exact positive-polarity reset gate on the actual D path.
            port = SYNC1.get(pins["Q"].removeprefix("\\"))
            inputs = {source(n) for n in ands.get(data, ())}
            if port and inputs == {port, "rst_n"} and inputs <= ports:
                selected[inst] = port
        elif data in ports:
            selected[inst] = data
    print(f"{len(ports)} input bits, {len(flops)} flops, {len(selected)} first stages")
    return selected


def end_block(sdf, start):
    depth = 0
    for i in range(start, len(sdf)):
        if sdf[i] == "(":
            depth += 1
        elif sdf[i] == ")":
            depth -= 1
        if depth == 0:
            return i + 1
    sys.exit(f"unterminated SDF block at {start}")


def strip_checks(sdf, selected):
    # The layout writer puts CELLTYPE and INSTANCE first in each CELL.
    header = r'\(CELL\s+\(CELLTYPE\s+"[^"]+"\s*\)\s*\(INSTANCE\s+([^()\s]+)\s*\)'
    timing = re.compile(r"\(TIMINGCHECK\b")
    parts, edited, pos = [], set(), 0
    for cell in re.finditer(header, sdf):
        inst = cell[1].replace("\\", "")
        if inst not in selected:
            continue
        end = end_block(sdf, cell.start())
        checks = list(timing.finditer(sdf, cell.end(), end))
        if inst in edited or len(checks) != 1:
            sys.exit(f"{inst}: expected one CELL with one TIMINGCHECK block")
        start = checks[0].start()
        parts.append(sdf[pos:start])
        pos = end_block(sdf, start)
        edited.add(inst)
    print(f"removed {len(edited)} TIMINGCHECK blocks")
    if missing := selected.keys() - edited:
        sys.exit(f"missing SDF instances: {sorted(missing)}")
    return "".join(parts) + sdf[pos:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("netlist", "sdf", "listing", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--sync1-reset", action="store_true")
    args = parser.parse_args()
    selected = first_stages(args.netlist.read_text(), args.sync1_reset)
    args.listing.write_text("".join(f"{i}\t{selected[i]}\n" for i in sorted(selected)))
    missing = EXAMPLES - selected.keys()
    print(f"example scopes outside selection: {sorted(missing)}")
    if not 1 <= len(selected) <= 64:
        sys.exit(f"expected 1..64 first stages, got {len(selected)}")
    if args.sync1_reset:
        if (sorted(selected.values()) != sorted(SYNC1.values()) or missing != EXAMPLES - {"_47595_"}
                or selected.get("_47595_") != "uio_in[1]" or selected.get("_47605_") != "ui_in[3]"):
            sys.exit("expected all 16 reset-gated sync1 inputs, including _47595_ and _47605_, and no internal examples")
    elif missing:
        sys.exit(f"missing scopes: {sorted(missing)}")
    edited = strip_checks(args.sdf.read_bytes().decode(), selected)
    args.output.write_bytes(edited.encode())


if __name__ == "__main__":
    main()
