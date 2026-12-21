"""TALLYHOP answerer on Chronium: loads the firmware, then collects its log.

Engine 0 (answer.pasm) receives, checks, replies and logs; engine 1
(watch.pasm) builds the tables at start, then flags runs too short to be
valid. The host does nothing while the asker talks; afterwards it copies the log out of the packet RAM."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
RAM_ADDR, RAM_DATA, MAC_CTRL = 0x68, 0x69, 0x7A
LOG_COUNT, LOG = 12, 160


async def setup(bench):
    answer = assemble_file(os.path.join(HERE, "answer.pasm"))
    watch = assemble_file(os.path.join(HERE, "watch.pasm"))
    await bench.setup(0, answer, 0, EngineConfig(set_count=1, pull_thresh=12, timeout=600))
    await bench.setup(1, watch, 0, EngineConfig(timeout=71))
    await bench.write(MAC_CTRL, 1 | 4)      # engine 1 owns the MAC first; it gives it to engine 0
    await bench.start(0b11)
    await bench.run(30_000)                 # the firmware builds its tables, then listens


async def receive(bench, info):
    # the last reply ends at most about 10,000 clocks after the last request
    await bench.run(int(info["clocks"]) + 20_000)
    await bench.write(RAM_ADDR, LOG_COUNT)
    count = await bench.read(RAM_DATA)
    await bench.write(RAM_ADDR, LOG)
    got = []
    for _ in range(min(count, info["requests"])):
        k = await bench.read(RAM_DATA)
        tag = await bench.read(RAM_DATA)
        n = await bench.read(RAM_DATA)
        got.append({"tag": tag, "data": [await bench.read(RAM_DATA) for _ in range(n & 7)], "try": k})
    return got
