"""SEESAW (f14b) transmitter. The host gives only n and the n data bytes."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMER, PULSER = 0, 1
PIN_OUT, PIN_OE, MAC_CTRL = 0x63, 0x64, 0x7A


async def setup(bench):
    await bench.write(PIN_OUT, 0)
    await bench.write(PIN_OE, 0b11)             # A and B: outputs, low
    await bench.setup(FRAMER, assemble_file(os.path.join(HERE, "framer.pasm")), 0,
                      EngineConfig(autopull=True, pull_thresh=16))
    await bench.setup(PULSER, assemble_file(os.path.join(HERE, "pulser.pasm")), 0,
                      EngineConfig(out_base=0, out_count=2))
    await bench.write(MAC_CTRL, FRAMER | 4)     # the framer owns the multiply unit
    await bench.start(1 << FRAMER | 1 << PULSER)


async def send(bench, msg):
    data = list(msg)
    words = [len(data)]
    for i in range(0, len(data), 2):
        words.append(data[i] << 8 | (data[i + 1] if i + 1 < len(data) else 0))
    await bench.send(FRAMER, words)
