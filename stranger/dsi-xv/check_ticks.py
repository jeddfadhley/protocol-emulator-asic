"""Additional firmware check. Run with PYTHONPATH=sw python3 stranger/dsi/check_ticks.py.

Drive the reference engine once per tick and observe RX pushes directly.
The full runner separately exercises the synchronizer, DMA and host.
"""

import asyncio

from pemu.bench import ModelBench
from pemu.model import Effects

from handin import setup
from sender import FAST, SLOW, TE


async def check():
    bench = ModelBench()
    await setup(bench)
    await bench.run(1)  # restart pulse
    engine = bench.core.engines[0]
    memory = bench.core.imem[0]
    tick = engine.clkdiv + 1
    clock = 0
    sample = tick
    pushes = []

    def hold(level, duration):
        nonlocal clock, sample
        clock += duration
        # 'clock' is measured at the synchronizer output.
        while sample < clock:
            fx = Effects()
            engine.execute(level << 8, 0, memory, fx)
            assert not (fx.oe_mask or fx.out_mask)
            if fx.rx_push is not None:
                pushes.append(fx.rx_push)
            sample += tick

    for widths in ([FAST] * 18, [SLOW] * 18, [40834, 42500] * 9):
        for phase in (-1, 0, 1):
            for byte in range(256):
                # Place the falling start midpoint at this phase modulo tick.
                pad = (phase - clock - widths[0]) % tick
                hold(1, 2 * tick + pad)
                for i in range(9):
                    bit = (byte >> (8 - i)) & 1
                    hold(bit ^ 1, widths[2 * i])
                    hold(bit, widths[2 * i + 1])
                hold(1, round(22 * TE))
                assert pushes == [byte], (widths, phase, byte, pushes)
                pushes.clear()
    print("All 256 bytes passed for 3 timing patterns x 3 start phases.")


if __name__ == "__main__":
    asyncio.run(check())
