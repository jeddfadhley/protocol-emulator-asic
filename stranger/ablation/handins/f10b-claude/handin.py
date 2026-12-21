"""f10b, ORDINAL-4 transmitter: host side. The host sends values only:
{len(data), tag} in one word, then the data bytes two per word."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_OUT, PIN_OE, MAC_CTRL = 0x63, 0x64, 0x7A


async def setup(bench):
    await bench.write(PIN_OUT, 0x0F)            # idle level 1111, then drive it
    await bench.write(PIN_OE, 0x0F)
    prog = assemble_file(os.path.join(HERE, "ordinal4_tx.pasm"))
    cfg = EngineConfig(clkdiv=1, set_base=0, set_count=4)
    await bench.setup(0, prog, 0, cfg)
    await bench.write(MAC_CTRL, 0 | 1 << 2)     # multiply unit: owner engine 0, enabled
    await bench.start(1 << 0)


async def send(bench, msg):
    data = list(msg["data"])
    words = [len(data) << 8 | msg["tag"]]
    for k in range(0, len(data), 2):
        pair = data[k:k + 2] + [0]              # an odd last byte: low half unused
        words.append(pair[0] << 8 | pair[1])
    await bench.send(0, words)


async def finish(bench):
    """Until the FIFO is empty and the engine is stalled at its first `pull`."""
    while True:
        s = await bench.status(0)
        pc = (s & 31) | (s >> 15) << 5
        if (s >> 5) & 7 == 0 and (s >> 11) & 1 and pc == 0:
            return
        await bench.run(100)
