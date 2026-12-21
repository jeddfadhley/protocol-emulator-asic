"""WEAVE-8. Only FIFO collection and byte placement happen here."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    for engine, name in enumerate(('decode', 'data', 'parity')):
        program = assemble_file(os.path.join(HERE, name + '.pasm'))
        cfg = (EngineConfig(in_base=8, jmp_pin=9, autopush=True)
               if engine == 0 else EngineConfig(in_base=9, jmp_pin=8))
        await bench.setup(engine, program, 0, cfg)
    await bench.write(0x7A, 6)  # MAC on, initial owner 2
    await bench.start(7)


async def receive(bench, info):
    end = bench.cycles + info['clocks']
    result = []
    # Initially assume every unread header represents a one-byte
    # message. Reserve the header pops and the final flag read.
    polls = 63 + 19 * info['messages']
    await bench.run(2000)

    async def ready(interval):
        # Poll at a bounded rate including the cost of the SPI access.
        nonlocal polls
        while polls > 0 and bench.cycles <= end + 3000:
            polls -= 1
            t = bench.cycles
            if (await bench.status(0)) >> 8 & 7:
                return True
            if bench.cycles < t + interval:
                await bench.run(t + interval - bench.cycles)
        return False

    for _ in range(info['messages']):
        if not await ready(520):
            return []
        n = 1 + await bench.pop(0)
        if n > 16:
            return []
        polls += 4 * (n - 1) - (n // 2 + 1)
        if polls < 1:
            return []
        # The six planes preceding the output burst take >= 456*N
        # clocks. Allow for the header poll, SPI latency and framing.
        if n >= 3:
            await bench.run(456 * n - 1200)
        if not await ready(224):
            return []
        data = []
        first = bench.cycles
        read_cost = 0
        for i in range(n // 2 + 1):
            # Up to 4 * 62 clocks between words, plus table path skew.
            # On SPI, reads themselves cover most of this interval.
            if i:
                due = first + i * 252 - read_cost
                if due > bench.cycles:
                    await bench.run(due - bench.cycles)
            t = bench.cycles
            w = await bench.pop(0)
            read_cost = bench.cycles - t
            if i < n // 2:
                data.extend([w >> 8, w & 255])
            elif n % 2:
                data.append(w & 255)
        result.append(data)
    await bench.run(max(0, end + 100 - bench.cycles))
    return [] if await bench.flags() else result
