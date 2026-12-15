"""NINEPAIR (f09a) sender hand-in.

The host only passes the message's values: n = the number of payload bits,
then the bits themselves packed MSB first into 16-bit words (the last word
filled with zeros after the payload; the firmware never reads those bits).
Grouping, pad bits, the check, the MARKER, the symbol coding, all run timing,
the closing run and the gaps are done by ninepair_tx.pasm on engine 0.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_FLAG_CLR, A_PC0, A_PIN_OE, A_PIN_OUT, R_FIFO, R_STATUS

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
BASE = 0x40          # engine 0's register block
POLL_LIMIT = 200_000


def _program():
    prog = assemble_file(os.path.join(HERE, "ninepair_tx.pasm"))
    assert prog.labels["table"] == 64, "the symbol table must start at word 64"
    return prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(clkdiv=0, set_base=0, set_count=1, out_base=0, out_count=1,
                       autopull=True, pull_thresh=16)
    await bench.write(A_PIN_OUT, 0)            # DATA idles 0
    await bench.write(A_PIN_OE, 1)             # drive uio[0]
    await bench.write(A_FLAG_CLR, 0xFF)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(4)


async def _free(bench):
    """Free TX FIFO slots, polling (reads only) until there is at least one."""
    for _ in range(POLL_LIMIT):
        level = (await bench.read(BASE + R_STATUS, pop=False) >> 5) & 7
        if level < 4:
            return 4 - level
    raise TimeoutError("TX FIFO never drained")


async def send(bench, msg):
    bits = msg["bits"]
    n = len(bits)
    words = [n]
    for i in range(0, n, 16):
        chunk = bits[i:i + 16]
        words.append(int(chunk, 2) << (16 - len(chunk)))
    # Read STATUS only when the slots known to be free are used up: the
    # engine only ever takes words, so a free slot seen stays free. This
    # keeps the host well ahead of the engine when accesses are slow (SPI).
    free = 0
    for w in words:
        if free == 0:
            free = await _free(bench)
        await bench.write(BASE + R_FIFO, w & 0xFFFF)
        free -= 1


async def finish(bench):
    # wait until every word is taken and the engine is back at `pull` (word 0)
    # with the last frame's closing run done; reads only, no writes.
    for _ in range(POLL_LIMIT):
        st = await bench.read(BASE + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and pc == 0 and (st >> 11) & 1:
            return
    raise TimeoutError("engine never went idle")
