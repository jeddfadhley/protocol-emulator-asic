"""A small evaluator for the ASCII AIGER files aig.ys writes (step B4).

`Aig(path_aag, path_map)` reads the graph; `.eval(**ports)` evaluates it on
numpy integer arrays (one element per point, every port as an integer) and
returns {output port: integer array}. `.verilog(name)` writes the same graph
back as Verilog, so aig_eq.ys can prove the file and this reader equal to the
Verilog source by SAT (`python3 aig.py --verilog` does that step's input).
"""

import sys

import numpy as np


class Aig:
    def __init__(self, aag, amap):
        with open(aag) as f:
            lines = f.read().split("\n")
        hdr = lines[0].split()
        assert hdr[0] == "aag", "not an ASCII AIGER file"
        m, i, l, o, a = map(int, hdr[1:6])
        assert l == 0, "latches: not combinational"
        self.inputs = [int(lines[1 + k]) for k in range(i)]
        self.outputs = [int(lines[1 + i + k]) for k in range(o)]
        self.ands = [tuple(map(int, lines[1 + i + o + k].split())) for k in range(a)]
        self.maxvar = m
        self.in_port, self.out_port = {}, {}     # index -> (name, bit)
        with open(amap) as f:
            for ln in f:
                p = ln.split()
                if not p:
                    continue
                kind, idx, bit, name = p[0], int(p[1]), int(p[2]), p[3]
                if kind == "input":
                    self.in_port[idx] = (name, bit)
                elif kind == "output":
                    self.out_port[idx] = (name, bit)
                else:
                    raise ValueError(f"unexpected map entry {ln!r}")
        assert sorted(self.in_port) == list(range(i)) and sorted(self.out_port) == list(range(o))
        defined = {0} | {lit >> 1 for lit in self.inputs}
        for lhs, r0, r1 in self.ands:            # topological order (checked)
            assert lhs % 2 == 0 and r0 >> 1 in defined and r1 >> 1 in defined, "AND gates out of order"
            defined.add(lhs >> 1)
        for lit in self.outputs:
            assert lit >> 1 in defined

    def eval(self, **ports):
        n = max(np.size(v) for v in ports.values())
        val = [None] * (self.maxvar + 1)
        val[0] = np.zeros(n, dtype=bool)
        for k, lit in enumerate(self.inputs):
            name, bit = self.in_port[k]
            val[lit >> 1] = np.broadcast_to((np.asarray(ports[name], dtype=np.int64) >> bit) & 1, (n,)).astype(bool)

        def get(lit):
            v = val[lit >> 1]
            return ~v if lit & 1 else v

        for lhs, r0, r1 in self.ands:
            val[lhs >> 1] = get(r0) & get(r1)
        out = {}
        for k, lit in enumerate(self.outputs):
            name, bit = self.out_port[k]
            out[name] = out.get(name, np.zeros(n, dtype=np.int64)) | (get(lit).astype(np.int64) << bit)
        return out

    def verilog(self, module):
        widths = {}
        for d in (self.in_port, self.out_port):
            for name, bit in d.values():
                widths[name] = max(widths.get(name, 0), bit + 1)
        ins = sorted({n for n, _ in self.in_port.values()})
        outs = sorted({n for n, _ in self.out_port.values()})
        v = [f"module {module} ("]
        v += [f"  input wire [{widths[n] - 1}:0] {n}," for n in ins]
        v += [f"  output wire [{widths[n] - 1}:0] {n}{',' if k < len(outs) - 1 else ''}" for k, n in enumerate(outs)]
        v.append(");")
        v.append(f"  wire [{self.maxvar}:0] v;")
        v.append("  assign v[0] = 1'b0;")

        def lit(x):
            return f"~v[{x >> 1}]" if x & 1 else f"v[{x >> 1}]"

        for k, l_ in enumerate(self.inputs):
            name, bit = self.in_port[k]
            v.append(f"  assign v[{l_ >> 1}] = {name}[{bit}];")
        for lhs, r0, r1 in self.ands:
            v.append(f"  assign v[{lhs >> 1}] = {lit(r0)} & {lit(r1)};")
        for k, l_ in enumerate(self.outputs):
            name, bit = self.out_port[k]
            v.append(f"  assign {name}[{bit}] = {lit(l_)};")
        for name in outs:                         # output bits the graph never sets are 0
            have = {b for n, b in self.out_port.values() if n == name}
            for b in range(widths[name]):
                if b not in have:
                    v.append(f"  assign {name}[{b}] = 1'b0;")
        v.append("endmodule")
        return "\n".join(v) + "\n"


if __name__ == "__main__":
    # python3 aig.py --verilog: build/<m>_aig.v for each graph, for aig_eq.ys
    assert sys.argv[1:] == ["--verilog"]
    for m in ("obl_word", "ni_rule"):
        g = Aig(f"build/{m}.aag", f"build/{m}.map")
        with open(f"build/{m}_aig.v", "w") as f:
            f.write(g.verilog(f"{m}_aig"))
