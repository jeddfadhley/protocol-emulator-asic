"""RAILFLIP-T2 listener. The RX DMA stream is ch, k, then k words."""
import os

from pemu import EngineConfig, assemble, assemble_file
from pemu.bench import ModelBench
from pemu.host import ext_writes
from pemu.model import A_MAC_CTRL, A_RAM_ADDR, A_RAM_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = 768
END = 1 << 5
ERROR = 1 << 7


def crc_rom():
    """Static state transitions indexed by 2*R + phase + 256*input."""
    table = []
    for address in range(RESULTS):
        phase = address & 1
        shifted = address & 0xfe
        if address & 0x100:  # feedback, including the carry from the input
            shifted ^= (0x07, 0x31)[phase]
        table.append(2 * shifted + (1 - phase))
    return table


async def setup(bench):
    with open(os.path.join(HERE, "rail.pasm")) as f:
        source = f.read()
    for rail in (0, 1):
        pin = 8 + rail
        defines = f".define ME {rail}\n.define OTHER {1-rail}\n"
        await bench.setup(rail, assemble(defines + source), 0,
                          EngineConfig(in_base=pin, jmp_pin=12))
        # NRZ. Sample after 32 phase increments including the edge.
        await bench.apply(ext_writes(rail, {0: pin, 1: 1024, 2: 128}))
        await bench.apply(ext_writes(rail, {0: pin | 0x10}))

    frame = assemble_file(os.path.join(HERE, "frame.pasm"))
    await bench.setup(2, frame, 0, EngineConfig(
        in_base=8, jmp_pin=8, out_right=True, timeout=22,
        crc_init=256, crc_init_x=510))
    await bench.ram_write(0, crc_rom())
    await bench.write(A_MAC_CTRL, 4 | 2)  # enable, owner 2
    await bench.dma_wide(2, RESULTS, 1024 - RESULTS, rx=True)
    await bench.write(A_RAM_ADDR, RESULTS)
    await bench.start(7)


async def receive(bench, info):
    # Supply the capture-end marker. On the parallel register interface
    # the last cycle of a write commits it. Include any pre-write waits
    # by timing a no-op on the same port during the idle lead.
    start = bench.cycles
    await bench.flag_set(0)
    duration = bench.cycles - start
    # On SPI the transaction can continue after commit. Use only the
    # guaranteed time from the first SCK rise to the 24th (ISA section 4)
    # so that the marker cannot cut into a valid capture.
    advance = duration if isinstance(bench, ModelBench) else 23 * 8
    await bench.run(info["clocks"] - duration - advance)
    await bench.flag_set(END)
    await bench.run(520)
    if await bench.flags() & ERROR:
        return []

    messages = []
    for _ in range(info["messages"]):
        ch = await bench.read(A_RAM_DATA)
        k = await bench.read(A_RAM_DATA)
        words = [await bench.read(A_RAM_DATA) for _ in range(k)]
        messages.append({"ch": ch, "words": words})
    return messages
