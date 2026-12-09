"""Record the data behind the write-up's scroll sections (docs/site/scrolly.py).

    python3 docs/site/scrolly_trace.py        # writes docs/site/scrolly-uart.json

Runs the shipped uart_tx.pasm on the Python reference model (sw/pemu) with CLKDIV 4 (one tick = 5 clocks), once per
byte, and records for every tick which instruction ran and the TX pin level after it. Also stores the assembler's
timing pass for the same program, as printed by `python3 -m pemu.asm --timing programs/uart_tx.pasm`.
It also runs scrolly_branchy.pasm, a transmitter that branches on each bit, as the baseline.
The small checked-in file lets Pages build without the model. Ticks are counted as the timing pass counts them:
tick 0 is the tick on which `pull` completes.
"""
import contextlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sw"))
from pemu.asm import assemble_file  # noqa: E402
from pemu.model import Core, A_PIN_SET, A_CTRL, R_FIFO, engine_base  # noqa: E402
from pemu.host import ModelHost, EngineConfig, setup_writes, ctrl  # noqa: E402
from pemu.scenarios import program, UART_TX_PIN  # noqa: E402
from pemu.timing import main as timing_main  # noqa: E402

DIV = 4
CPT = DIV + 1          # clocks per tick
TICKS = 81             # ticks 0..80: one whole frame, pull to pull
BYTES = [0x55, 0x0F]   # the two bytes of docs/figures/wu-claim.svg


BRANCHY = Path(__file__).with_name("scrolly_branchy.pasm")   # the baseline: branches on each bit; not shipped


def run(byte, prog=None):
    prog = prog or program("uart_tx")
    core = Core()
    host = ModelHost(core)
    cfg = EngineConfig(clkdiv=DIV, out_base=UART_TX_PIN, set_base=UART_TX_PIN, set_count=1, out_right=True, x=7)
    host.apply(setup_writes(0, prog, 0, cfg))
    host.write(A_PIN_SET, 1 << UART_TX_PIN)
    host.write(engine_base(0) + R_FIFO, byte)          # the byte waits in the FIFO before the start
    host.write(A_CTRL, ctrl(enable=1, restart=1))
    engine = core.engines[0]
    states, pins = [], []
    for _ in range(CPT * (TICKS + 2)):
        states.append((engine.pc, engine.delay))
        core.clock()
        pins.append(core.outputs()[2] >> (UART_TX_PIN - 8) & 1)
    # The engine steps on every CPT-th clock. Find the clock on which `pull` (address 0) completes: tick 0.
    first = next(c for c in range(1, len(states)) if states[c][0] != 0)
    tick0 = first - 1
    owner, level, current = [], [], None
    for n in range(TICKS):
        c = tick0 + n * CPT
        pc, delay = states[c]
        if delay == 0:
            current = pc                                # this tick executes the instruction at pc
        owner.append(current)                           # otherwise it is a delay tick of the last instruction
        level.append(pins[c])
        assert all(pins[c + k] == pins[c] for k in range(CPT)), "the pin changed between ticks"
    edges = [n for n in range(1, TICKS) if level[n] != level[n - 1]]
    return {"byte": byte, "owner": owner, "level": level, "edges": edges}


def timing(path=ROOT / "sw/programs/uart_tx.pasm"):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        timing_main([str(path)])
    lines = out.getvalue().splitlines()
    writes = {}
    for line in lines:
        m = re.match(r";\s+line\s+(\d+)\s+.*?(SET|OUT) pins \(value\): tick (.+)$", line)
        if m:
            writes[int(m[1])] = m[3].strip()
    return lines, writes


def main():
    prog = program("uart_tx")
    lines, writes = timing()
    runs = [run(b) for b in BYTES]
    grid = sorted({1 + 8 * k for k in range(10)})
    for r in runs:
        assert set(r["edges"]) <= set(grid), "an edge is off the ticks the timing pass lists"
    # Baseline: the same bytes from a transmitter that branches on each bit. The timing pass must flag it,
    # and its edges must leave the grid, or it is no baseline.
    flagged, _ = timing(BRANCHY)
    assert any("DATA CAN MOVE A PIN WRITE" in line for line in flagged), "the timing pass did not flag the baseline"
    base = [run(b, assemble_file(str(BRANCHY))) for b in BYTES]
    for r in base:
        r.pop("owner")
        r["late"] = [min(e - g for g in grid if g <= e) for e in r["edges"]]      # ticks after the grid line before it
        assert max(r["late"]) > 0
    data = {
        "source": "sw/programs/uart_tx.pasm on the reference model, CLKDIV 4; python3 docs/site/scrolly_trace.py",
        "clkdiv": DIV, "clocks_per_tick": CPT, "clk_hz": 50_000_000, "ticks": TICKS,
        "program": [{"addr": a, "line": ln, "text": re.sub(r"\s+", " ", text), "tick": writes.get(ln, "")}
                    for a, (ln, text) in enumerate(prog.lines)],
        "timing_tool": lines,
        "write_ticks": grid,
        "runs": runs,
        "baseline": {"source": "docs/site/scrolly_branchy.pasm (not shipped), same model, same configuration",
                     "flag": [line for line in flagged if "DATA CAN MOVE" in line or "decides on" in line], "runs": base},
    }
    path = Path(__file__).with_name("scrolly-uart.json")
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    print("baseline: " + "; ".join(f"0x{r['byte']:02X} edges at ticks {r['edges']}, late by {r['late']}" for r in base))
    print(f"wrote {path.name}: " + "; ".join(f"0x{r['byte']:02X} edges at ticks {r['edges']}" for r in runs))


if __name__ == "__main__":
    main()
