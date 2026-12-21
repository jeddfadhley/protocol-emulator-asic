"""TALLYHOP asker. The host packs a message's values into at most four words,
then collects one result word; the firmware (ask.pasm, gap.pasm) does the rest."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
FIFO0 = 0x4F
MAC_CTRL = 0x7A


async def setup(bench):
    await bench.write(0x64, 0)                  # PIN_OE: LINE released
    await bench.write(0x63, 0)                  # PIN_OUT: 0, open drain
    await bench.write(MAC_CTRL, 4 | 0)          # the MAC belongs to engine 0
    await bench.setup(0, assemble_file(os.path.join(HERE, "ask.pasm")), 0,
                      EngineConfig(timeout=600, set_base=0, set_count=1, in_base=0, jmp_pin=0))
    await bench.setup(1, assemble_file(os.path.join(HERE, "gap.pasm")), 0,
                      EngineConfig(in_base=0, jmp_pin=0))
    await bench.start(0b11)


async def send(bench, msg):
    data = list(msg["data"])
    n = len(data)
    words = [msg["tag"] << 12 | n << 8 | data[0]]
    rest = data[1:] + [0]
    words += [rest[i] << 8 | rest[i + 1] for i in range(0, n - 1, 2)]
    for w in words:                             # at most 4: always fits the empty FIFO
        await bench.write(FIFO0, w)
    reads = 0
    while True:                                 # an empty RX FIFO reads 0; a result never is 0
        await bench.run(2500 if reads < 36 else 20000)
        r = await bench.read(FIFO0)
        reads += 1
        if r:
            break
    tries = r >> 12 & 3
    if r >> 14 == 1:
        return {"result": "ok", "total": r & 0xFFF, "tries": tries}
    return {"result": "refused" if r >> 14 == 2 else "silent", "tries": tries}
