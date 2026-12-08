"""Compare assembler timing with raw pad edges from the Python bench."""

import asyncio
import json
from pathlib import Path

import pytest

from pemu.asm import assemble, assemble_file, edge_timing, main
from pemu.bench import ModelBench
from pemu.edgetime import State
from pemu.host import EngineConfig
from pemu.model import A_FLAG_SET, A_PIN_OE, A_PIN_SET

ROOT = Path(__file__).resolve().parents[2]


class PadTrace:
    half_clock = True

    def __init__(self, bench, pins):
        self.bench = bench
        self.pins = pins
        self.values = bench.core.pin_out
        self.enables = bench.core.pin_oe
        self.edges = set()

    def step2(self, _early_wires, _late_wires):
        # The theorem describes raw pad values and enables. The bench's
        # resolved wires also include pull-ups and external device drives.
        core = self.bench.core
        time = self.bench.cycles * 2
        for when, values in ((time, core.pad_early()), (time + 1, core.pin_out)):
            for pin in self.pins:
                if (values ^ self.values) & (1 << pin):
                    self.edges.add((when, pin, "value"))
            self.values = values
        for pin in self.pins:
            if (self.enables ^ core.pin_oe) & (1 << pin):
                self.edges.add((time, pin, "enable"))
        self.enables = core.pin_oe


# Each witness lists the instructions that actually toggle each pad for the
# chosen payload, relative to the loop entry. Other writes may repeat a level.
@pytest.mark.parametrize("source,config,words,loop,skip,count,period,active,idle,flags", [
    ("sw/programs/uart_tx.pasm",
     EngineConfig(clkdiv=3, out_base=8, set_base=8, set_count=1, out_right=True, x=7),
     [0x55], "bitloop", 0, 7, 32, {8: (0,)}, 1 << 8, 0),
    ("stranger/maple_bus/maple_tx.pasm",
     EngineConfig(clkdiv=4, out_base=9, set_base=8, set_count=1, crc_out=True, crc_poly=0x0100),
     [0x0000, 0xAAAA], "pair", 8, 7, 45, {8: (1, 7), 9: (0, 6)}, 3 << 8, 0),
    ("sw/programs/eth_tx.pasm",
     EngineConfig(out_base=0, set_base=0, set_count=1, side_base=0, diff=True,
                  out_right=True, autopull=True),
     [7, 0], "bit", 1, 6, 5, {0: (0, 1), 1: (0, 1)}, 0, 1),
    ("sw/programs/spi_master.pasm",
     EngineConfig(clkdiv=3, out_base=1, side_base=2, autopull=True, autopush=True,
                  push_thresh=8, pull_thresh=8),
     [0xAA00], "0", 1, 6, 16, {1: (0,), 2: (1, 3)}, 0, 0),
    ("stranger/flexray/flexray_tx.pasm",
     EngineConfig(out_base=0, set_base=0, set_count=1, in_base=3, pull_thresh=8,
                  crc_out=True, crc32=True, crc_poly=0x5D6D, crc_poly_x=0xCB00, y=0xE636),
     # The archived binary has OUT [3], then an uncached zero-delay JMP: 4 + 2.
     [0, 0x5500, 0], "b0", 1, 6, 6, {0: (0,)}, 1, 2),
    ("stranger/ir_rc6/rc6_tx.pasm",
     EngineConfig(clkdiv=1388, out_base=12, set_base=12, set_count=1),
     [8, 0], "dat", 1, 4, 44448, {12: (1, 2)}, 0, 0),
], ids=["UART", "Maple Bus", "Manchester", "SPI", "FlexRay retry", "IR"])
def test_model_edge_times(source, config, words, loop, skip, count, period, active, idle, flags):
    program = assemble_file(ROOT / source)
    report = edge_timing(program, config)
    head = program.labels[loop] if loop in program.labels else int(loop)
    candidates = [cycle for cycle in report.loops if cycle.path[0][0].pc == head]
    assert candidates and {cycle.duration for cycle in candidates} == {2 * period}

    async def capture():
        bench = ModelBench()
        await bench.setup(0, program, 0, config)
        flexray = program.name == "flexray_tx"
        if flexray:
            hcrc = assemble_file(ROOT / "stranger/flexray/flexray_hcrc.pasm")
            await bench.setup(1, hcrc, 0, EngineConfig(out_base=1, crc_out=True,
                              crc_poly=0x385 << 5, crc_init=0x01A << 5, y=0x01A << 5))
            await bench.push(1, words[1])
            await bench.push(1, words[0])
        await bench.write(A_PIN_SET, idle)
        # Manchester uses firmware-controlled direction. Other GPIO values
        # can be driven directly; FlexRay's HCRC engine needs pins 1..7 too.
        await bench.write(A_PIN_OE, 0 if program.name == "eth_tx" else 0xFF)
        await bench.write(A_FLAG_SET, flags)
        for word in words:
            await bench.push(0, word)
        await bench.start(3 if flexray else 1, loopback=flexray)
        first_tick = 2 * (bench.cycles + 1) + report.restart_offset
        trace = bench.monitor(PadTrace(bench, active))
        engine = bench.core.engines[0]
        execute = engine.execute
        evaluations = []
        starts = []

        def state():
            word = program.code[engine.pc]
            edge_wait = word >> 13 == 1 and (word >> 5) & 3 == 3
            return State(engine.pc, (engine.page & 7) if engine.page else -1, bool(engine.annul),
                         bool(engine.page_prefix), bool(engine.wake & 32), bool(edge_wait and engine.to_cnt))

        def record(*args):
            if engine.delay:
                return execute(*args)
            before = state()
            time = (bench.cycles + 1) * 2
            retired = execute(*args)
            kind = "trap" if args[2].ev_timed_out else "retry" if engine.stalled else "complete"
            after = state()
            if kind == "retry" and not before.edge_sampled and after.edge_sampled:
                kind = "sample"
            evaluations.append((time, before, after, kind))
            if before.pc == head and kind not in ("sample", "retry"):
                starts.append(len(evaluations) - 1)
            return retired

        engine.execute = record
        limit = (skip + count + 2) * period + 400 * (config.clkdiv + 1)
        await bench.run_until(lambda: len(starts) == skip + count + 1, limit=limit)
        return trace.edges, evaluations, starts[skip:], first_tick

    measured, evaluations, starts, predicted = asyncio.run(capture())
    # Supply only the model's control decisions. Instruction durations, first
    # tick spacing and all pad opportunities come from the report.
    permitted = set()
    for time, before, after, kind in evaluations:
        assert time == predicted
        step, = [step for step in report.successors(before)
                 if step.target == after and step.kind == kind]
        permitted.update(report.edges_on(before, step, predicted))
        predicted += step.duration
    assert measured <= permitted

    # Pick the exact loop path from the matched control decisions. Assert
    # equality against measured pad edges, including quiet slots and half clocks.
    expected = set()
    for begin, end in zip(starts, starts[1:]):
        iteration = evaluations[begin:end]
        start_time, end_time = iteration[0][0], evaluations[end][0]
        assert end_time - start_time == 2 * period
        path = [(before, after, kind) for _, before, after, kind in iteration]
        cycle, = [cycle for cycle in candidates
                  if [(state, step.target, step.kind) for state, step in cycle.path] == path]
        for (offset, state), (_, step) in zip(cycle.offsets(), cycle.path):
            for time, pin, kind in report.edges_on(state, step, offset):
                if kind == "value" and state.pc - head in active.get(pin, ()):
                    expected.add((start_time + time, pin, kind))
    first, last = (evaluations[i][0] for i in (starts[0], starts[-1]))
    actual = {edge for edge in measured if first <= edge[0] < last}
    assert expected == actual
    assert len(actual) == count * sum(map(len, active.values()))
    print(f"{program.name}: {count} periods x {period} clocks, {len(actual)} exact pad edges")


def test_protocol_checks_and_cli(tmp_path, capsys):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"clkdiv": 3, "side_base": 2, "autopull": True, "autopush": True}))
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"constraints": [
        {"name": "SCK period", "loop": "0", "kind": "period", "min": 16, "max": 16, "no_stall": True},
        {"name": "SCK high", "loop": "0", "kind": "high", "pin": 2, "min": 8, "max": 8, "no_stall": True},
        {"name": "SCK low", "loop": "0", "kind": "low", "pin": 2, "min": 9, "no_stall": True},
        {"name": "unconditional", "loop": "0", "kind": "period", "max": 16},
        {"name": "MOSI pulse", "loop": "0", "kind": "pulse", "pin": 0, "min": 1, "no_stall": True},
    ]}))
    out = tmp_path / "spi.hex"
    args = [str(ROOT / "sw/programs/spi_master.pasm"), "--config", str(config), "--check", str(spec)]
    assert main([*args, "-o", str(out)]) == 1
    stdout = capsys.readouterr().out
    assert "EDGE-TIMING REPORT" in stdout
    assert "PASS SCK period: 16 clocks" in stdout
    assert "PASS SCK high: 8 clocks" in stdout
    assert "FAIL SCK low: 8 clocks" in stdout
    assert "FAIL unconditional: runtime stalls" in stdout
    assert "FAIL MOSI pulse: pulse widths cannot be established" in stdout
    assert out.read_text() == "".join(f"{word:04x}\n" for word in assemble_file(args[0]).code)


def test_proof_footprint_and_runtime_paths():
    program = assemble("""
        .side_set 1
        .trap end
        skip xodd side 0
        mov pins, x late side 1
        wait 1 flag 0 timeout side 0 [3]
        mget x, mac.res side 0
        ljmp end side 0
        end: out pindirs, 3 side 0
    """)
    report = edge_timing(program, EngineConfig(clkdiv=2, out_base=14, out_count=2,
                                               side_base=15, diff=True, autopull=True))
    # Pin 15 is unbonded; the direction write wraps from 14 to 0.
    assert set(report.instructions[1].edges()) == {(1, 14, "value")}
    assert set(report.instructions[-1].edges()) == {(0, 0, "enable")}
    assert {step.kind: step.duration for step in report.successors(State(2))} == {
        "complete": 24, "retry": 6, "trap": 6}
    assert report.successors(State(3))[-1].kind == "retry"
    assert report.successors(State(4))[0].target == State(5, 0, page_prefix=True)
    assert report.successors(State(5, 0, page_prefix=True))[0].target == State(6)
    assert report.first_offsets() == {0: 0, 1: 6, 2: 12}
    overlap = edge_timing(program, EngineConfig(out_base=5, side_base=6, diff=True))
    assert set(overlap.instructions[1].edges()) == {
        (0, 6, "value"), (1, 5, "value"), (1, 6, "value")}
    # In an actual issue the mirrored late write replaces side-set on pin 6.
    # A cancelled operation leaves just the early side-set.
    for cancelled, expected in [(False, {(1, 5, "value"), (1, 6, "value")}),
                                (True, {(0, 6, "value")})]:
        state = State(1, cancelled=cancelled)
        step, = overlap.successors(state)
        assert set(overlap.edges_on(state, step)) == expected


def test_half_clock_and_enable_pulse_checks():
    program = assemble("""
        .side_set 1 pindirs
        bit: mov pins, ~null side 1 [1]
        mov pins, null late side 0
        nop side 0 [1]
    """)
    report = edge_timing(program, EngineConfig(out_base=3, side_base=3, diff=True))
    results = report.check({"constraints": [
        {"loop": "bit", "kind": "high", "pin": 3, "min": 2.5, "max": 2.5},
        {"loop": "bit", "kind": "low", "pin": 4, "min": 2.5, "max": 2.5},
        {"loop": "bit", "kind": "high", "pin": 4, "signal": "enable", "min": 2, "max": 2},
        {"loop": "bit", "kind": "low", "pin": 3, "signal": "enable", "min": 3, "max": 3},
    ]})
    assert all(passed for passed, _ in results), results


def test_timeout_loop_includes_each_required_failed_evaluation():
    p = assemble(".trap handler\nwait 1 gpio 0 timeout [3]\nhandler: jmp 0")
    report = edge_timing(p, EngineConfig(clkdiv=2, timeout=2))
    durations = {loop.path[0][1].kind: loop.duration // 2 for loop in report.loops}
    # Success uses the three encoded delay ticks. Persistent failure consumes
    # three evaluations and drops the delay. The handler then jumps in one tick.
    assert durations == {"complete": 15, "trap": 12}
    assert "12 clocks on the timeout path with no other retries" in report.render()


@pytest.mark.parametrize("clkdiv", [0, 1, 7])
def test_redirect_cost_including_cancelled_page_and_computed_target(clkdiv):
    p = assemble("""
        .trap resident
        .wrap_target
        top: nop
        jmp pin, slow
        jmp !x, resident
        self: jmp x--, self
        jmp next
        next: jmp top
        page 0
        jmp resident
        out pc, 6
        mov pc, x
        resident: wait 1 pin 0 timeout [3]
        slow: nop
        .wrap
    """)
    report = edge_timing(p, EngineConfig(clkdiv=clkdiv, timeout=2))
    tick = 2 * (clkdiv + 1)  # half clocks
    general = max(4, tick)
    for cancelled in (False, True):
        for pc, duration in ((1, general), (2, tick), (3, tick), (4, tick), (5, tick),
                             (8, general), (9, general)):
            choices = report.successors(State(pc, cancelled=cancelled))
            assert {step.duration for step in choices} == {duration}
        prefix, = report.successors(State(6, cancelled=cancelled))
        assert prefix.target.page_prefix
        assert {step.duration for step in report.successors(prefix.target)} == {general}
    assert {step.kind: step.duration for step in report.successors(State(10))} == {
        "complete": 4 * tick, "retry": tick, "trap": tick}
    for misses in (0, 1):
        assert [step.kind for step in report.successors(State(10), retry_count=misses)] == [
            "complete", "retry"]
    assert [step.kind for step in report.successors(State(10), retry_count=2)] == ["complete", "trap"]
    immediate = edge_timing(p, EngineConfig(clkdiv=clkdiv, timeout=0))
    assert [step.kind for step in immediate.successors(State(10))] == ["complete", "trap"]


def test_pulse_width_includes_path_changes_at_loop_entry():
    program = assemble("""
        top: jmp pin, b
             set pins, 1
             set pins, 0
             jmp top
        b:   set pins, 0
             set pins, 1
             jmp top
    """)
    report = edge_timing(program, EngineConfig(set_count=1))
    # Each traversal lasts five clocks. A alone holds high for one clock,
    # B alone for four. B followed by A holds high for five before A clears it.
    for kind in ("high", "low", "pulse"):
        rule = {"loop": "top", "kind": kind, "pin": 0, "min": 1, "max": 4}
        (passed, message), = report.check({"constraints": [rule]})
        assert not passed and "1..5 clocks" in message
        assert report.check({"constraints": [dict(rule, max=5)]})[0][0]


def test_constant_branch_can_extend_a_pulse_arbitrarily():
    program = assemble("""
        top: jmp pin, hold
             set pins, 0
             set pins, 1
             jmp top
        hold: jmp top
    """)
    report = edge_timing(program, EngineConfig(set_count=1))
    high = {"loop": "top", "kind": "high", "pin": 0}
    low = dict(high, kind="low")
    results = report.check({"constraints": [dict(high, max=1000), dict(high, min=4),
                                             dict(low, min=1, max=1)]})
    assert not results[0][0] and "4..unbounded clocks" in results[0][1]
    assert results[1][0] and results[2][0]


@pytest.mark.parametrize("opcode,low", [
    ("out pc, 1", range(2)), ("out pc, 5", range(32)), ("out pc, 16", range(64)),
    ("mov pc, null", [0]), ("mov pc, ~null", [63]), ("mov pc, ::null", [0]),
    ("mov pc, y", range(64)),
])
def test_computed_jump_targets_from_encoding(opcode, low):
    report = edge_timing(assemble("page 3\n" + opcode), EngineConfig())
    prefix, = report.successors(State(0))
    choices = report.successors(prefix.target)
    assert {step.target.pc for step in choices} == {(3 << 6) | address for address in low}
    # Computed transfers reserve a refill even for a singleton target.
    assert {step.duration for step in choices} == {4}


@pytest.mark.parametrize("wait", ["wait any edge 0", "wait 1 edge 0", "wait 0 edge 0"])
def test_edge_wait_initial_sample_is_in_the_minimum_loop_period(wait):
    program = assemble(f".side_set 1\ntop: {wait} side 1\njmp top side 0")
    report = edge_timing(program, EngineConfig())
    first, = report.graph[State(0)]
    assert first.kind == "sample" and first.target.edge_sampled and first.duration == 2
    assert {s.kind for s in report.graph[first.target]} == {"complete", "retry"}
    assert {loop.duration for loop in report.loops} == {6}  # sample, detection, JMP
    assert "3 clocks including the initial edge sample, plus any further retry ticks" in report.render()
    assert [ok for ok, _ in report.check({"constraints": [
        {"loop": "top", "kind": "period", "min": 3, "max": 3, "no_stall": True},
        {"loop": "top", "kind": "high", "pin": 0, "min": 2, "max": 2, "no_stall": True},
        {"loop": "top", "kind": "period", "max": 3},
    ]})] == [True, True, False]


def test_wake_cancellation_and_timeout_before_edge_detection():
    program = assemble(".trap h\nwake pin\nwait any edge 0 timeout [3]\nh: jmp 0")
    report = edge_timing(program, EngineConfig(timeout=0))
    ready = report.graph[State(0)][0].target
    assert ready.wake
    assert {s.kind: s.duration for s in report.graph[ready]} == {"complete": 8, "trap": 2}
    # Without an armed WAKE, TIMEOUT=0 traps on the first evaluation.
    trap, = report.successors(State(1))
    assert trap.kind == "trap" and trap.target == State(2)
    skipped, = report.successors(State(1, cancelled=True, wake=True))
    assert skipped.kind == "complete" and skipped.duration == 8 and skipped.target == State(2)
    cancelled_wake, = report.successors(State(0, cancelled=True))
    assert not cancelled_wake.target.wake

    report = edge_timing(program, EngineConfig(timeout=2))
    assert {s.kind for s in report.graph[ready]} == {"complete", "sample"}
    observed = next(s.target for s in report.graph[ready] if s.kind == "sample")
    assert {s.kind for s in report.successors(observed, retry_count=1)} == {"complete", "retry"}
    assert {s.kind for s in report.successors(observed, retry_count=2)} == {"complete", "trap"}
    # WAKE + first sample + another retry + timeout + cached JMP.
    assert {loop.duration // 2 for loop in report.loops if any(
        step.kind == "trap" for _, step in loop.path)} == {5}
