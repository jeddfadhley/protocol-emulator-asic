"""DCF77 receiver on engine 0. RX DMA stores eight words per minute."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "dcf77.pasm"))
    config = EngineConfig(clkdiv=249, in_base=8, in_right=True, out_right=True,
                          timeout=239)
    await bench.setup(0, program, 0, config)
    await bench.dma_wide(0, 0, 0x7FF, rx=True)
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])
    words = await bench.ram_read(0, 8 * info["messages"])
    messages = []
    for i in range(0, len(words), 8):
        special, flags, minute, hour, day, weekday, month, year = words[i:i + 8]
        messages.append({
            "special": special,
            "call": flags & 1,
            "summer_announce": (flags >> 1) & 1,
            "cest": (flags >> 2) & 1,
            "cet": (flags >> 3) & 1,
            "leap_announce": (flags >> 4) & 1,
            "minute": minute,
            "hour": hour,
            "day": day,
            "weekday": weekday,
            "month": month,
            "year": year,
        })
    return messages
