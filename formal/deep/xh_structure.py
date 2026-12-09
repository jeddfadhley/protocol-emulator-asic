"""Certify the exact half-clock rewrite on fresh Yosys-emitted netlists."""
import re
import sys
from pathlib import Path


def check(original, rewritten):
    header = "module tt_xh(ni_rise, ni_fall, "
    ports = "  input clk;\n  input ni_rise;\n  input ni_fall;\n"
    if rewritten.count(header) != 1 or rewritten.count(ports) != 1:
        raise ValueError("unexpected half-clock interface")
    normalized = rewritten.replace(header, "module tt_x(").replace(ports, "  input clk;\n")
    counts = {}
    for direction, guard in (("pos", "ni_rise"), ("neg", "ni_fall")):
        edge = f"  always @({direction}edge clk)\n"
        rule = f"  always @($global_clock) if ({guard})\n"
        counts[direction] = len(re.findall("^" + re.escape(rule), normalized, re.M))
        normalized = normalized.replace(rule, edge)
    if normalized != original or min(counts.values()) == 0:
        raise ValueError("logic, clock, guard, or register body differs")
    # The one-bit transition theorem composes for nonblocking registers
    # sampling their D inputs. Reject other processes or multi-statement bodies.
    processes = re.findall(r"^  always @\((?:pos|neg)edge clk\)\n    [^\n;]+ <= [^\n;]+;$",
                           original, re.M)
    if len(processes) != original.count("always @") or len(processes) != sum(counts.values()):
        raise ValueError("a sequential process is outside the proven cell form")
    print(f"Identical non-clock logic; {counts['pos']} rising and {counts['neg']} falling blocks.")


if __name__ == "__main__":
    check(*(Path(name).read_text() for name in sys.argv[1:]))
