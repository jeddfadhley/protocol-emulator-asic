"""Microwire controller on PEMU, judged by sigrok's "microwire" decoder.

Engine 0 runs microwire_tx.pasm: it raises CS, sends the start bit (1),
clocks N data bits MSB first on SI (stable across each SK rising edge) and
drops CS with SK low. The host only feeds data: per packet a count word
(N - 1) and the data bits packed left-aligned in 16-bit words.

The decoder's "si-bit" annotations ("SI bit: b") carry the bits after the
start bit, one per bit, in order."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR           # noqa: E402

CS, SK, SI, SO = 8, 9, 10, 11   # uo_out[0..3], always driven; SO stays low
DIV = 4                         # 5 clocks per tick; SK period 8 ticks = 40 clocks
DECODER = "microwire"
CHANNELS = {"cs": CS, "sk": SK, "si": SI, "so": SO}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "si-bit"


def pack(bits):
    words = []
    for i in range(0, len(bits), 16):
        chunk = bits[i:i + 16]
        w = 0
        for k, b in enumerate(chunk):
            w |= b << (15 - k)
        words.append(w)
    return words


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "microwire_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=SI, out_count=1, set_base=CS, set_count=3,
                       side_base=SK, autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, (1 << CS) | (1 << SK) | (1 << SI) | (1 << SO))  # all idle low
    await b.run(20)
    await b.start(1)

    # Packets in typical Microwire shapes (opcode + address [+ data]) and
    # arbitrary lengths, all bits from rng.
    want, words = [], []
    total = 0
    for _ in range(12):
        n = rng.choice([rng.randrange(1, 49), 2 + 6, 2 + 8, 2 + 6 + 8, 2 + 7 + 16, 2 + 8 + 16])
        bits = [rng.randrange(2) for _ in range(n)]
        words += [n - 1] + pack(bits)
        want += [f"SI bit: {v}" for v in bits]
        total += n + 4
    await b.send(0, words)
    await b.run(total * 8 * (DIV + 1) + 2000)
    return want
