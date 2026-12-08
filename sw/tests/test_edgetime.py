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
     [0, 0x5500, 0], "b0", 1, 6, 5, {0: (0,)}, 1, 2),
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
        first_tick = 2 * (bench.cycles + 1) + report.tick
        trace = bench.monitor(PadTrace(bench, active))
        engine = bench.core.engines[0]
        execute = engine.execute
        evaluations = []
        starts = []

        def state():
            return State(engine.pc, (engine.page & 7) if engine.page else -1, bool(engine.annul))

        def record(*args):
            if engine.delay:
                return execute(*args)
            before = state()
            time = (bench.cycles + 1) * 2
            execute(*args)
            kind = "trap" if args[3].ev_timed_out else "retry" if engine.stalled else "complete"
            evaluations.append((time, before, state(), kind))
            if before.pc == head and kind != "retry":
                starts.append(len(evaluations) - 1)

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
        permitted.update(report.instructions[before.pc].edges(predicted))
        step, = [step for step in report.successors(before)
                 if step.target == after and step.kind == kind]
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
        for offset, state in cycle.offsets():
            for time, pin, kind in report.instructions[state.pc].edges(offset):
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
    assert report.successors(State(4))[0].target == State(5, 0)
    assert report.successors(State(5, 0))[0].target == State(6)
    assert report.first_offsets() == {0: 0, 1: 6, 2: 12}
    overlap = edge_timing(program, EngineConfig(out_base=5, side_base=6, diff=True))
    assert set(overlap.instructions[1].edges()) == {
        (0, 6, "value"), (1, 5, "value"), (1, 6, "value")}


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
