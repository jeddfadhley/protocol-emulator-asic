"""Read the submitted GDS back as a netlist and compare it with the sign-off netlist.

1. Cell identity by shapes: every cell placed in the top cell is looked up by a
   fingerprint of all its shapes (every layer, merged polygons and texts, whole
   subtree) in the PDK standard-cell GDS and the SRAM macro GDS files. A placed
   cell whose shapes match no library cell fails, as does one whose shapes
   match a library cell of another name. Router via cells (VIA_*) may hold
   only metal and via layers; their nets are dissolved into the routing. The
   top cell may draw only metal, via, pin, label and boundary layers.
2. Connectivity from shapes: KLayout extracts the nets of the top cell and of
   every library cell from Metal1-Metal5, TopMetal1, the via cuts between
   them, the pin layers and the text labels. Library cells become black boxes
   whose pins are their labelled metal; routing that lands on unlabelled
   metal inside a cell fails.
3. Comparison: KLayout's netlist comparer matches the extracted netlist with the
   powered sign-off netlist (LibreLane's final pnl.v) instance for instance and
   net for net. The powered netlist with its power pins removed must equal the
   unpowered sign-off netlist (tt_submission .v, the netlist gates-eq proves).
4. The extracted netlist is written as Verilog (power pins dropped, nets named
   through the comparer's cross-reference where it found a match) for
   formal/gates_eq.sh.

Usage:
  layout_eq.py check GDS PNL_JSON NL_JSON OUTDIR --lib GDS [--lib GDS ...] [--plant]
PNL_JSON and NL_JSON are `yosys -p "read_verilog X; write_json Y"` of pnl.v and nl.v.
--plant: after a match, write OUTDIR/planted-via.gds (one via cut deleted) and
OUTDIR/planted-short.gds (one Metal2 bridge drawn between two nets).
Exit status: 0 match, 1 mismatch.
"""
import argparse
import collections
import hashlib
import json
import re
import sys
import time

import klayout.db as db

TOP = "tt_um_jeddfadhley_protocol_emu"
POWER = {"VDD", "VSS", "VDD!", "VSS!", "VDDARRAY!", "VPWR", "VGND"}
# IHP SG13 GDS layers (sg13cmos5l.map): drawing / pin / text purposes.
METALS = [("Metal1", 8), ("Metal2", 10), ("Metal3", 30), ("Metal4", 50),
          ("Metal5", 67), ("TopMetal1", 126)]
VIAS = [("Via1", 19), ("Via2", 29), ("Via3", 49), ("Via4", 66), ("TopVia1", 125)]
ROUTING_LAYERS = ({(n, 0) for _, n in METALS} | {(n, 2) for _, n in METALS}
                  | {(n, 25) for _, n in METALS} | {(n, 0) for _, n in VIAS}
                  | {(189, 4)})  # prBoundary


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- identity
def fingerprint(layout, cell):
    """SHA-256 over every layer's merged polygons and texts of the subtree."""
    h = hashlib.sha256()
    for li in sorted(layout.layer_indexes(), key=lambda i: (layout.get_info(i).layer, layout.get_info(i).datatype)):
        it = cell.begin_shapes_rec(li)
        region = db.Region(it)
        texts = db.Texts(cell.begin_shapes_rec(li))
        if region.is_empty() and texts.is_empty():
            continue
        info = layout.get_info(li)
        h.update(f"L{info.layer}/{info.datatype};".encode())
        region.merged_semantics = True
        polys = sorted(str(p) for p in region.merged().each())
        h.update(("|".join(polys)).encode())
        tl = sorted(f"{t.string}@{t.x},{t.y}" for t in texts.each())
        h.update(("#" + "|".join(tl)).encode())
    return h.hexdigest()


def library_index(paths):
    index = {}
    for path in paths:
        lib = db.Layout()
        lib.read(path)
        for cell in lib.each_cell():
            if cell.is_empty() and cell.child_cells() == 0:
                continue
            index.setdefault(fingerprint(lib, cell), set()).add(cell.name)
    return index


def check_identity(layout, top, libs, report):
    index = library_index(libs)
    log(f"Library: {len(index)} distinct cell fingerprints from {len(libs)} GDS file(s)")
    counts = collections.Counter()
    for inst in top.each_inst():
        counts[inst.cell.name] += inst.size()
    ok = True
    via_cells = []
    for name in sorted(counts):
        cell = layout.cell(name)
        if name.startswith("VIA_"):
            bad = []
            for li in layout.layer_indexes():
                info = layout.get_info(li)
                if not cell.begin_shapes_rec(li).at_end() and (info.layer, info.datatype) not in ROUTING_LAYERS:
                    bad.append(str(info))
            if bad:
                ok = False
                report.append(f"FAIL via cell {name} holds non-routing layers {bad}")
            via_cells.append(name)
            continue
        fp = fingerprint(layout, cell)
        known = index.get(fp)
        if not known:
            ok = False
            report.append(f"FAIL {name} x{counts[name]}: shapes match no library cell")
        elif name not in known:
            ok = False
            report.append(f"FAIL {name} x{counts[name]}: shapes are library cell {sorted(known)}")
        else:
            report.append(f"ok   {name} x{counts[name]} = library {name} ({fp[:12]})")
    lib_types = [n for n in counts if not n.startswith("VIA_")]
    log(f"Placed cells: {sum(counts[n] for n in lib_types)} instances of {len(lib_types)} library cells, "
        f"{sum(counts[n] for n in via_cells)} router vias of {len(via_cells)} via cells")
    # Top-cell shapes may be routing only: no device layers drawn in the top.
    for li in layout.layer_indexes():
        info = layout.get_info(li)
        if not top.shapes(li).is_empty() and (info.layer, info.datatype) not in ROUTING_LAYERS:
            ok = False
            report.append(f"FAIL top cell draws non-routing layer {info} ({top.shapes(li).size()} shapes)")
    return ok, via_cells, lib_types, counts


# ---------------------------------------------------------------- extraction
def flatten_vias(netlist, via_cells):
    """Router via cells are wiring: dissolve their circuits into the parents."""
    n = 0
    for name in via_cells:
        c = netlist.circuit_by_name(name)
        if c is not None:
            netlist.flatten_circuit(c)
            n += 1
    log(f"Dissolved {n} via cell circuits into the routing")


def extract(layout, top):
    lvs = db.LayoutVsSchematic(db.RecursiveShapeIterator(layout, top, []))
    lvs.include_floating_subcircuits = True
    layers = {}
    for name, n in METALS:
        d = lvs.make_polygon_layer(layout.layer(n, 0), name)
        p = lvs.make_polygon_layer(layout.layer(n, 2), name + ".pin")
        t = lvs.make_text_layer(layout.layer(n, 25), name + ".text")
        lvs.connect(d)
        lvs.connect(p)
        lvs.connect(d, p)
        lvs.connect(d, t)
        lvs.connect(p, t)
        layers[name] = d
    order = [m for m, _ in METALS]
    for i, (name, n) in enumerate(VIAS):
        v = lvs.make_polygon_layer(layout.layer(n, 0), name)
        lvs.connect(v)
        lvs.connect(layers[order[i]], v)
        lvs.connect(v, layers[order[i + 1]])
        layers[name] = v
    t0 = time.time()
    lvs.extract_netlist()
    log(f"Extracted in {time.time()-t0:.1f} s")
    return lvs, layers


def name_cell_pins(netlist, lib_types):
    """A library cell's pin takes the label text on its metal."""
    unnamed = []
    for name in lib_types:
        c = netlist.circuit_by_name(name)
        if c is None:
            continue
        for pin in list(c.each_pin()):
            net = c.net_for_pin(pin.id())
            label = net.name if net is not None else ""
            if not label:
                unnamed.append(f"{name}:{pin.id()}")
                continue
            c.rename_pin(pin.id(), label)
    return unnamed


# ---------------------------------------------------------------- reference
def json_module(path):
    with open(path) as f:
        return json.load(f)["modules"][TOP]


def bit_names(mod):
    names = {}
    for p, d in mod["ports"].items():
        for i, b in enumerate(d["bits"]):
            names.setdefault(b, p if len(d["bits"]) == 1 else f"{p}[{i}]")
    for n, d in mod["netnames"].items():
        for i, b in enumerate(d["bits"]):
            names.setdefault(b, n if len(d["bits"]) == 1 else f"{n}[{i}]")
    return names


def pin_list(conns, macro):
    pins = []
    for p, bits in conns.items():
        if len(bits) == 1:
            pins.append((p, bits[0]))
        else:
            for i, b in enumerate(bits):
                pins.append((f"{p}<{i}>" if macro else f"{p}[{i}]", b))
    return pins


def build_reference(pnl):
    """The powered sign-off netlist as a KLayout netlist; library cells are stubs."""
    names = bit_names(pnl)
    cells = collections.defaultdict(set)
    for c in pnl["cells"].values():
        for p, _ in pin_list(c["connections"], c["type"].startswith("RM_")):
            cells[c["type"]].add(p)
    ref = db.Netlist()
    stubs = {}
    for t in sorted(cells):
        c = db.Circuit()
        c.name = t
        ref.add(c)
        for p in sorted(cells[t]):
            c.connect_pin(c.create_pin(p), c.create_net(p))
        stubs[t] = c
    top = db.Circuit()
    top.name = TOP
    ref.add(top)
    nets = {}
    def net(bit):
        if not isinstance(bit, int):
            raise ValueError(f"constant connection {bit}")
        if bit not in nets:
            nets[bit] = top.create_net(names[bit])
        return nets[bit]
    used = {b for c in pnl["cells"].values() for bits in c["connections"].values() for b in bits}
    unused_ports = []
    for p, d in pnl["ports"].items():
        for i, b in enumerate(d["bits"]):
            pname = p if len(d["bits"]) == 1 else f"{p}[{i}]"
            if b not in used:
                unused_ports.append(pname)  # e.g. ena: a port no cell reads
                continue
            top.connect_pin(top.create_pin(pname), net(b))
    for n, c in pnl["cells"].items():
        stub = stubs[c["type"]]
        sc = top.create_subcircuit(stub, n)
        for p, b in pin_list(c["connections"], c["type"].startswith("RM_")):
            sc.connect_pin(stub.pin_by_name(p), net(b))
    return ref, set(cells), unused_ports


def top_labels(layout, top):
    out = set()
    for name, n in METALS:
        for s in top.shapes(layout.layer(n, 25)).each():
            if s.is_text():
                out.add(s.text_string)
    return out


def disconnect_dangling(netlist):
    """Disconnect nets that touch one cell pin and nothing else (no top pin).

    Applied to both netlists: CTS dummy loads leave a cell output on a stub of
    metal in the layout and unconnected in the netlist. Count is reported."""
    top = netlist.circuit_by_name(TOP)
    n = 0
    for net in list(top.each_net()):
        pins = list(net.each_subcircuit_pin())
        if len(pins) == 1 and net.pin_count() == 0:
            sp = pins[0]
            sp.subcircuit().disconnect_pin(sp.pin_id())
            n += 1
    return n


def powered_equals_unpowered(pnl, nl):
    """pnl.v without power pins must equal nl.v connection for connection."""
    pn, nn = bit_names(pnl), bit_names(nl)
    def conns(mod, names):
        out = {}
        for n, c in mod["cells"].items():
            out[n] = (c["type"], tuple(sorted((p, tuple(names[b] for b in bits))
                                              for p, bits in c["connections"].items() if p not in POWER)))
        return out
    a, b = conns(pnl, pn), conns(nl, nn)
    diff = [k for k in set(a) | set(b) if a.get(k) != b.get(k)]
    ports_a = {p: (d["direction"], len(d["bits"])) for p, d in pnl["ports"].items() if p not in POWER}
    ports_b = {p: (d["direction"], len(d["bits"])) for p, d in nl["ports"].items()}
    return len(a), diff[:10], len(diff), ports_a == ports_b


# ---------------------------------------------------------------- verilog
def write_verilog(lvs, nl_mod, lib_types, path):
    netlist = lvs.netlist()
    top = netlist.circuit_by_name(TOP)
    ref_name, inst_name = {}, {}
    xref = lvs.xref()
    if xref is not None:
        for cp in xref.each_circuit_pair():
            a, b = cp.first(), cp.second()
            if a is None or b is None or a.name != TOP:
                continue
            for p in xref.each_net_pair(cp):
                if p.first() is not None and p.second() is not None:
                    ref_name[p.first().cluster_id] = p.second().name
            for p in xref.each_subcircuit_pair(cp):
                if p.first() is not None and p.second() is not None:
                    inst_name[p.first().id()] = p.second().name
    # Top ports come from the labels on the top cell.
    port_bits = {}
    for pin in top.each_pin():
        net = top.net_for_pin(pin.id())
        if pin.name() in POWER:
            continue
        port_bits[pin.name()] = net
    def name_of(net):
        if net is None:
            return None
        for pn, pnet in port_bits.items():
            if pnet is not None and pnet.cluster_id == net.cluster_id:
                return pn
        if net.cluster_id in ref_name:
            return ref_name[net.cluster_id]
        return f"gds_net_{net.cluster_id}"
    # The interface is the sign-off netlist's; every labelled port bit must be in it.
    iface = {p: len(d["bits"]) for p, d in nl_mod["ports"].items()}
    bit_ok = {p if w == 1 else f"{p}[{i}]" for p, w in iface.items() for i in range(w)}
    stray = sorted(set(port_bits) - bit_ok)
    if stray:
        raise ValueError(f"top labels that are not ports: {stray}")
    port_bit_names = bit_ok
    def vname(s):
        if s in port_bit_names:
            return s
        return s if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", s) else f"\\{s} "
    dirs = {p: d["direction"] for p, d in nl_mod["ports"].items()}
    lines = [f"module {TOP} ({', '.join(iface)});"]
    for g, w in iface.items():
        rng = f"[{w-1}:0] " if w > 1 else ""
        lines.append(f" {dirs[g]} {rng}{g};")
    wires, body = set(), []
    lib = set(lib_types)
    for sc in top.each_subcircuit():
        cname = sc.circuit_ref().name
        if cname not in lib:
            raise ValueError(f"unexpected subcircuit {cname}")
        iname = inst_name.get(sc.id(), f"gds_inst_{sc.id()}")
        conns = collections.defaultdict(dict)
        for pin in sc.circuit_ref().each_pin():
            pn = pin.name()
            if pn in POWER:
                continue
            net = sc.net_for_pin(pin.id())
            m = re.fullmatch(r"(.*)<(\d+)>", pn)
            base, i = (m[1], int(m[2])) if m else (pn, None)
            conns[base][i] = name_of(net)
        parts = []
        for base in sorted(conns):
            bits = conns[base]
            if None in bits:
                n = bits[None]
                parts.append(f".{base}({vname(n) if n else ''})")
                if n:
                    wires.add(n)
            else:
                w = max(bits) + 1
                items = []
                for i in range(w - 1, -1, -1):
                    n = bits.get(i)
                    items.append(vname(n) if n else "1'bz")
                    if n:
                        wires.add(n)
                parts.append(f".{base}({{{', '.join(items)}}})")
        body.append(f" {cname} {vname(iname)} ({', '.join(parts)});")
    for w in sorted(wires - port_bit_names):
        lines.append(f" wire {vname(w)};")
    lines += body
    lines.append("endmodule")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return len(body)


# ---------------------------------------------------------------- planted faults
VIA_NETS = ["u_spi.sck_s[0]", "u_spi.sck_s[1]", "u_spi.sck_s[2]"]
SHORT_NETS = ["u_spi.sck_history[0]", "u_spi.sck_history[1]", "u_spi.sck_s[1]"]


def matched_nets(lvs):
    xref = lvs.xref()
    out = {}
    for cp in xref.each_circuit_pair():
        a, b = cp.first(), cp.second()
        if a is None or b is None or a.name != TOP:
            continue
        for p in xref.each_net_pair(cp):
            if p.first() is not None and p.second() is not None:
                out[p.second().name] = p.first()
    return out


def pick(nets, preferred):
    for n in preferred + sorted(nets):
        if n in nets and not n.startswith(("V", "clk")):
            yield n, nets[n]


def plant_via(lvs, layers, gds, out):
    nets = matched_nets(lvs)
    for name, net in pick(nets, VIA_NETS):
        for via, num in reversed(VIAS):
            cuts = lvs.shapes_of_net(net, layers[via], True)
            if not cuts.is_empty():
                cut = sorted(cuts.each(), key=lambda p: (p.bbox().left, p.bbox().bottom))[0].bbox()
                layout = db.Layout()
                layout.read(gds)
                top = layout.cell(TOP)
                li = layout.layer(num, 0)
                hits = [i for i in top.each_inst() if i.cell.name.startswith("VIA_")
                        and i.bbox().contains(cut.center()) and not i.cell.shapes(li).is_empty()]
                if len(hits) != 1:
                    continue
                hits[0].flatten()
                gone = [s for s in top.shapes(li).each_overlapping(cut) if s.bbox() == cut]
                if len(gone) != 1:
                    continue
                top.shapes(li).erase(gone[0])
                path = f"{out}/planted-via.gds"
                layout.write(path)
                um = cut.center().to_dtype(layout.dbu)
                msg = f"Deleted the {via} cut at ({um.x:.3f}, {um.y:.3f}) um on net {name}"
                log(msg)
                return path, msg
    raise RuntimeError("no via site found")


def macro_boxes(gds):
    layout = db.Layout()
    layout.read(gds)
    return db.Region([i.bbox() for i in layout.cell(TOP).each_inst() if i.cell.name.startswith("RM_")])


def plant_short(lvs, layers, gds, out):
    nets = matched_nets(lvs)
    m2 = layers["Metal2"]
    all_m2 = lvs.polygons_by_name("Metal2")
    all_m2.merged_semantics = True
    d = 600  # nm: wider than the Metal2 spacing
    for name, net in pick(nets, SHORT_NETS):
        ra = lvs.shapes_of_net(net, m2, True).merged()
        if ra.is_empty():
            continue
        # Only top-level routing of other nets: not the Metal2 inside the SRAM macros.
        macros = macro_boxes(gds)
        others = ((all_m2 - ra) - macros.sized(2000)).merged()
        near = others.interacting(ra.sized(d))
        for poly in sorted(near.each(), key=lambda p: (p.bbox().left, p.bbox().bottom))[:20]:
            rb = db.Region(poly)
            bridge = ra.sized(d) & rb.sized(d)
            if bridge.is_empty():
                continue
            c = sorted(bridge.each(), key=lambda p: (p.bbox().left, p.bbox().bottom))[0].bbox().center()
            bridge = bridge & db.Region(db.Box(c.x - 300, c.y - 300, c.x + 300, c.y + 300))
            third = (others - rb).interacting(bridge)
            if bridge.is_empty() or not third.is_empty():
                continue
            if ra.interacting(bridge).is_empty() or rb.interacting(bridge).is_empty():
                continue
            touch = rb & bridge.sized(10)
            other = lvs.probe_net(m2, touch.bbox().center()) if not touch.is_empty() else None
            layout = db.Layout()
            layout.read(gds)
            top = layout.cell(TOP)
            li = layout.layer(10, 0)
            for p in bridge.each():
                top.shapes(li).insert(p)
            path = f"{out}/planted-short.gds"
            layout.write(path)
            um = c.to_dtype(layout.dbu)
            oname = next((k for k, v in nets.items() if other is not None and v.cluster_id == other.cluster_id), None)
            if oname is None:
                oname = f"{other.expanded_name() if other else '?'} in {other.circuit().name if other else '?'}"
            msg = (f"Drew a Metal2 bridge ({bridge.area()/1e6:.3f} um2) at ({um.x:.3f}, {um.y:.3f}) um "
                   f"shorting net {name} to net {oname}")
            log(msg)
            return path, msg
    raise RuntimeError("no short site found")


# ---------------------------------------------------------------- main
def check(args):
    report = []
    layout = db.Layout()
    layout.read(args.gds)
    top = layout.cell(TOP)
    if top is None:
        log(f"No top cell {TOP}")
        return 2
    with open(args.gds, "rb") as f:
        log(f"GDS {args.gds} SHA256 {hashlib.sha256(f.read()).hexdigest()}")
    ok_id, via_cells, lib_types, counts = check_identity(layout, top, args.lib, report)
    with open(f"{args.out}/cells.txt", "w") as f:
        f.write("\n".join(report) + "\n")
    log("\n".join(r for r in report if r.startswith("FAIL")) or "Cell identity: every placed cell equals its library cell, shape for shape")
    lvs, layers = extract(layout, top)
    flatten_vias(lvs.netlist(), via_cells)
    lvs.netlist().make_top_level_pins()
    pnl, nl = json_module(args.pnl), json_module(args.nl)
    n, diff, ndiff, ports_ok = powered_equals_unpowered(pnl, nl)
    log(f"Powered netlist vs unpowered sign-off netlist: {n} instances, {ndiff} differ, ports equal {ports_ok}")
    ok_nl = ndiff == 0 and ports_ok
    ref, ref_cells, unused_ports = build_reference(pnl)
    labels = top_labels(layout, top)
    missing = [p for p in unused_ports if p not in labels]
    log(f"Ports no cell uses: {unused_ports}; labelled in the GDS: {[p for p in unused_ports if p in labels]}")
    ok_nl = ok_nl and not missing
    ref.write(f"{args.out}/reference.cir", db.NetlistSpiceWriter())
    ext = lvs.netlist()
    unnamed = name_cell_pins(ext, lib_types)
    if unnamed:
        log(f"FAIL library cell pins without a label (routing on internal cell metal): {unnamed[:10]}")
    for c in sorted(ref_cells | set(lib_types)):
        for nlst in (ext, ref):
            if nlst.circuit_by_name(c) is not None:
                nlst.blank_circuit(c)
    log(f"Single-pin stub nets disconnected: layout {disconnect_dangling(ext)}, netlist {disconnect_dangling(ref)}")
    lvs.reference = ref
    comp = db.NetlistComparer()
    comp.max_branch_complexity = 500
    comp.max_depth = 16
    t0 = time.time()
    match = lvs.compare(comp)
    log(f"Compared in {time.time()-t0:.1f} s: {'MATCH' if match else 'MISMATCH'}")
    ext.write(f"{args.out}/extracted.cir", db.NetlistSpiceWriter())
    lvs.write(f"{args.out}/layout.lvsdb")
    summarize(lvs, args.out)
    count = write_verilog(lvs, nl, lib_types, f"{args.out}/extracted.v")
    log(f"Wrote {args.out}/extracted.v: {count} instances")
    good = ok_id and ok_nl and match and not unnamed
    log("LAYOUT-EQ " + ("PASS" if good else "FAIL"))
    if args.plant and good:
        msgs = [plant_via(lvs, layers, args.gds, args.out)[1], plant_short(lvs, layers, args.gds, args.out)[1]]
        with open(f"{args.out}/planted.txt", "w") as f:
            f.write("\n".join(msgs) + "\n")
    return 0 if good else 1


def summarize(lvs, out):
    xref = lvs.xref()
    lines = []
    for cp in xref.each_circuit_pair():
        a, b = cp.first(), cp.second()
        name = (a or b).name
        if cp.status() != db.NetlistCrossReference.Match or name == TOP:
            lines.append(f"circuit {a.name if a else '-'} <-> {b.name if b else '-'}: {cp.status()}")
        if name != TOP:
            continue
        st = collections.Counter()
        bad = []
        for p in xref.each_net_pair(cp):
            st[str(p.status())] += 1
            if p.status() != db.NetlistCrossReference.Match:
                bad.append(f"net {p.first().expanded_name() if p.first() else '-'} <-> "
                           f"{p.second().expanded_name() if p.second() else '-'}: {p.status()}")
        sst = collections.Counter(str(p.status()) for p in xref.each_subcircuit_pair(cp))
        lines.append(f"top nets: {dict(st)}; instances: {dict(sst)}")
        lines += bad[:40]
    with open(f"{out}/compare.txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    log("\n".join(lines[:20]))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("gds")
    c.add_argument("pnl")
    c.add_argument("nl")
    c.add_argument("out")
    c.add_argument("--lib", action="append", required=True)
    c.add_argument("--plant", action="store_true", help="after a match, write planted-via.gds and planted-short.gds")
    args = ap.parse_args()
    sys.exit(check(args))


if __name__ == "__main__":
    main()
