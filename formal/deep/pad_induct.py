"""Two-predecessor proof of the original flattened ni_pad assertion conjunction."""
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from speed_relation import mask_predicate


def helpers():
    phase = [
        "(= [f_past] (distinct [f_half] #b00))",
        "(=> (= [f_half] #b00) (not [clk]))",
        "(=> (= [f_half] #b01) [clk])",
        "(=> (= [f_half] #b10) (not [clk]))",
    ]
    registers = ["(= [chip_a.u_core.flush] [chip_b.u_core.flush])"]
    masks = []
    for chip in ("a", "b"):
        core = f"chip_{chip}.u_core"
        registers.extend([
            f"(= [{core}.pad_if_low] (bvand [{chip}_pin_out] (bvnot [{chip}_pin_late])))",
            f"(= [{core}.pad_if_high] (bvor [{chip}_pin_out] [{chip}_pin_late]))",
        ])
        for engine in range(3):
            path = f"{core}.u_e{engine}"
            for mask, hi, lo, base in [("mov_mask", 3, 0, 0), ("set_mask", 6, 4, 4),
                                       ("side_mask", 8, 7, 8)]:
                expr = mask_predicate(path, mask, hi, lo, base)
                for cfg in ("pincfg", "pinmap"):
                    expr = expr.replace(f"{path}.{cfg}", f"{chip}_e{engine}_{cfg}")
                masks.append(f"(=> [f_past] {expr})")
    return phase + [f"(=> [f_past] {r})" for r in registers], masks


def split_model(raw):
    # Keep every original assertion function so the full predecessors use the
    # real conjunction. SMTBMC enumerates BMC goals using metadata. Remove its
    # automatic goal list and explicitly select the conclusions in each SMTC.
    if re.findall(r"^; yosys-smt2-module (.+)$", raw, re.M) != ["ni_pad"]:
        raise ValueError("the proof requires the flattened ni_pad module")
    pattern = (r"\(define-fun \|ni_pad_a\| \(\(state \|ni_pad_s\|\)\) Bool \(and\n"
               r"((?:  \(\|ni_pad_a \d+\| state\)\n)+)\)\)")
    aggregate = re.search(pattern, raw)
    if not aggregate:
        raise ValueError("unrecognized assertion conjunction")
    terms = re.findall(r"ni_pad_a (\d+)\|", aggregate[1])
    locations = re.findall(r"^; yosys-smt2-assert (\d+) \S+ ni_pad.v:(\d+)\.(\d+)", raw, re.M)
    if sorted(terms) != sorted(i for i, _, _ in locations) or len(terms) != len(set(terms)):
        raise ValueError("assertion inventory differs from conjunction")
    replacement = (aggregate[0].replace("|ni_pad_a|", "|ni_pad_all|", 1)
                   + "\n(define-fun |ni_pad_a| ((state |ni_pad_s|)) Bool true)")
    projected = raw[:aggregate.start()] + replacement + raw[aggregate.end():]
    projected, removed = re.subn(r"^; yosys-smt2-assert [^\n]*\n", "", projected, flags=re.M)
    if removed != len(terms):
        raise ValueError("unchecked assertion metadata")
    return projected, locations


def group_names(locations):
    # Locations pick a convenient solving order. New control assertions
    # automatically join the control group, and recombination checks the
    # original pad macro against the pin-wise formulation.
    source = (Path(__file__).resolve().parents[1] / "ni_pad.v").read_text().splitlines()
    groups = defaultdict(list)
    for index, line, col in locations:
        statement = source[int(line) - 1].strip()
        engine = re.fullmatch(r"`NI_SAME\((\d+)\)", statement)
        if engine:
            # Macro columns cluster configuration, PC, wait and decision
            # assertions. Their grouping changes solver cost only.
            field = next((field for limit, field in [(275, "config"), (450, "pc"), (885, "wait")]
                          if int(col) < limit), "decision")
            group = f"eng{engine[1]}_{field}"
        elif statement == "`NI_PAD_CLAIM":
            group = "pads"
        elif "assert (a_fetch0" in statement:
            group = "fetch"
        elif "assert (a_ev0" in statement or "assert (a_opp_" in statement:
            group = "opportunity"
        elif "_isr_cnt" in statement:
            group = "counts"
        elif statement.startswith("if (a_cn"):
            group = "cancel"
        elif "_wake[5]" in statement:
            group = "wake"
        else:
            group = "config"
        groups[group].append(index)
    if len(groups["pads"]) != 5 or sum(map(len, groups.values())) != len(locations):
        raise ValueError("unrecognized pad claim layout")
    return groups


def pin_chunks():
    chunks = {}
    for group, phase, width, size, expr in [
        ("rise_data", "[clk]", 15, 3, "(bvand (bvor [chg_a] [chg_b]) (bvnot ((_ extract 14 0) [opp_pos_q])))"),
        ("fall_data", "(not [clk])", 15, 3, "(bvand (bvor [chg_a] [chg_b]) (bvnot ((_ extract 14 0) [opp_neg_q])))"),
        ("rise_oe", "[clk]", 8, 8, "(bvand [chg_oe] (bvnot ((_ extract 7 0) [opp_oe_q])))"),
        ("fall_oe", "(not [clk])", 8, 8, "[chg_oe]"),
        ("fall_sample", "(not [clk])", 16, 16, "(bvor (bvxor [a_pin_neg] [a_pin_out]) (bvxor [b_pin_neg] [b_pin_out]))"),
    ]:
        for lo in range(0, width, size):
            hi = min(width, lo + size) - 1
            key = f"{group}_{lo}" if size != width else group
            chunks[key] = (f"(=> (and (bvuge [f_half] #b10) {phase})"
                           f" (= ((_ extract {hi} {lo}) {expr}) (_ bv0 {hi-lo+1})))")
    return chunks


def prove(model, solver):
    raw = model.read_text()
    directory = model.with_suffix("")
    directory.mkdir(exist_ok=True)
    projected, locations = split_model(raw)
    step_model = directory / "step.smt2"
    step_model.write_text(projected)

    def check(name, target, bounds, lines, arbitrary=False):
        constraint = directory / f"{name}.smtc"
        constraint.write_text("\n".join(lines) + "\n")
        flags = ["--noinit"] if arbitrary else []
        cmd = ["yosys-smtbmc", "-s", solver, "--presat", "--noprogress", *flags,
               "--smtc", str(constraint), "-t", bounds, "--dump-vcd",
               str(directory / f"{name}.vcd"), str(target)]
        print(f"Checking {name}", flush=True)
        subprocess.run(cmd, check=True)

    state, masks = helpers()
    relation = state + masks
    wires = set(re.findall(r"^; yosys-smt2-wire (.+) \d+$", raw, re.M))
    missing = set(re.findall(r"\[([^\]]+)\]", " ".join(relation))) - wires
    if missing:
        raise ValueError(f"missing helper signals {sorted(missing)}")
    check("reset", model, "5", ["always", *("assert " + r for r in relation)])
    groups = group_names(locations)
    pads = groups.pop("pads")
    conclusions = {g: [f"(|ni_pad_a {i}| s2)" for i in ids] for g, ids in groups.items()}
    conclusions.update(helpers_state=state, helpers_masks=masks)
    order = ["helpers_state", "helpers_masks", "config"]
    order.extend(f"eng{i}_{f}" for f in ("config", "pc", "wait", "decision") for i in range(3))
    order.extend(g for g in ("counts", "cancel", "wake", "fetch", "opportunity") if g in groups)
    if set(order) != conclusions.keys():
        raise ValueError("missed or unexpected preservation group")

    previous = []
    for i in range(2):
        previous.extend([f"state {i}", f"assume (|ni_pad_all| s{i})"])
        previous.extend("assume " + r for r in relation)
    previous.append("state 2")
    for group in order:
        check(group, step_model, "2:3", previous + ["assert " + e for e in conclusions[group]], True)
        # A completed implication supplies an independently proved final-state lemma.
        previous.extend("assume " + e for e in conclusions[group])

    chunks = pin_chunks()
    check("recombine", step_model, "1", ["state 0", *("assume " + e for e in chunks.values()),
                                          *(f"assert (|ni_pad_a {i}| s0)" for i in pads)], True)
    for group, expr in chunks.items():
        check(group, step_model, "2:3", previous + ["assert " + expr], True)
    print(f"{model.stem} proved {len(locations)} original assertions and {len(relation)} strengthening predicates.")


if __name__ == "__main__":
    prove(Path(sys.argv[1]), sys.argv[2])
