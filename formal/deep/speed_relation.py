"""Build a retained-state relation for the speed miter's two implementations."""
import sys
from pathlib import Path


def mask_predicate(prefix, mask, msb, lsb, base):
    width = msb - lsb + 1
    field = f"((_ extract {msb} {lsb}) [{prefix}.pincfg])"
    count = f"((_ zero_extend {16 - width}) {field})"
    if mask == "mov_mask":
        count = f"(ite (= {count} #x0000) #x0010 {count})"
    elif mask == "set_mask":
        count = f"(ite (bvugt {count} #x0005) #x0005 {count})"
    bits = f"(bvsub (bvshl #x0001 {count}) #x0001)"
    shift = f"((_ zero_extend 12) ((_ extract {base + 3} {base}) [{prefix}.pinmap]))"
    rotated = f"(bvor (bvshl {bits} {shift}) (bvlshr {bits} (bvsub #x0010 {shift})))"
    return f"(= [{prefix}.{mask}] {rotated})"


def write_constraints(directory):
    reset = (directory / "reset.smtc").read_text()
    equal = [line.removeprefix("assume ") for line in reset.splitlines()
             if line.startswith("assume [cmp_")]
    if len(equal) != 12:
        raise ValueError("expected six shared pad and six shared configuration registers")
    relation = ["[cmp_clk]", *equal]
    for engine in range(3):
        prefix = f"gate.chip.u_core.u_e{engine}"
        relation.extend([
            mask_predicate(prefix, "mov_mask", 3, 0, 0),
            mask_predicate(prefix, "set_mask", 6, 4, 4),
            mask_predicate(prefix, "side_mask", 8, 7, 8),
        ])
    for name, header, kind in [
        ("base", reset + "state 1:*", "assert"),
        ("ind", "always", "assert"),
        ("outputs", "always", "assume"),
    ]:
        lines = [header, *(f"{kind} {predicate}" for predicate in relation)]
        (directory / f"relation.{name}.smtc").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    write_constraints(Path(sys.argv[1]))
