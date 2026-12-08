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
    duration: int  # Encoded issue interval in half clocks; successors() applies fetch timing.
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
    page_prefix: bool = False  # also true after a SKIP-cancelled PAGE
    wake: bool = False  # a WAKE may satisfy this instruction's WAIT
    edge_sampled: bool = False  # this edge WAIT has seen at least one evaluation


@dataclass(frozen=True)
class Step:
    target: State
    duration: int
    kind: str = "complete"


def _decode(word, program, config):
    op, dst = word >> 13, (word >> 5) & 7
    sc = program.side_count
    delay = (word >> 8) & mask_n(5 - sc)
    duration = (1 + delay) * 2 * (config.clkdiv + 1)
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
    if op == OP_PUSHPULL and word & 16 and not word & 128:
        busy = {4: "4 clocks for memory BIAS, 2 for clear", 5: "2n + 4 clocks for RUN",
                6: "2 clocks for WR", 7: "4 clocks for INC", 8: "3 clocks for RD",
                10: "2 clocks for MUL", 11: "2 clocks for MACC", 12: "1 clock for LOG"}
        latency = busy.get(word & 15, "0 clocks")
        notes.append(f"owner busy after issue: {latency}, plus any denied RAM request clocks")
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
                               ("timeout", 0, 65535), ("side_base", 0, 15), ("out_count", 0, 16), ("set_count", 0, 7)):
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
        self.restart_offset = max(4, self.tick)  # half clocks after the RESTART pulse
        self.labels = {pc: name for name, pc in reversed(list(program.labels.items()))}
        self.graph = self._graph()
        self.loops, self.truncated = self._loops()

    def successors(self, state, *, retry_count=None):
        """Return the next evaluations and offsets, in half clocks.

        For WAIT.T, retry_count is the number of previous failed evaluations
        of this instruction. The static graph combines the possible counts.
        """
        pc = state.pc
        word = self.program.code[pc]
        op, dst = word >> 13, (word >> 5) & 7
        ins = self.instructions[pc]
        fall = self.program.wrap_bottom if pc == self.program.wrap_top else (pc + 1) & 511
        duration = ins.duration
        direct = op in (OP_JMP, OP_JMP_HI)
        immediate = (pc & ~63) | (32 if op == OP_JMP_HI else 0) | (word & 31)
        if self.config.clkdiv == 0 and duration == self.tick:
            fast = (not state.page_prefix and immediate in
                    (pc, fall, self.program.trap, self.program.wrap_bottom))
            if (direct and not fast) or (op in (OP_MOV, OP_OUT) and dst == 5):
                duration += self.tick
        is_page = op == OP_SET and dst == SET_PAGE
        if state.cancelled:
            return (Step(State(fall, page_prefix=is_page), duration),)

        page = pc >> 6 if state.page == -1 else state.page
        targets = (State(fall),)
        if op in (OP_JMP, OP_JMP_HI):
            target = State((page << 6) | (32 if op == OP_JMP_HI else 0) | (word & 31))
            targets = (target, State(fall)) if dst and target.pc != fall else (target,)
        elif op in (OP_OUT, OP_MOV) and dst == 5:
            if op == OP_OUT:
                # OUT zero-extends the bits removed from either end of OSR.
                addresses = range(1 << min(6, nfield(word)))
            elif word & 7 == 3:
                # MOV applies its modifier to the 16-bit NULL source first.
                addresses = (63 if (word >> 3) & 3 == 1 else 0,)
            else:
                addresses = range(64)
            targets = tuple(State((page << 6) | addr) for addr in addresses)
        elif op == OP_SET and dst == SET_PAGE:
            targets = (State(fall, word & 7, page_prefix=True),)
        elif op == OP_SET and dst == SET_SKIP:
            targets += (State(fall, cancelled=True),)
        elif op == OP_SET and dst == SET_WAKE:
            targets = (State(fall, wake=True),)

        steps = tuple(Step(target, duration) for target in targets)
        timed_wait = op == OP_WAIT and bool(word & 16)
        if timed_wait and retry_count is not None and not 0 <= retry_count <= self.config.timeout:
            raise ValueError("WAIT.T retry count exceeds the configured timeout")
        edge_wait = op == OP_WAIT and dst & 3 == 3
        misses = max(retry_count or 0, int(state.edge_sampled))
        if edge_wait and not misses:
            # ANY records its initial level. A directed edge must first see
            # the opposite level. Neither can succeed here via the pin itself.
            steps = steps if state.wake else ()
            if not timed_wait or self.config.timeout:
                return steps + (Step(replace(state, edge_sampled=True), self.tick, "sample"),)
        elif ins.may_stall and (not timed_wait or misses < self.config.timeout):
            target = replace(state, edge_sampled=True) if edge_wait else state
            steps += (Step(target, self.tick, "retry"),)
        if timed_wait and retry_count in (None, self.config.timeout):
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
            if any(step.kind == "retry" for step in steps):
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
                for step in self.graph[state]:
                    if step.kind == "retry" or step.target not in returning:
                        continue
                    # Loop offsets count from the first evaluation of each
                    # instruction. Reaching the timeout edge requires all the
                    # preceding failures, even though the graph stores one
                    # WAIT state for an arbitrarily large TIMEOUT register.
                    if step.kind == "trap":
                        remaining_ticks = self.config.timeout + 1 - int(state.edge_sampled)
                        step = replace(step, duration=remaining_ticks * self.tick)
                    yield step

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
        return any(step.kind == "retry" for state, _ in loop.path for step in self.graph[state])

    def _pad_write(self, state, kind, pin, direction):
        ins = self.instructions[state.pc]
        sources = (ins.side, ins.operation if not state.cancelled and kind == "complete" else None)

        def writer(bit):
            return next((w for w in sources if w and w.direction == direction and w.mask & (1 << bit)), None)

        base = self.config.out_base
        if self.config.diff and pin == (base + 1) & 15:
            source = writer(base)
            if source:
                return source, base
        return writer(pin), pin

    def edges_on(self, state, step, offset=0):
        """Pad write slots for this control outcome, including side-set on retries."""
        for direction, width in ((False, 15), (True, 8)):
            for pin in range(width):
                write, _ = self._pad_write(state, step.kind, pin, direction)
                if write:
                    yield offset + int(write.late), pin, "enable" if direction else "value"

    def render(self):
        cfg = self.config
        lines = [f"EDGE-TIMING REPORT · {self.program.name}",
                 f"CLKDIV {cfg.clkdiv}, {clocks(self.tick)} clocks per tick",
                 f"OUT base {cfg.out_base} (MOV width {cfg.out_count}), SET base {cfg.set_base} "
                 f"width {cfg.set_count}, side-set base {cfg.side_base} width {self.program.side_count}, "
                 f"DIFF {'on' if cfg.diff else 'off'}",
                 "One engine, fixed configuration, no host pin writes or timing interruptions.",
                 f"With the TRAP and WRAP_BOTTOM caches ready at RESTART, the first evaluation "
                 f"is {clocks(self.restart_offset)} clocks later. Its offset is 0.",
                 "Each listed edge is a permitted pad transition. Offsets use chip clocks."]
        first = self.first_offsets()
        for pc, (word, ins) in enumerate(zip(self.program.code, self.instructions)):
            label = f" {self.labels[pc]}:" if pc in self.labels else ""
            time = f"first +{clocks(first[pc])}" if pc in first else "first path-dependent or unreached"
            notes = f" | runtime: {', '.join(ins.notes)}" if ins.notes else ""
            outcomes = [step for state, steps in self.graph.items() if state.pc == pc for step in steps]
            retry = f" + retries of {clocks(self.tick)}" if any(step.kind == "retry" for step in outcomes) else ""
            durations = sorted({step.duration for step in outcomes if step.kind == "complete"})
            cost = " or ".join(map(clocks, durations))
            cost = f"{cost} clocks on completion" if cost else "trap only" if outcomes else "unreached"
            lines.append(f"{pc:03d}{label} {disassemble(word, self.program.side_count)} | {time} | "
                         f"{cost}{retry}{notes}")
            if any(step.kind == "sample" for step in outcomes):
                lines.append(f"    Edge detection needs an initial sample of {clocks(self.tick)} clocks. "
                             "An armed WAKE can complete on the first evaluation.")
            if word >> 13 == OP_WAIT and word & 16:
                lines.append(f"    Persistent failure: {self.config.timeout} retry ticks before the trap "
                             f"evaluation, then {clocks(self.tick)} clocks to the handler.")
            lines.append("    " + _show_edges(ins.edges()))
        outside = sorted({state.pc for state in self.graph if state.pc >= len(self.instructions)})
        if outside:
            lines.append(f"Control can leave the supplied program at PC {', '.join(map(str, outside))}.")
        lines.append("Loops (offsets from loop entry)")
        shown = set()
        for loop in self.loops:
            edges = tuple((state.pc, time, step.kind,
                           (step.duration // self.tick - 1) if step.kind == "trap" else 0,
                           tuple(self.edges_on(state, step, time)))
                          for (time, state), (_, step) in zip(loop.offsets(), loop.path))
            trap = any(step.kind == "trap" for _, step in loop.path)
            stalls = self.loop_stalls(loop)
            conditional = any(len(self.graph[state]) > 1 for state, _ in loop.path)
            key = edges, loop.duration, trap, stalls, conditional
            if key in shown:
                continue
            shown.add(key)
            if trap:
                period = f"period = {clocks(loop.duration)} clocks on the timeout path with no other retries"
            elif any(step.kind == "sample" for _, step in loop.path):
                period = f"period = {clocks(loop.duration)} clocks including the initial edge sample"
                if stalls:
                    period += ", plus any further retry ticks"
            elif stalls:
                period = f"period = {clocks(loop.duration)} clocks with no stalls (runtime-dependent)"
            else:
                period = f"period = {clocks(loop.duration)} clocks"
            if conditional:
                period += " on this control path"
            lines.append(f"  {self.loop_name(loop)}: {period}")
            for pc, time, outcome, repeats, pad_edges in edges:
                if pad_edges:
                    lines.append(f"    {pc:03d} at +{clocks(time)}: {_show_edges(pad_edges)}")
                    if outcome == "trap" and repeats:
                        lines.append(f"      Side-set repeats {repeats} more times, "
                                     f"every {clocks(self.tick)} clocks.")
        if not shown:
            lines.append("  No resolved loops.")
        if self.truncated:
            lines.append("  Loop search limit reached. More paths may exist.")
        return "\n".join(lines)

    def _pulse_widths(self, loops, pin, kind, direction):
        """Extrema over repetitions of any selected traversal at the same entry."""
        by_entry = defaultdict(list)
        for loop in loops:
            writes = []
            for (time, state), (_, step) in zip(loop.offsets(), loop.path):
                write, source_pin = self._pad_write(state, step.kind, pin, direction)
                if write:
                    if write.value is None:
                        return None
                    level = ((write.value >> source_pin) & 1) ^ int(not direction and source_pin != pin)
                    writes.append((time + int(write.late), level))
            by_entry[loop.path[0][0]].append((loop.duration, writes))

        observed = []
        for traversals in by_entry.values():
            # A path with no writes preserves the value left by its predecessor.
            entry_levels = {writes[-1][1] for _, writes in traversals if writes}
            for level in ((0, 1) if kind == "pulse" else (int(kind == "high"),)):
                internal, tails, heads = [], [], []
                holds_level = False
                for duration, writes in traversals:
                    for entry_level in entry_levels:
                        previous = entry_level
                        start = None
                        for time, value in writes:
                            if value == previous:
                                continue
                            if value == level:
                                start = time
                            elif start is None:
                                heads.append(time)  # pulse started in an earlier traversal
                            else:
                                internal.append(time - start)
                                start = None
                            previous = value
                        if previous == level:
                            if start is None:
                                holds_level = True  # a full traversal can extend the pulse
                            else:
                                tails.append(duration - start)

                if tails and heads:
                    internal.append(min(tails) + min(heads))
                    internal.append(float("inf") if holds_level else max(tails) + max(heads))
                if not internal:
                    return None
                observed.extend((min(internal), max(internal)))
        return observed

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
            if any(any(step.kind == "trap" for _, step in loop.path)
                   or (self.loop_stalls(loop) and not no_stall) for loop in candidates):
                reason = "runtime stalls or timeout"
            else:
                measured = ([loop.duration for loop in candidates] if kind == "period"
                            else self._pulse_widths(candidates, pin, kind, signal == "enable"))
                if measured is not None:
                    low, high = min(measured), max(measured)
                    passed = (minimum is None or low / 2 >= minimum) and (maximum is None or high / 2 <= maximum)
                    upper = "unbounded" if math.isinf(high) else clocks(high)
                    observed = clocks(low) if low == high else f"{clocks(low)}..{upper}"
                    allowed = f"{minimum if minimum is not None else '*'}..{maximum if maximum is not None else '*'}"
                    scope = " (no optional retries)" if no_stall else " (selected path)"
                    results.append((passed, f"{title}: {observed} clocks, allowed {allowed}{scope}"))
                    continue
                reason = "pulse widths cannot be established from constant pin writes"
            results.append((False, f"{title}: {reason}"))
        return results


def _show_edges(edges):
    pins = defaultdict(list)
    for time, pin, kind in edges:
        pins[pin].append(f"{kind} +{clocks(time)}")
    return ", ".join(f"pin {pin} " + "/".join(pins[pin]) for pin in sorted(pins)) or "no permitted pad edges"
