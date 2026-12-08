# SPDX-License-Identifier: Apache-2.0
"""Factor an emitted tt_x/tt_xh pair at every clocked assignment for ni_pad.sh.

One miter compares the combinational cones for all shared Q, including every
D and every design output. The other keeps the actual edge/enable on each
flip-flop and compares all Q for arbitrary shared D on every half clock.
"""
from pathlib import Path
import re
import sys


IDENT = r"(?:\\[^\s]+|\w+)"
REG = re.compile(rf"^  reg(?:\s+\[(\d+):(\d+)\])?\s+({IDENT})\s*(?:=[^;]*)?;", re.M)
SELECT = re.compile(rf"({IDENT})\s*(?:\[(\d+)(?::(\d+))?\])?")
# Yosys write_verilog emits exactly one nonblocking assignment per clocked
# block. Accept its optional begin/end, fail closed for other processes.
ALWAYS = re.compile(
    r"^(  always @\((?:(?:pos|neg)edge clk|\$global_clock)\)(?: if \(ni_(?:rise|fall)\))?)"
    r"( begin)?\n\s+([^;\n]+?)\s+<=\s+([^;]+);(?(2)\n  end)$", re.M)


def cut(path, module, prefix):
    src = path.read_text()
    widths = {name: abs(int(hi) - int(lo)) + 1 if hi else 1
              for hi, lo, name in REG.findall(src)}
    blocks = list(ALWAYS.finditer(src))
    if not blocks or len(blocks) != len(re.findall(r"^  always\s+@", src, re.M)):
        raise ValueError(f"unhandled clocked block in {path}")
    state, offsets, clocked = [], [], set()
    total = 0
    for block in blocks:
        lhs = block[3].strip()
        name, start, end = SELECT.fullmatch(lhs).groups()
        width = widths[name] if start is None else abs(int(start) - int(end or start)) + 1
        clocked.add(name)
        state.append((lhs, width))
        offsets.append(f"[{total} +: {width}]")
        total += width
    if len(set(state)) != len(state):
        raise ValueError(f"multiple clocked assignments to the same state in {path}")

    for mode in ("comb", "seq"):
        src_pos = 0
        pieces = []
        for block, bits in zip(blocks, offsets):
            clock, _, lhs, rhs = block.groups()
            # Trailing space terminates escaped Verilog identifiers.
            lhs = lhs.strip() + " "
            pieces.append(src[src_pos:block.start()])
            if mode == "comb":
                pieces.extend((f"  assign {lhs} = ni_q{bits};\n", f"  assign ni_d{bits} = {rhs};"))
            else:
                pieces.extend((f"{clock}\n    {lhs} <= ni_d{bits};\n", f"  assign ni_q{bits} = {lhs};"))
            src_pos = block.end()
        pieces.append(src[src_pos:])
        out = "".join(pieces)
        if mode == "comb":
            # Q is driven continuously by the cut input in this copy.
            out = REG.sub(lambda m: m[0].replace(" reg", " wire", 1)
                          if m[3] in clocked else m[0], out)
        header = f"module {module}("
        common = "ni_rise, ni_fall, " if mode == "comb" and module == "tt_x" else ""
        out = out.replace(header, f"module {prefix}_{mode}({common}ni_d, ni_q, ", 1)
        end = out.index(");") + 2
        ports = "\n  input ni_rise, ni_fall;" if common else ""
        dp, qp = ("output", "input") if mode == "comb" else ("input", "output")
        ports += f"\n  {dp} [{total - 1}:0] ni_d;\n  {qp} [{total - 1}:0] ni_q;\n"
        out = out[:end] + ports + out[end:]
        (path.parent / f"{prefix}_{mode}.v").write_text(out)
    return state, total


def main(directory):
    a = cut(directory / "tt_x.v", "tt_x", "ni_ref")
    b = cut(directory / "tt_xh.v", "tt_xh", "ni_half")
    if a != b:
        raise ValueError("the clock rewrite changed the order, identities or widths of the flip-flops")
    (directory / "ni_xh_width.vh").write_text(f"`define NI_XH_WIDTH {a[1]}\n")
    print(f"== ni_xh: {len(a[0])} clocked assignments, {a[1]} state bits")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
