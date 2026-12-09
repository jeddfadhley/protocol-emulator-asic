#!/usr/bin/env python3
"""Check pad release and bounded output reset in the flattened synthesis RTL.

A release must hold *each* source of the pad-data cone, including a control
masked at the settled output. The release check holds inputs stable across the edge.
Reset compares observable pad values on both edges of the second reset clock.
SRAM outputs and synthesis don't-cares are unconstrained. A witness from unreachable state
is possible. The check measures neither propagation delay nor pulse width.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml
import z3


@dataclass(frozen=True)
class Finding:
    check: str
    detail: str
    known_on_v5_final: bool = False


def elaborate():
    project = yaml.safe_load(Path("info.yaml").read_text())["project"]
    top = project["top_module"]
    sources = " ".join(f'"src/{name}"' for name in project["source_files"])
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp, "lint.ys")
        netlist = Path(tmp, "lint.json")
        # Check before opt can resolve a driver conflict or remove a latch.
        script.write_text(f"""read_verilog -sv -DSYNTHESIS {sources}
hierarchy -check -top {top}
proc -noopt
flatten
check -assert
select -assert-none t:$dlatch* t:$adlatch* t:$sr t:$_DLATCH* t:$_SR_*
opt
memory_map
techmap
opt
dffunmap
setundef -anyseq
aigmap
opt_clean
write_json "{netlist}"
""")
        subprocess.run(["yosys", "-Q", "-q", "-s", script], check=True)
        return json.loads(netlist.read_text())["modules"][top]


class Circuit:
    def __init__(self, module):
        self.ports = {p: v["bits"] for p, v in module["ports"].items()}
        self.inputs = {b for port in module["ports"].values() if port["direction"] == "input"
                       for b in port["bits"]}
        self.clk, = self.ports["clk"]
        self.reset, = self.ports["rst_n"]
        self.logic = {}
        self.flops = {}
        self.opaque = set()
        self.names = {}
        for name, net in module["netnames"].items():
            if not net["hide_name"]:
                for i, b in enumerate(net["bits"]):
                    self.names[b] = f"{name}[{i}]" if len(net["bits"]) > 1 else name
        for c in module["cells"].values():
            kind, pins = c["type"], c["connections"]
            if kind in ("$_AND_", "$_NOT_"):
                self.logic[pins["Y"][0]] = tuple(pins[p][0] for p in ("A", "B") if p in pins)
            elif ff := re.fullmatch(r"\$_DFF_([PN])(?:([PN])([01]))?_", kind):
                self.flops[pins["Q"][0]] = (pins, ff.groups())
            elif kind != "$scopeinfo":
                # Unknown sequential logic/macros may produce any value.
                for pin, direction in c["port_directions"].items():
                    if direction == "output":
                        self.opaque.update(pins[pin])

    @cache
    def frontier(self, bit):
        """Stop at the first register, macro, or primary input on each path."""
        if bit in ("x", "z"):
            raise ValueError(f"undefined {bit} source in an output cone")
        if bit not in self.logic:
            return {bit} if isinstance(bit, int) else set()
        return set().union(*(self.frontier(b) for b in self.logic[bit]))

    def frame(self, leaf):
        @cache
        def expr(bit):
            if bit in ("0", "1"):
                return z3.BoolVal(bit == "1")
            if bit in ("x", "z"):
                raise ValueError(f"undefined {bit} in pad or flop input logic")
            if bit not in self.logic:
                return leaf(bit)
            terms = [expr(b) for b in self.logic[bit]]
            return z3.Not(terms[0]) if len(terms) == 1 else z3.And(*terms)
        return expr

    def update(self, b, frame, rising):
        pins, (polarity, reset_pol, reset_value) = self.flops[b]
        if pins["C"] != [self.clk]:
            raise ValueError(f"unsupported clock on output-cone flop {self.names.get(b, b)}")
        value = frame(pins["D"][0]) if rising == (polarity == "P") else frame(b)
        if reset_pol:
            active = frame(pins["R"][0]) == (reset_pol == "P")
            value = z3.If(active, reset_value == "1", value)
        return value

    def check_edge(self, rising):
        edge = "posedge" if rising else "negedge"
        findings = []

        def old_leaf(b):
            if b == self.clk:
                return z3.BoolVal(not rising)
            return z3.Bool(f"in_{b}" if b in self.inputs else f"q_{b}")

        old = self.frame(old_leaf)

        def next_leaf(b):
            if b == self.clk:
                return z3.BoolVal(rising)
            if b in self.flops:
                return self.update(b, old, rising)
            if b in self.opaque:
                return z3.Bool(f"next_{b}")
            return old(b)

        after = self.frame(next_leaf)
        for i, (oe, data) in enumerate(zip(self.ports["uio_oe"], self.ports["uio_out"], strict=True)):
            solver = z3.Solver()
            solver.add(old(oe), z3.Not(after(oe)))
            # A witness for an expected source could hide a different source
            # that changes in another model. Query each source independently.
            for b in sorted(self.frontier(data)):
                name = self.names.get(b, str(b))
                known = rising and i < 8 and b in self.flops and name in (
                    f"u_core.pad_if_low[{i}]", f"u_core.pad_if_high[{i}]")
                for reset_n in (False, True):
                    if satisfiable(solver, old(self.reset) == reset_n, old(b) != after(b)):
                        findings.append(Finding("Pad release", f"uio[{i}] {edge}: OE falls while "
                                                f"{name} changes (rst_n={int(reset_n)})", known))

        for port in ("uio_out", "uio_oe", "uo_out"):
            for i, bit in enumerate(self.ports[port]):
                for b in sorted(self.frontier(bit)):
                    if rising and b in self.opaque:
                        findings.append(Finding("Output driver", f"{port}[{i}]: opaque output driver "
                                                f"{self.names.get(b, b)}"))
        return findings

    def reset_frame(self, copy, step, previous=None):
        """Frame zero precedes the first rising edge with rst_n already low."""
        rising = step % 2 == 1

        def leaf(b):
            if b == self.reset:
                return z3.BoolVal(False)
            if b == self.clk:
                return z3.BoolVal(rising)
            if b in self.inputs:
                return z3.Bool(f"in_{step}_{b}")  # same input history in both copies
            if previous is not None and b in self.flops:
                return z3.simplify(self.update(b, previous, rising))
            # Arbitrary initial flop state, fresh independent macro/undef outputs.
            return z3.Bool(f"{copy}_{step}_{b}")

        return self.frame(leaf)

    def reset_masks(self, frame, solver):
        """Prove masking at the first reset posedge, even for a stale data flop."""
        evidence = []
        for port in ("uio_out", "uo_out"):
            for i, data in enumerate(self.ports[port]):
                sources = sorted(self.frontier(data) & self.flops.keys())
                if not sources:
                    continue
                oe = self.ports["uio_oe"][i] if port == "uio_out" else "1"
                if not satisfiable(solver, frame(oe)):
                    names = ", ".join(self.names.get(b, str(b)) for b in sources)
                    evidence.append(f"First posedge: uio_oe[{i}] is 0, masking {names}.")
                    continue
                for source in sources:
                    # Cut this Q at the pad cone and compare its two cofactors,
                    # keeping all other Qs at their actual post-edge values.
                    def forced_drive(value):
                        forced = self.frame(lambda b: z3.BoolVal(value) if b == source else frame(b))
                        return z3.And(forced(oe), forced(data))

                    if not satisfiable(solver, forced_drive(False) != forced_drive(True)):
                        name = self.names.get(source, str(source))
                        evidence.append(f"First posedge: forcing {name} to 0 vs 1 gives "
                                        f"equal driven values at {port}[{i}].")
        return evidence

    def check_reset(self):
        solver = z3.Solver()
        left, right = (self.reset_frame(copy, 0) for copy in ("left", "right"))
        findings = []
        for step, edge in enumerate(("posedge", "negedge", "posedge", "negedge"), start=1):
            left = self.reset_frame("left", step, left)
            right = self.reset_frame("right", step, right)
            if step == 1:
                masks = self.reset_masks(left, solver)
            if step <= 2:
                continue
            for port in ("uio_oe", "uio_out", "uo_out"):
                for i, bit in enumerate(self.ports[port]):
                    a, b = left(bit), right(bit)
                    pad = f"{port}[{i}]"
                    if port == "uio_out":
                        oe = self.ports["uio_oe"][i]
                        a, b = z3.And(left(oe), a), z3.And(right(oe), b)
                        pad = f"uio[{i}] (OE & data)"
                    if satisfiable(solver, a != b):
                        findings.append(Finding("Output reset", f"{pad} depends on prior state "
                                                f"or opaque data at reset clock 2 {edge}"))
        return findings, masks


def satisfiable(solver, *assumptions):
    result = solver.check(*assumptions)
    if result == z3.unknown:
        raise RuntimeError(solver.reason_unknown())
    return result == z3.sat


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect-a16", action="store_true",
                        help="accept the documented v5-final pad release findings")
    args = parser.parse_args()
    try:
        circuit = Circuit(elaborate())
    except subprocess.CalledProcessError:
        print("**FAIL — Yosys elaboration, driver and latch checks.** See the Yosys error above.")
        return 1
    print("**PASS — Yosys driver and latch checks**")
    try:
        findings = circuit.check_edge(True) + circuit.check_edge(False)
        reset_findings, masks = circuit.check_reset()
        findings.extend(reset_findings)
    except (ValueError, RuntimeError) as error:
        print(f"\n**ERROR — Pad and reset analysis could not finish**\n\n{error}")
        return 2
    unexpected = 0
    for check in ("Pad release", "Output driver", "Output reset"):
        group = [f for f in findings if f.check == check]
        expected = sum(f.known_on_v5_final for f in group) if args.expect_a16 else 0
        failures = len(group) - expected
        unexpected += failures
        print(f"\n**{'FAIL' if failures else 'PASS'} — {check}** ({failures} unexpected, {expected} expected)\n")
        if check == "Output reset":
            print("Compared OE, OE & data, and dedicated pad values on both edges of reset clock 2.")
            for mask in masks:
                print(f"- {mask}")
        for f in group:
            status = "EXPECTED v5-final" if args.expect_a16 and f.known_on_v5_final else "FAIL"
            print(f"- {status} `{f.detail}`")
    print(f"\nChecked {len(circuit.ports['uio_oe'])} bidirectional pads on both edges "
          f"and reset on all output cones. {len(findings)} findings, {unexpected} unexpected.")
    return int(bool(unexpected))


if __name__ == "__main__":
    sys.exit(main())
