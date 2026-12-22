#!/usr/bin/env python3
"""Timed SRAM macros for gate-level simulation (silicon checks, 21 Dec 2026).

Icarus cannot apply the SDF entries of the four SRAM macros (bus-bit IOPATHs such
as "A_CLK A_DOUT[0]" against the model's vector path), so every earlier gate-level
run used the vendor model untimed. This script takes the layout's own SDF for one
corner and writes, for each macro instance, a Verilog shell around the vendor's
behavioural core (RM_IHPSG13_1P_core_behavioral_bm_bist.v) that applies:

  * the wire delay into each macro input pin (the SDF's INTERCONNECT to that pin),
  * the clock-to-output delay of each A_DOUT bit, rise and fall (the SDF's IOPATH),
  * every SETUP, HOLD and WIDTH check the SDF gives for the functional port, with
    its COND, checked at run time. A violation prints
        "SRAM timing violation: <KIND> <pin> ..."
    The check window for a pin is [clk - max(setup, 0), clk + hold): a negative
    setup limit is treated as 0 (stricter than the macro needs).
  * a check that the BIST port stays disabled (A_BIST_EN low) after time 0.

Nothing in the design changes. The outputs are a renamed copy of the netlist (each
macro instance gets its own cell type, RMT_<n>, so each can carry its own delays),
the SDF without the macro cells and without the wire entries into macro pins (both
now applied by the shell), and the shell file.

  python3 sram_timed.py SDF NETLIST OUTDIR
"""
import re
import sys
from pathlib import Path

AW = {"RM_IHPSG13_1P_512x16_c2_bm_bist": 9, "RM_IHPSG13_1P_1024x16_c2_bm_bist": 10}
INPUTS = ["A_CLK", "A_MEN", "A_WEN", "A_REN", "A_ADDR", "A_DIN", "A_DLY", "A_BM",
          "A_BIST_CLK", "A_BIST_EN", "A_BIST_MEN", "A_BIST_WEN", "A_BIST_REN",
          "A_BIST_ADDR", "A_BIST_DIN", "A_BIST_BM"]


def width(pin, aw):
    if pin in ("A_ADDR", "A_BIST_ADDR"):
        return aw
    if pin in ("A_DIN", "A_BM", "A_DOUT", "A_BIST_DIN", "A_BIST_BM"):
        return 16
    return 1


def triple(s):
    """(min:typ:max) -> (typ, max); empty fields fall back to the others."""
    v = [float(x) for x in s.split(":") if x.strip()]
    return v[len(v) // 2], max(v)


def esc_inst(sdf_inst):
    # u_core\.u_imem0\.g512\.sram -> u_core.u_imem0.g512.sram
    return sdf_inst.replace("\\", "")


def main():
    sdf_path, nl_path, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    sdf = sdf_path.read_text()

    # 1. macro CELL blocks
    cell_re = re.compile(r'\n \(CELL\n  \(CELLTYPE "(RM_IHPSG13[^"]*)"\)\n  \(INSTANCE (\S+)\)(.*?)\n \)(?=\n)', re.S)
    macros = {}
    for m in cell_re.finditer(sdf):
        ctype, inst, body = m.group(1), esc_inst(m.group(2)), m.group(3)
        iop = {}
        for a in re.finditer(r"\(IOPATH A_CLK A_DOUT\[(\d+)\] \(([^)]*)\) \(([^)]*)\)\)", body):
            iop[int(a.group(1))] = (triple(a.group(2))[0], triple(a.group(3))[0])
        checks = []   # (kind, cond or None, edge, pin, bit, limit)
        for c in re.finditer(r"\((SETUP|HOLD) (?:\(COND (\w+) )?\((pos|neg)edge (A_\w+)(?:\[(\d+)\])?\)\)? "
                             r"(?:\(COND \w+ )?\(posedge (A_\w+)\)\)? \(([^)]*)\)\)", body):
            kind, cond, edge, pin, bit, clk, lim = c.groups()
            if clk != "A_CLK":
                continue
            checks.append((kind, cond, edge, pin, int(bit) if bit is not None else None, triple(lim)[1]))
        wid = [triple(w.group(1))[1] for w in re.finditer(r"\(WIDTH \(posedge A_CLK\) \(([^)]*)\)\)", body)]
        bist = len(re.findall(r"A_BIST_CLK", body))
        macros[inst] = dict(ctype=ctype, iop=iop, checks=checks, width=max(wid) if wid else 0.0, bist=bist)
    if len(macros) != 4:
        sys.exit(f"expected 4 macro instances in the SDF, found {len(macros)}")

    # 2. wire delays into macro pins, from the top cell's INTERCONNECT entries
    ic_re = re.compile(r"\n    \(INTERCONNECT (\S+) (u_core\S+?\\\.sram)\.(A_\w+)(?:\[(\d+)\])? \(([^)]*)\) \(([^)]*)\)\)")
    wires = {i: {} for i in macros}
    for m in ic_re.finditer(sdf):
        inst = esc_inst(m.group(2))
        bit = int(m.group(4)) if m.group(4) is not None else 0
        wires[inst][(m.group(3), bit)] = (triple(m.group(5))[0], triple(m.group(6))[0])
    n_ic = sum(len(v) for v in wires.values())

    # 3. the SDF without the macro cells and the wire entries into macro pins
    stripped = cell_re.sub("", sdf)
    stripped, n_rm = ic_re.subn("", stripped)
    assert n_rm == n_ic, (n_rm, n_ic)
    (out / "cells_sram_timed.sdf").write_text(stripped)

    # 4. netlist copy with one cell type per macro instance
    nl = nl_path.read_text()
    names = {}
    for k, inst in enumerate(sorted(macros)):
        ctype = macros[inst]["ctype"]
        names[inst] = f"RMT_{k}_" + re.sub(r"\W", "_", inst)
        pat = re.compile(r"^(\s*)" + re.escape(ctype) + r"(\s+\\" + re.escape(inst) + r"\s)", re.M)
        nl, n = pat.subn(r"\g<1>" + names[inst] + r"\g<2>", nl)
        if n != 1:
            sys.exit(f"netlist: {n} instances of {inst}")
    (out / "netlist_sram_timed.v").write_text(nl)

    # 5. the shells
    v = ["// Generated by test/sram_timed.py from " + sdf_path.name + ". Do not edit.",
         "`timescale 1ns / 1ps"]
    report = []
    for inst in sorted(macros):
        mm = macros[inst]
        aw = AW[mm["ctype"]]
        name = names[inst]
        v.append(f"\n// {inst} ({mm['ctype']})")
        v.append(f"module {name} (" + ", ".join(INPUTS + ["A_DOUT"]) + ");")
        for p in INPUTS:
            w = width(p, aw)
            v.append(f"  input {'[%d:0] ' % (w - 1) if w > 1 else ''}{p};")
        v.append("  output [15:0] A_DOUT;")
        # input wire delays
        for p in INPUTS:
            w = width(p, aw)
            v.append(f"  wire {'[%d:0] ' % (w - 1) if w > 1 else ''}{p}_d;")
            for b in range(w):
                r, f = wires[inst].get((p, b), (0.0, 0.0))
                sel = f"[{b}]" if w > 1 else ""
                v.append(f"  assign #({r:.3f}, {f:.3f}) {p}_d{sel} = {p}{sel};")
        v.append("  wire [15:0] q;")
        v.append(f"  SRAM_1P_behavioral_bm_bist #(.P_DATA_WIDTH(16), .P_ADDR_WIDTH({aw})) i_SRAM_1P_behavioral_bm_bist (")
        v.append("    " + ", ".join(f".{p}({p}_d)" for p in INPUTS) + ", .A_DOUT(q));")
        if len(mm["iop"]) != 16:
            sys.exit(f"{inst}: {len(mm['iop'])} DOUT IOPATHs")
        for b in range(16):
            r, f = mm["iop"][b]
            v.append(f"  assign #({r:.3f}, {f:.3f}) A_DOUT[{b}] = q[{b}];")
        # checks
        conds = {None: "1'b1", "A_MEN": "A_MEN_d",
                 "A_RW_ACCESS": "((A_WEN_d || A_REN_d) && A_MEN_d)",
                 "A_W_ACCESS": "(A_WEN_d && A_MEN_d)"}
        v.append("  realtime t_clk = -1.0;")
        v.append("  reg [7:0] c_at_clk = 0;   // conds sampled at the last clock edge")
        v.append("  integer nviol = 0, nchk = 0;")
        v.append("  task viol(input [8*8-1:0] kind, input [8*16-1:0] pin, input realtime lim, input realtime got);")
        v.append("    begin nviol = nviol + 1;")
        v.append("      if (nviol <= 200) $display(\"SRAM timing violation: %0s %0s at %.3f ns in %m: limit %.3f ns, got %.3f ns\", kind, pin, $realtime, lim, got);")
        v.append("    end endtask")
        cond_list = [None, "A_MEN", "A_RW_ACCESS", "A_W_ACCESS"]
        # group limits per (pin, bit)
        lims = {}
        for kind, cond, edge, pin, bit, lim in mm["checks"]:
            key = (pin, bit if bit is not None else 0)
            d = lims.setdefault(key, {"cond": cond, "SETUP": {}, "HOLD": {}})
            d[kind][edge] = lim
            if d["cond"] != cond:
                sys.exit(f"{inst} {key}: two conds")
        n_set = sum(len(d["SETUP"]) for d in lims.values())
        n_hold = sum(len(d["HOLD"]) for d in lims.values())
        clk_lines = []
        for (pin, bit), d in sorted(lims.items()):
            w = width(pin, aw)
            sig = f"{pin}_d[{bit}]" if w > 1 else f"{pin}_d"
            tag = f"{pin}[{bit}]" if w > 1 else pin
            var = re.sub(r"\W", "_", tag)
            ci = cond_list.index(d["cond"])
            su_r, su_f = max(d["SETUP"].get("pos", 0.0), 0.0), max(d["SETUP"].get("neg", 0.0), 0.0)
            ho_r, ho_f = d["HOLD"].get("pos", 0.0), d["HOLD"].get("neg", 0.0)
            v.append(f"  realtime t_{var} = -1.0; reg e_{var} = 0;")
            v.append(f"  always @({sig}) begin t_{var} = $realtime; e_{var} = ({sig} === 1'b0);")
            # hold: change too soon after a clock edge at which the check was enabled
            hl = f"(e_{var} ? {ho_f:.3f} : {ho_r:.3f})"
            v.append(f"    if (t_clk >= 0 && c_at_clk[{ci}] && $realtime - t_clk < {hl}) "
                     f"viol(\"HOLD\", \"{tag}\", {hl}, $realtime - t_clk);")
            v.append("  end")
            sl = f"(e_{var} ? {su_f:.3f} : {su_r:.3f})"
            clk_lines.append(f"      if (c[{ci}] && t_{var} >= 0) begin nchk = nchk + 1; "
                             f"if ($realtime - t_{var} < {sl}) viol(\"SETUP\", \"{tag}\", {sl}, $realtime - t_{var}); end")
        v.append("  reg [7:0] c;")
        v.append("  always @(posedge A_CLK_d) begin")
        v.append("      c = {4'b0, " + ", ".join(conds[x] for x in reversed(cond_list)) + "};")
        v.extend(clk_lines)
        v.append("      t_clk = $realtime; c_at_clk = c;")
        v.append("      if (nchk == 1000 || nchk == 100000 || nchk == 10000000) $display(\"SRAM timing checks in %m: %0d setup checks so far, %0d violations\", nchk, nviol);")
        v.append("  end")
        v.append(f"  always @(negedge A_CLK_d) if (t_clk >= 0 && $realtime - t_clk < {mm['width']:.3f}) "
                 f"viol(\"WIDTH\", \"A_CLK\", {mm['width']:.3f}, $realtime - t_clk);")
        v.append("  always @(A_BIST_EN_d) if ($realtime > 0 && A_BIST_EN_d !== 1'b0) viol(\"BIST_EN\", \"A_BIST_EN\", 0.0, 0.0);")
        v.append("  always @(A_DLY_d) if ($realtime > 0 && A_DLY_d !== 1'b1) viol(\"A_DLY\", \"A_DLY\", 0.0, 0.0);")
        tco = [mm["iop"][b] for b in range(16)]
        lo = min(min(x) for x in tco); hi = max(max(x) for x in tco)
        msg = (f"SRAM timing loaded: {inst} from {sdf_path.name}: clk->DOUT {lo:.3f}-{hi:.3f} ns, "
               f"{n_set} setup and {n_hold} hold limits, width {mm['width']:.3f} ns, "
               f"{len(wires[inst])} input wire delays")
        v.append(f"  initial $display(\"{msg}\");")
        v.append("endmodule")
        report.append(msg + f"; worst hold limit {max([l for k, _, _, _, _, l in mm['checks'] if k == 'HOLD']):.3f} ns, "
                      f"worst setup limit {max([l for k, _, _, _, _, l in mm['checks'] if k == 'SETUP']):.3f} ns")
    (out / "sram_timed.v").write_text("\n".join(v) + "\n")
    (out / "sram_timed.txt").write_text("\n".join(report) + "\n")
    print("\n".join(report))
    print(f"wire delays into macro pins moved from the SDF to the shells: {n_ic}")


if __name__ == "__main__":
    main()
