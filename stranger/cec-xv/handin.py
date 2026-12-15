"""Listen on ui_in[0] and collect CEC blocks from engine 0's RX DMA."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "cec.pasm"))
    config = EngineConfig(clkdiv=1749, in_base=8, jmp_pin=8)
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 5 * 16, rx=True)  # one word per block
    await bench.start(1)
    await bench.run(3500)  # arm the first edge wait on idle high


async def receive(bench, info):
    await bench.run(info["clocks"])
    end, _ = await bench.dma_state(0)
    words = await bench.ram_read(0, end)

    messages = []
    frame = []
    for word in words:
        frame.append((word >> 1) & 0xff)
        if word & 1:
            messages.append({
                "initiator": frame[0] >> 4,
                "destination": frame[0] & 15,
                "opcode": frame[1] if len(frame) > 1 else None,
                "operands": frame[2:],
            })
            frame = []
    return messages
