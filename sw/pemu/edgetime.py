"""Static timing for one PEMU engine, in half clocks."""

from collections import defaultdict
from dataclasses import dataclass, replace

from .asm import (OP_IN, OP_JMP, OP_JMP_HI, OP_MOV, OP_OUT, OP_PUSHPULL,
                  OP_SET, OP_WAIT, SET_PAGE, SET_SKIP, SET_WAKE, disassemble)
from .model import mask_n, nfield, rotl

PAD_BITS = 0x7fff
OE_BITS = 0xff


def clocks(halves):
    return str(halves // 2) + (".5" if halves % 2 else "")


@dataclass(frozen=True)
class Write:
    mask: int
    value: int | None
    direction: bool = False
    late: bool = False


@dataclass(frozen=True)
class Instruction:
    duration: int
    early: int
    late: int
    enables: int
    operation: Write | None
    side: Write | None
    notes: tuple
    may_stall: bool

    def edges(self, offset=0):
        """Yield (half-clock offset, pin, kind) in the proof's footprint."""
        for mask, time, kind in ((self.early, offset, "value"),
                                 (self.late, offset + 1, "value"),
                                 (self.enables, offset, "enable")):
            for pin in range(15):
                if mask & (1 << pin):
                    yield time, pin, kind


@dataclass(frozen=True, order=True)
class State:
    pc: int
    page: int = -1  # -1 means the jump uses the current PC's page
    cancelled: bool = False


@dataclass(frozen=True)
class Step:
    target: State
    duration: int
    kind: str = "complete"


def _decode(word, program, config):
    op, dst = word >> 13, (word >> 5) & 7
    sc = program.side_count
    duration = (1 + ((word >> 8) & mask_n(5 - sc))) * 2 * (config.clkdiv + 1)
    operation = side = None
    if dst in (0, 4):
        if op == OP_OUT:
            operation = Write(rotl(mask_n(nfield(word)), config.out_base), None, dst == 4)
        elif op == OP_MOV:
            mode = (word >> 3) & 3
            value = (0xffff if mode == 1 else 0) if word & 7 == 3 else None
            operation = Write(rotl(mask_n(config.out_count), config.out_base),
                              value, dst == 4, dst == 0 and mode == 3)
        elif op == OP_SET:
            operation = Write(rotl(mask_n(config.set_count), config.set_base),
                              rotl(word & 31, config.set_base), dst == 4)
    if sc:
        side = Write(rotl(mask_n(sc), config.side_base),
                     rotl((word >> (13 - sc)) & mask_n(sc), config.side_base),
                     program.side_pindir)

    # Match ni_eview in formal/ni_pad_lib.v. In particular, keep both phases
    # if DIFF can mirror a late write onto an early side-set pin.
    early = late = enables = 0
    if operation:
        if operation.direction:
            enables = operation.mask
        elif operation.late:
            late = operation.mask
        else:
            early = operation.mask
    if side:
        if side.direction:
            enables |= side.mask
        else:
            early |= side.mask
            late &= ~side.mask

    def mirror(mask):
        if config.diff and mask & (1 << config.out_base):
            mask |= 1 << ((config.out_base + 1) & 15)
        return mask

    stall = None
    if op == OP_WAIT:
        stall = "WAIT with timeout/trap" if word & 16 else "WAIT"
    elif op == OP_PUSHPULL and word & 16:
        stall = "MAC readiness"
    elif op == OP_PUSHPULL and word & 32:
        stall = "blocking PULL" if word & 128 else "blocking PUSH"
    elif op == OP_OUT and config.autopull:
        stall = "autopull"
    elif op == OP_IN and config.autopush:
        stall = "autopush"

    notes = [stall] if stall else []
    if op in (OP_JMP, OP_JMP_HI) and dst:
        notes.append("conditional jump")
    if op in (OP_OUT, OP_MOV) and dst == 5:
        notes.append("computed PC")
    if op == OP_SET and dst == SET_SKIP:
        notes.append("conditional skip (next instruction still takes its ticks)")
    if op == OP_SET and dst == SET_WAKE:
        notes.append("arms a runtime WAIT condition")
    return Instruction(duration, mirror(early) & PAD_BITS, mirror(late) & PAD_BITS,
                       mirror(enables) & OE_BITS, operation, side, tuple(notes), bool(stall))


@dataclass(frozen=True)
class Loop:
    path: tuple  # (State, Step) pairs, starting at the lowest address

    @property
    def duration(self):
        return sum(step.duration for _, step in self.path)

    def offsets(self):
        time = 0
        for state, step in self.path:
            yield time, state
            time += step.duration


class TimingReport:
    """Instruction footprints and control paths for a fixed engine configuration."""

    def __init__(self, program, config):
        for key, low, high in (("clkdiv", 0, 65535), ("out_base", 0, 15), ("set_base", 0, 15),
                               ("side_base", 0, 15), ("out_count", 0, 16), ("set_count", 0, 7)):
            value = getattr(config, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{key} must be an integer in {low}..{high}")
        for key in ("autopull", "autopush", "diff"):
            if getattr(config, key) not in (False, True):
                raise ValueError(f"{key} must be a boolean")
        self.program = program
        # Decode the hardware's zero-width field and clamped SET_COUNT codes.
        config = replace(config, out_count=nfield(config.out_count), set_count=min(config.set_count, 5))
        self.config = config
        self.instructions = tuple(_decode(word, program, config) for word in program.code)
        self.tick = 2 * (config.clkdiv + 1)
        self.labels = {pc: name for name, pc in reversed(list(program.labels.items()))}
        self.graph = self._graph()
        self.loops, self.truncated = self._loops()

    def successors(self, state):
        """Possible next evaluations and their offsets from this one."""
        pc = state.pc
        word = self.program.code[pc]
        op, dst = word >> 13, (word >> 5) & 7
        ins = self.instructions[pc]
        fall = self.program.wrap_bottom if pc == self.program.wrap_top else (pc + 1) & 511
        if state.cancelled:
            return (Step(State(fall), ins.duration),)

        page = pc >> 6 if state.page == -1 else state.page
        targets = (State(fall),)
        if op in (OP_JMP, OP_JMP_HI):
            target = State((page << 6) | (32 if op == OP_JMP_HI else 0) | (word & 31))
            targets = (target, State(fall)) if dst and target.pc != fall else (target,)
        elif op in (OP_OUT, OP_MOV) and dst == 5:
            targets = tuple(State((page << 6) | addr) for addr in range(64))
        elif op == OP_SET and dst == SET_PAGE:
            targets = (State(fall, word & 7),)
        elif op == OP_SET and dst == SET_SKIP:
            targets += (State(fall, cancelled=True),)

        steps = tuple(Step(target, ins.duration) for target in targets)
        if ins.may_stall:
            steps += (Step(state, self.tick, "retry"),)
        if op == OP_WAIT and word & 16:
            steps += (Step(State(self.program.trap & 511), self.tick, "trap"),)
        return steps

    def _graph(self):
        graph = {}
        pending = [State(0)]
        while pending:
            state = pending.pop()
            if state in graph:
                continue
            steps = self.successors(state) if state.pc < len(self.instructions) else ()
            graph[state] = steps
            pending.extend(step.target for step in steps if step.kind != "retry")
        return graph

    def first_offsets(self):
        """Offsets shared by every path until the first timing divergence."""
        states = frozenset((State(0),))
        seen = set()
        offsets = {}
        time = 0
        while states not in seen:
            seen.add(states)
            pc = next(iter(states)).pc
            if pc >= len(self.instructions):
                break
            offsets.setdefault(pc, time)
            steps = {step for state in states for step in self.graph[state]}
            if any(step.kind != "complete" for step in steps):
                break
            choices = {(step.target.pc, step.duration) for step in steps}
            if len(choices) != 1:
                break
            time += next(iter(choices))[1]
            states = frozenset(step.target for step in steps)
        return offsets

    def _loops(self):
        # Enumerate simple cycles once, at their lowest state. Restrict each
        # search to states that can return there. Computed jumps can make the
        # number of paths exponential, so make any incomplete report explicit.
        reverse = defaultdict(set)
        for state, steps in self.graph.items():
            for step in steps:
                if step.kind != "retry":
                    reverse[step.target].add(state)
        loops = []
        remaining = 50_000
        for head in sorted(self.graph):
            returning = {head}
            pending = [head]
            while pending:
                for predecessor in reverse[pending.pop()]:
                    if predecessor >= head and predecessor not in returning:
                        returning.add(predecessor)
                        pending.append(predecessor)

            def onward(state):
                return (step for step in self.graph[state]
                        if step.kind != "retry" and step.target in returning)

            active = {head}
            path = []
            stack = [(head, onward(head))]
            while stack:
                state, steps = stack[-1]
                step = next(steps, None)
                if step is None:
                    active.remove(state)
                    stack.pop()
                    if path:
                        path.pop()
                    continue
                remaining -= 1
                if remaining <= 0 or len(loops) >= 1024:
                    return tuple(loops), True
                if step.target == head:
                    loops.append(Loop(tuple(path) + ((state, step),)))
                elif step.target not in active:
                    path.append((state, step))
                    active.add(step.target)
                    stack.append((step.target, onward(step.target)))
        return tuple(loops), False

    def location(self, pc):
        return self.labels.get(pc, str(pc))

    def loop_name(self, loop):
        return "..".join(self.location(state.pc) for state, _ in (loop.path[0], loop.path[-1]))

    def loop_stalls(self, loop):
        return any(self.instructions[state.pc].may_stall and not state.cancelled
                   for state, _ in loop.path)

    def render(self):
        cfg = self.config
        lines = [f"EDGE-TIMING REPORT · {self.program.name}",
                 f"CLKDIV {cfg.clkdiv}, {clocks(self.tick)} clocks per tick",
                 f"OUT base {cfg.out_base} (MOV width {cfg.out_count}), SET base {cfg.set_base} "
                 f"width {cfg.set_count}, side-set base {cfg.side_base} width {self.program.side_count}, "
                 f"DIFF {'on' if cfg.diff else 'off'}",
                 "One engine, fixed configuration, no host pin writes or timing interruptions.",
                 "Permitted edges are opportunities. Offsets use chip clocks. First tick = 0."]
        first = self.first_offsets()
        for pc, (word, ins) in enumerate(zip(self.program.code, self.instructions)):
            label = f" {self.labels[pc]}:" if pc in self.labels else ""
            time = f"first +{clocks(first[pc])}" if pc in first else "first path-dependent or unreached"
            notes = f" | runtime: {', '.join(ins.notes)}" if ins.notes else ""
            retry = f" + retries of {clocks(self.tick)}" if ins.may_stall else ""
            lines.append(f"{pc:03d}{label} {disassemble(word, self.program.side_count)} | {time} | "
                         f"{clocks(ins.duration)} clocks on completion{retry}{notes}")
            lines.append("    " + _show_edges(ins.edges()))
        outside = sorted({state.pc for state in self.graph if state.pc >= len(self.instructions)})
        if outside:
            lines.append(f"Control can leave the supplied program at PC {', '.join(map(str, outside))}.")
        lines.append("Loops (offsets from loop entry)")
        shown = set()
        for loop in self.loops:
            edges = tuple((state.pc, time, tuple(self.instructions[state.pc].edges(time)))
                          for time, state in loop.offsets())
            trap = any(step.kind == "trap" for _, step in loop.path)
            stalls = self.loop_stalls(loop)
            conditional = any(len(self.graph[state]) > 1 for state, _ in loop.path)
            key = edges, loop.duration, trap, stalls, conditional
            if key in shown:
                continue
            shown.add(key)
            if trap:
                period = "period runtime-dependent (WAIT timeout path)"
            elif stalls:
                period = f"period = {clocks(loop.duration)} clocks with no stalls (runtime-dependent)"
            else:
                period = f"period = {clocks(loop.duration)} clocks"
            if conditional:
                period += " on this control path"
            lines.append(f"  {self.loop_name(loop)}: {period}")
            if trap:
                continue
            for pc, time, pad_edges in edges:
                if pad_edges:
                    lines.append(f"    {pc:03d} at +{clocks(time)}: {_show_edges(pad_edges)}")
        if not shown:
            lines.append("  No resolved loops.")
        if self.truncated:
            lines.append("  Loop search limit reached. More paths may exist.")
        return "\n".join(lines)

    def _pulse_widths(self, loop, pin, kind, direction):
        writes = []
        for time, state in loop.offsets():
            ins = self.instructions[state.pc]
            sources = (ins.side, None if state.cancelled else ins.operation)
            source_pin = pin
            if self.config.diff and pin == (self.config.out_base + 1) & 15:
                if any(w and w.direction == direction and w.mask & (1 << self.config.out_base)
                       for w in sources):
                    source_pin = self.config.out_base
            for write in sources:
                if write and write.direction == direction and write.mask & (1 << source_pin):
                    if write.value is None:
                        return None
                    level = ((write.value >> source_pin) & 1) ^ int(not direction and source_pin != pin)
                    writes.append((time + int(write.late), level))
                    break
        if not writes:
            return None
        previous = writes[-1][1]
        edges = []
        for time, level in writes:
            if level != previous:
                edges.append((time, level))
            previous = level
        return [((edges[(i + 1) % len(edges)][0] - t) % loop.duration)
                for i, (t, level) in enumerate(edges)
                if kind == "pulse" or level == (kind == "high")] or None

    def check(self, spec):
        """Return (passed, message) for each timing constraint."""
        import math

        if not isinstance(spec, dict) or not isinstance(spec.get("constraints"), list):
            raise ValueError("spec must contain a constraints array")
        if not spec["constraints"]:
            raise ValueError("spec must contain at least one constraint")
        results = []
        for constraint in spec["constraints"]:
            if not isinstance(constraint, dict):
                raise ValueError("each constraint must be an object")
            kind, name, loop_name = (constraint.get(key) for key in ("kind", "name", "loop"))
            if kind not in ("period", "pulse", "high", "low") or not isinstance(loop_name, str):
                raise ValueError("each constraint needs a loop and kind (period, pulse, high or low)")
            if name is not None and not isinstance(name, str):
                raise ValueError("constraint name must be a string")
            pin = constraint.get("pin")
            signal = constraint.get("signal", "value")
            if signal not in ("value", "enable"):
                raise ValueError("pulse constraint signal must be value or enable")
            pin_count = 8 if signal == "enable" else 15
            if kind != "period" and (type(pin) is not int or not 0 <= pin < pin_count):
                raise ValueError(f"pulse constraint pin must be an integer in 0..{pin_count - 1}")
            minimum, maximum = (constraint.get(key) for key in ("min", "max"))
            if minimum is None and maximum is None:
                raise ValueError("each constraint needs min, max or both")
            for bound in (minimum, maximum):
                if bound is not None and (type(bound) not in (int, float)
                                          or not 0 <= bound <= 2**53 or not math.isfinite(bound)):
                    raise ValueError("timing bounds must be finite non-negative clock counts")
            if minimum is not None and maximum is not None and minimum > maximum:
                raise ValueError("min cannot exceed max")
            no_stall = constraint.get("no_stall", False)
            if type(no_stall) is not bool:
                raise ValueError("no_stall must be true or false")

            addresses = {loop_name, str(self.program.labels.get(loop_name, loop_name))}
            candidates = [loop for loop in self.loops
                          if str(loop.path[0][0].pc) in addresses or self.loop_name(loop) == loop_name]
            title = name or f"{loop_name} {kind}" + ("" if kind == "period" else f" pin {pin}")
            if self.truncated or not candidates:
                results.append((False, f"{title}: " + ("loop search incomplete" if self.truncated else "loop not found")))
                continue
            values = []
            for loop in candidates:
                if any(step.kind == "trap" for _, step in loop.path) or (self.loop_stalls(loop) and not no_stall):
                    reason = "runtime stalls or timeout"
                    break
                measured = ([loop.duration] if kind == "period"
                            else self._pulse_widths(loop, pin, kind, signal == "enable"))
                if measured is None:
                    reason = "pulse widths cannot be established from constant pin writes"
                    break
                values.extend(measured)
            else:
                low, high = min(values), max(values)
                passed = (minimum is None or low / 2 >= minimum) and (maximum is None or high / 2 <= maximum)
                observed = clocks(low) if low == high else f"{clocks(low)}..{clocks(high)}"
                allowed = f"{minimum if minimum is not None else '*'}..{maximum if maximum is not None else '*'}"
                scope = " (no-stall path)" if no_stall else " (selected path)"
                results.append((passed, f"{title}: {observed} clocks, allowed {allowed}{scope}"))
                continue
            results.append((False, f"{title}: {reason}"))
        return results


def _show_edges(edges):
    pins = defaultdict(list)
    for time, pin, kind in edges:
        pins[pin].append(f"{kind} +{clocks(time)}")
    return ", ".join(f"pin {pin} " + "/".join(pins[pin]) for pin in sorted(pins)) or "no permitted pad edges"
