"""SKEW-PAIR sender hand-in (task f11b).

The firmware (skewpair.pasm, engine 0) does all the signalling: the
announce, the unit U = 100 samples, the 3-bit cells (lead wire, lag),
the 4-bit N field, the CRC-8 (on-chip CRC unit), zero padding to an even
cell count, and the >= 1000-sample gap between messages.

The host gives only the message's values: it writes [N, d0, d1, ...] (one
value per packet-RAM word, as given) and starts DMA channel 0 to feed them
to the engine's TX FIFO. Host words per message: 1 (RAM_ADDR) + N + 1 (values)
+ 1 (DMA0) = N + 3 <= ceil(8N / 8) + 4. Everything else is reads (polling
the ready flag), which do not count.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_DMA0, A_FLAGS, A_PIN_OE, A_PIN_OUT, A_RAM_ADDR, A_RAM_DATA, dma_word
from pemu.host import ctrl
from pemu.model import A_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))
READY = 1 << 0          # event flag 0: the firmware waits for a message


async def _wait_flag(bench, want):
    for _ in range(1_000_000):
        if bool(await bench.read(A_FLAGS, pop=False) & READY) == want:
            return
        await bench.run(16)
    raise TimeoutError("firmware never became ready")


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "skewpair.pasm"))
    cfg = EngineConfig(clkdiv=0, set_base=0, set_count=2, out_base=0, out_count=2,
                       out_right=True, pull_thresh=8, crc_out=True,
                       crc_poly=0x31 << 8, crc_init=0xFF00)
    await bench.apply(load_writes(0, prog, 0))
    await bench.apply(config_writes(0, prog, 0, cfg))
    await bench.write(A_PIN_OUT, 0x03)      # A and B idle high, data before OE
    await bench.write(A_PIN_OE, 0x03)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await _wait_flag(bench, True)


async def send(bench, msg):
    data = [int(v) & 0xFF for v in msg["data"]]
    await _wait_flag(bench, True)           # previous message and its gap done
    await bench.write(A_RAM_ADDR, 0)
    for v in [len(data)] + data:
        await bench.write(A_RAM_DATA, v)
    await bench.write(A_DMA0, dma_word(0, len(data) + 1, False))
    await _wait_flag(bench, False)          # firmware has taken N


async def finish(bench):
    await _wait_flag(bench, True)           # last message out, gap done
