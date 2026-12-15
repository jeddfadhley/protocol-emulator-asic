"""Additional engine and DMA tests. Run with sw/ on PYTHONPATH.

Evaluate only engine ticks, using the pin level visible on each tick.
Then replay the resulting FIFO words to exercise the host across RAM wraps.
The full bench and host are tested separately with run_receive.py.
"""

import asyncio
from collections import deque
from itertools import product
import random

from pemu.bench import ModelBench
from pemu.model import Effects

import handin
from sender import edges


async def sweep():
    bench = ModelBench()
    await handin.setup(bench)
    await bench.run(1)  # let the restart pulse act
    engine = bench.core.engines[0]
    program = bench.core.imem[0]
    tick = engine.clkdiv + 1
    rng = random.Random(606)
    events = []
    expected = []
    offset = 0
    # Include runs across byte and trailer boundaries.
    patterns = [(0, 0), (255, 255), (85, 170), (170, 85),
                (128, 1), (127, 254), (15, 240), (240, 15)]
    corners = product((21550, 22222, 22900), (0, 1, 2, 3), (0, 1),
                      patterns, ("long", "short", "mixed", "random"))
    varied = ((rng.uniform(21550, 22900), rng.uniform(0, 3),
               rng.randrange(2), (byte, (byte * 197 + 19) % 256), "random")
              for byte in range(256))

    for t, stretch, toggle, (addr, cmd), noise in [*corners, *varied]:
        phase = rng.randrange(tick)
        elapsed = 0
        level = 1
        fx = Effects()

        def run_until(clock):
            nonlocal elapsed
            while elapsed < clock:
                engine.execute(level << 8, 0, program, fx)
                if fx.rx_push is not None:
                    engine.rxf.append(fx.rx_push)
                    events.append((offset + elapsed, fx.rx_push))
                    fx.rx_push = None
                elapsed += tick

        for i, new_level in edges(toggle, addr, cmd):
            if noise == "long":
                delta = .5 if new_level else -.5
            elif noise == "short":
                delta = -.5 if new_level else .5
            elif noise == "mixed":
                delta = rng.choice([-.5, .5])
            else:
                delta = rng.uniform(-.5, .5)
            # Include the synchronizer's constant two clocks.
            run_until(3000 + phase + round(t * (i + (stretch * new_level + delta) / 16)) + 2)
            level = new_level
        run_until(elapsed + 350000)
        assert engine.rxf == [addr * 256 + cmd, toggle], (len(expected), engine)
        assert not (engine.timed_out or engine.rx_ovf or fx.out_mask or fx.oe_mask)
        engine.rxf.clear()
        offset += elapsed
        expected.append(dict(address=addr, command=cmd, toggle=toggle))
    print(len(expected), "frames passed at engine tick resolution")
    await replay(events, expected)


async def replay(events, expected):
    """Use the model's RX DMA and RAM port, skipping idle clocks."""
    class FifoBench(ModelBench):
        async def run(self, n):
            target = self.cycles + n
            while pending and pending[0][0] < target:
                when, word = pending.popleft()
                self.cycles = max(self.cycles, when)
                self.core.engines[0].rxf.append(word)
                self._cycle()
            self.cycles = target

        async def read(self, addr, pop=True):
            await self.run(220)
            return await super().read(addr, pop)

    bench = FifoBench()
    bench.ui_drive = 1
    await handin.setup(bench)
    await ModelBench.run(bench, 1)
    # Put the first snapshot between the two words of a frame.
    offset = bench.cycles + 500_000_000 - 1000 - events[600][0]
    pending = deque((offset + t, word) for t, word in events)
    info = dict(messages=len(expected), clocks=pending[-1][0] - bench.cycles)
    result = await handin.receive(bench, info)
    assert result == expected and not pending
    print(len(events), "FIFO words collected across two RAM wraps")


if __name__ == "__main__":
    asyncio.run(sweep())
