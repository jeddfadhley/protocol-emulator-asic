"""Turn the analyser's permitted writes into physical edges for the two known inputs."""
import csv

from session import CASES, LAB, PINS, engines, idle
from pemu.asm import edge_timing
from pemu.edgetime import State


def writes(case, program, cfg, words):
    report = edge_timing(program, cfg)
    # This finite frame takes each ordinary bit loop eight times. The !x
    # branch tests the entire input word. DMA pulls have four words queued at
    # start and three ticks (12 clocks) for each uncontended refill.
    if case == "branch":
        decisions = [words[0] == 0]
        levels = []
    else:
        bits = ([w & 1 for w in words] if case == "dma" else
                [(words[0] >> i) & 1 for i in range(8)])
        decisions = [True] * (len(bits) - 1) + [False]
        levels = [v for bit in bits for v in (bit, 1 - bit)] if case == "manchester" else bits
    branches, data = iter(decisions), iter(levels)
    state, half = State(0), 0
    while True:
        ins = report.instructions[state.pc]
        for when, pin, kind in ins.edges(half):
            if kind != "value" or pin not in PINS:
                raise ValueError(f"unexpected output {pin}/{kind}")
            source = ins.side if ins.side and ins.side.mask & (1 << pin) else ins.operation
            level = next(data) if source.value is None else (source.value >> pin) & 1
            yield (when, pin), level
        if state.pc == program.labels["park"]:
            break
        steps = [step for step in report.graph[state] if step.kind == "complete"]
        step = steps[0]  # jump target for taken branches
        if len(steps) == 2 and not next(branches):
            step = steps[1]  # fall through
        state, half = step.target, half + step.duration
    assert next(branches, None) is None and next(data, None) is None


def trace(case, dataset):
    slots = {}
    for program, cfg, words in engines(case, dataset):
        for slot, level in writes(case, program, cfg, words):
            if slot in slots:
                raise ValueError(f"engines share pin and phase {slot}")
            slots[slot] = level
    old = idle(case, dataset)
    edges = {}
    for slot, level in sorted(slots.items()):
        bit = 1 << slot[1]
        if bool(old & bit) != level:
            edges[slot] = "rise" if level else "fall"
            old ^= bit
    return slots.keys(), edges


def table(case, stream):
    slots_a, a = trace(case, "A")
    slots_b, b = trace(case, "B")
    if slots_a != slots_b:
        raise ValueError(f"{case}: the two paths have different write schedules")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("half_clock", "basys3_ns", "chip50_ns", "chip60_ns", "pin", "A", "B"))
    for pin, name in PINS.items():
        writer.writerow(("idle", "", "", "", name, *(idle(case, d) >> pin & 1 for d in "AB")))
    for half, pin in sorted(a.keys() | b.keys()):
        writer.writerow((half, half * 10, half * 10, f"{half * 500 / 60:.6f}", PINS[pin],
                         a.get((half, pin), "-"), b.get((half, pin), "-")))


if __name__ == "__main__":
    for name in CASES:
        with (LAB / "predicted" / f"{name}.csv").open("w", newline="") as f:
            table(name, f)
