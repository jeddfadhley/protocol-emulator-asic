"""TWO-OF-FOUR (f01b) receiver hand-in.

The firmware (rx.pasm, engine 0) measures every run of LINE, classes it,
decodes the groups, frames the message, checks the group count and the
CRC, and pushes: the data words, the CRC word, then one trailer word = the
number of words (data + CRC, 2..9). On any error it pushes ~code
(0xFFE0..0xFFFF) and halts. RX DMA channel 0 copies everything into packet
RAM from word 0. The host waits for the signal to end, reads the DMA
address (how many words arrived) and the words, and splits them into
messages using the trailers, last message first.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_DMA0_ADDR, A_DMA0_COUNT, A_MAC_CTRL, A_PC0

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
LINE_PIN = 8                    # ui_in[0]
# `wait 0 pin 0 timeout` after END's r3: trap (gap OK) when the high run
# reaches 160 samples; calibrated on the model (159 -> error, 160 -> OK).
GAP_TIMEOUT = 133
IDLE_PC = 64                    # rx.pasm label `idle` (page 1, word 0): its wait for a fall
ERRORS = {1: "run 0 is low", 2: "a run has no class", 3: "illegal group",
          4: "symbol group count not a multiple of 8 in 16..72", 5: "CRC mismatch",
          6: "END not followed by a gap of >= 160 samples"}


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "rx.pasm"))
    cfg = EngineConfig(clkdiv=0, in_base=LINE_PIN, jmp_pin=LINE_PIN,
                       autopush=True, push_thresh=16, out_right=True,
                       crc_in=True, crc_poly=0x1021, crc_init=0xFFFF,
                       timeout=GAP_TIMEOUT)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_MAC_CTRL, 0x4 | ENGINE)            # MAC: EN, owner engine 0
    await bench.write(A_DMA0_ADDR, 0x8000 | 0)             # RX DMA into RAM from word 0
    await bench.write(A_DMA0_COUNT, 0x7FE)
    await bench.write(0x60, 0x11)                          # CTRL: EN0 + RESTART0
    await bench.run(100)


async def receive(bench, info):
    # wait for the whole signal plus the END gap check and the DMA
    await bench.run(info["clocks"] + 2000)
    pc = await bench.read(A_PC0, pop=False)
    n = (await bench.read(A_DMA0_ADDR, pop=False)) & 0x3FF
    data = await bench.ram_read(0, n) if n else []
    if data and data[-1] >= 0xFFE0:
        t = data[-1]
        return [f"error: {ERRORS.get(~t & 0x1F, 'code %d' % (~t & 0x1F))}"]
    if pc != IDLE_PC:
        # a frame still open at the end of the capture has no trailer yet
        return ["error: message cut off (capture ended inside a frame)"]
    msgs = []
    i = len(data)
    while i > 0:
        t = data[i - 1]
        if not 2 <= t <= 9 or i - 1 - t < 0:
            return ["error: message cut off or unreadable word stream"]
        words = data[i - 1 - t:i - 1]
        msgs.append(words[:-1])            # drop the CRC word
        i -= 1 + t
    msgs.reverse()
    return msgs
