"""Oregon Scientific v3.0 OOK transmitter on Chronium: host side.

The host only passes the message's fields: the number of data nibbles, the
id, channel/rolling/flags packed into one word, and the data nibbles packed
four per word. Preamble, sync, bit order, Manchester timing, checksum and
the inter-message gap are all done by the firmware (ook_tx.pasm).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
DATA_PIN = 8                  # uo_out[0]
CLKDIV = 625                  # 626 clocks per tick, 39 ticks per half cell
A_CTRL, A_PIN_CLR, A_PC0 = 0x60, 0x67, 0x76
A_STATUS, A_FIFO = 0x40 + 0xD, 0x40 + 0xF

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "ook_tx.pasm"))
    cfg = EngineConfig(clkdiv=CLKDIV, out_base=DATA_PIN, out_count=1,
                       set_base=DATA_PIN, set_count=1,
                       autopull=True, pull_thresh=16)
    await bench.apply([(A_PIN_CLR, 1 << DATA_PIN)])          # RF off
    await bench.apply(load_writes(ENGINE, _prog) + config_writes(ENGINE, _prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


def _words(msg):
    data = [int(d) & 15 for d in msg["data"]]
    w = [len(data), int(msg["id"]) & 0xFFFF,
         (int(msg["channel"]) & 15) << 12 | (int(msg["rolling"]) & 0xFF) << 4 | (int(msg["flags"]) & 15)]
    for i in range(0, len(data), 4):
        chunk = data[i:i + 4]
        v = 0
        for k, d in enumerate(chunk):
            v |= d << (12 - 4 * k)
        w.append(v)
    return w


async def _tx_level(bench):
    return ((await bench.read(A_STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    for w in _words(msg):
        while await _tx_level(bench) >= 4:          # reads are free
            await bench.run(2000)
        await bench.write(A_FIFO, w)


async def finish(bench):
    # done when the engine has taken every word and is back at its first
    # instruction (the header pull), which it reaches only after the last
    # message's final bit cell and the gap that follows it
    while True:
        st = await bench.read(A_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc == 0 and (st >> 11) & 1:
            return
        await bench.run(5000)
