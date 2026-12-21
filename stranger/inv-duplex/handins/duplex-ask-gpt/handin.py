"""FIFO interface for the TALLYHOP asker."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    asker = assemble_file(os.path.join(HERE, "ask.pasm"))
    idle = assemble_file(os.path.join(HERE, "idle.pasm"))
    await bench.setup(0, asker, 0, EngineConfig(set_count=1, timeout=5198))
    await bench.setup(1, idle, 0, EngineConfig(timeout=598))
    await bench.write(0x7A, 4)  # MAC enabled for engine 0
    await bench.start(3)


async def send(bench, msg):
    data = msg["data"]
    for value in (len(data), msg["tag"], *data):
        await bench.push(0, value)
        await bench.run(32)  # allow the FIFO consumer to store each word

    # Only the final outcome is pushed. Space status polls to bound reads.
    while True:
        await bench.run(3000)
        if (await bench.status(0)) & 0x700:
            word = await bench.pop(0)
            result = ("ok", "refused", "silent")[word >> 14]
            outcome = {"result": result, "tries": (word >> 12) & 3}
            if result == "ok":
                outcome["total"] = word & 0xFFF
            return outcome
