"""SEESAW on three plain pin engines."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    # Spare bidirectional pads carry the inter-engine bus. A and B are
    # dedicated inputs 8 and 9 and have no connection to these drivers.
    await bench.write(A_PIN_OUT, 1)
    await bench.write(A_PIN_OE, 0xff)
    programs = [
        ("pack", EngineConfig(in_base=3, jmp_pin=5, out_base=1, out_count=2,
                              set_base=1, set_count=2)),
        ("check", EngineConfig(out_right=True, set_base=3, set_count=1)),
        ("edges", EngineConfig(in_base=8, set_base=3, set_count=5,
                               out_base=3, out_count=5)),
    ]
    for engine, (name, config) in enumerate(programs):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, config)
    await bench.start(7)


async def receive(bench, info):
    messages = []
    fields = width = 0
    end = bench.cycles + info["clocks"] + 3000
    await bench.run(2000)
    while bench.cycles < end and len(messages) < info["messages"]:
        before = bench.cycles
        word = await bench.pop(0)
        if not word:
            # Zero is the empty-port value, never a firmware word.
            # Space out empty polls to stay within the read budget.
            # On SPI leave more time to drain a nearly full FIFO.
            cost = bench.cycles - before
            interval = 640 if cost < 150 else 590
            await bench.run(max(0, interval - cost))
            continue
        # Strip the FIFO packing marker. Full words hold 14 field bits.
        if word & 0x8000:
            fields = (fields << 14) | (word & 0x3fff)
            width += 14
            continue
        # A terminal word has a two-bit prefix and a one-bit verdict.
        bits = word.bit_length() - 3
        fields = (fields << bits) | ((word >> 1) & ((1 << bits) - 1))
        width += bits
        if word & 1:
            # Drop the verified check byte and split off the four-bit tag.
            body = (fields >> 8).to_bytes((width - 4) // 8, "big")
            messages.append({"tag": body[0], "data": list(body[1:])})
        fields = width = 0
    return messages
