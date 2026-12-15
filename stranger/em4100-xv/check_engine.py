"""Additional pin phase sweeps using pemu.Engine without the host or DMA.

Run with PYTHONPATH=sw python3 stranger/em4100/check_engine.py.
This supplements the full run_receive.py test. Speed up by skipping delay
ticks and repeated stalled WAIT evaluations between pin edges.
"""
import asyncio

from pemu.bench import ModelBench
from pemu.model import Effects
import generate
import handin


def run(changes, phase):
    b = ModelBench()
    asyncio.run(handin.setup(b))
    engine = b.core.engines[0]
    imem = b.core.imem[0]
    engine.restart()
    flags = 0
    pushed = []
    period = engine.clkdiv + 1
    tick = phase
    pos = 0
    while tick < changes[-1][0]:
        while changes[pos + 1][0] <= tick:
            pos += 1
        fx = Effects()
        pc = engine.pc
        engine.execute(changes[pos][1] << 8, flags, imem, fx)
        flags = (flags | fx.flag_set) & ~fx.flag_clr
        if fx.rx_push is not None:
            pushed.append(fx.rx_push)
        skip = engine.delay
        engine.delay = 0
        if engine.stalled and not fx.ev_timed_out:
            skip = (changes[pos + 1][0] - tick - 1) // period
            if imem[pc] & 16:
                skip = min(skip, engine.timeout - engine.to_cnt)
            engine.to_cnt = (engine.to_cnt + skip) & 65535
        engine.time = (engine.time + skip) & 65535
        tick += (1 + skip) * period
    return pushed


def check(case, phases, sweep_hz=None):
    edges, messages = generate.generate(case, sweep_hz)
    expected = []
    for item in messages:
        m = item["msg"]
        expected.extend([m["customer"], m["data"] >> 16, m["data"] & 65535])
    for phase in phases:
        got = run(edges, phase)
        assert got == expected, (case, sweep_hz, phase, got, expected)
    return len(messages)


if __name__ == "__main__":
    for case in ("mixed", "fast", "slow", "errors"):
        n = check(case, range(20))
        print(case, n, "messages, all 20 phases OK", flush=True)
    for khz in range(100, 151):
        check("sweep", [khz % 20], khz * 1000)
    print("100 through 150 kHz, step 1 kHz, 12 frames each OK")
