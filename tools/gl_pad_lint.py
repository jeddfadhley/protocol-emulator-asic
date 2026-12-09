#!/usr/bin/env python3
"""Check one clock edge from arbitrary state in the flattened synthesis RTL.

A release must hold *each* source of the pad-data cone, including a control
masked at the settled output. Primary inputs are stable across each edge.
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

    def check_edge(self, rising):
        edge = "posedge" if rising else "negedge"
        findings = []

        def old_state(copy):
            def leaf(b):
                if b == self.clk:
                    return z3.BoolVal(not rising)
                return z3.Bool(f"in_{b}" if b in self.inputs else f"{copy}_{b}")
            return self.frame(leaf)

        old = old_state("q")
        other = old_state("other")

        def update(b, frame):
            pins, (polarity, reset_pol, reset_value) = self.flops[b]
            if pins["C"] != [self.clk]:
                raise ValueError(f"unsupported clock on output-cone flop {self.names.get(b, b)}")
            value = frame(pins["D"][0]) if rising == (polarity == "P") else frame(b)
            if reset_pol:
                active = frame(pins["R"][0]) == (reset_pol == "P")
                value = z3.If(active, reset_value == "1", value)
            return value

        def next_leaf(b):
            if b == self.clk:
                return z3.BoolVal(rising)
            if b in self.flops:
                return update(b, old)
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
                    if b not in self.flops:
                        continue
                    pins, (polarity, _, _) = self.flops[b]
                    if rising != (polarity == "P"):
                        continue
                    # Reset may sample a strap. Both copies share primary inputs
                    # but have independent prior flop and SRAM contents.
                    solver = z3.Solver()
                    solver.add(z3.Not(old(self.reset)), update(b, old) != update(b, other))
                    name = self.names.get(b, str(b))
                    location = f"{port}[{i}] {edge}: {name}"
                    if satisfiable(solver):
                        known = not rising and (
                            (port == "uio_out" and i < 8 and name == f"u_core.pin_neg[{i}]") or
                            (port == "uo_out" and i < 7 and name == f"u_core.pin_neg[{8 + i}]"))
                        findings.append(Finding("Output reset", f"{location} depends on prior state "
                                                "under reset", known))
                    elif self.reset not in self.frontier(pins["D"][0]) and (
                            "R" not in pins or self.reset not in self.frontier(pins["R"][0])):
                        findings.append(Finding("Output reset", f"{location} has no reset control"))
        return findings


def satisfiable(solver, *assumptions):
    result = solver.check(*assumptions)
    if result == z3.unknown:
        raise RuntimeError(solver.reason_unknown())
    return result == z3.sat


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect-a16", action="store_true",
                        help="accept the v5-final pad release and pin_neg reset findings")
    args = parser.parse_args()
    try:
        circuit = Circuit(elaborate())
    except subprocess.CalledProcessError:
        print("**FAIL — Yosys elaboration, driver and latch checks.** See the Yosys error above.")
        return 1
    print("**PASS — Yosys driver and latch checks**")
    try:
        findings = circuit.check_edge(True) + circuit.check_edge(False)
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
        for f in group:
            status = "EXPECTED v5-final" if args.expect_a16 and f.known_on_v5_final else "FAIL"
            print(f"- {status} `{f.detail}`")
    print(f"\nChecked {len(circuit.ports['uio_oe'])} bidirectional pads on both edges "
          f"and reset on all output cones. {len(findings)} findings, {unexpected} unexpected.")
    return int(bool(unexpected))


if __name__ == "__main__":
    sys.exit(main())
