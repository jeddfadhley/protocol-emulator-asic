"""cJTAG (IEEE 1149.7, OScan1) controller on PEMU.

Engine 0 runs cjtag_oscan1.pasm: it sends the escape sequence and the
online activation (OAC/EC/CP), then performs IR and DR scans as OScan1
packets (nTDI, TMS, TDO), walking the TAP state machine itself. The host
only pushes, per scan, a header word (IR/DR flag and bit count) and the
data bits. TMSC is a GPIO (pin 0, pull-up) that the firmware releases in
every TDO slot; no target is attached, so TDO reads 1.

The decoder shows each scan in its "bitstring-tdi" annotation as
"<IR|DR> TDI: <bits, last shifted first> (0x<hex>), <n> bits"."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

TMSC = 0                       # uio[0], open collector with pull-up
TCKC = 8                       # uo_out[0]
DIV = 1                        # 2 clocks per tick
DECODER = "cjtag"
CHANNELS = {"tckc": TCKC, "tmsc": TMSC}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "bitstring-tdi"


def scan_words(ir, n, value):
    words = [(ir & 1) | n << 1]
    for i in range(0, n, 16):
        words.append((value >> i) & 0xFFFF)
    return words


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "cjtag_oscan1.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=TMSC, out_count=1, set_base=TMSC,
                       set_count=1, side_base=TCKC, out_right=True,
                       autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)

    want, words = [], []
    for _ in range(14):
        ir = rng.randrange(2)
        n = rng.choice([rng.randint(1, 8), rng.randint(1, 40), 16, 32])
        v = rng.getrandbits(n)
        words += scan_words(ir, n, v)
        reg = "IR" if ir else "DR"
        want.append(f"{reg} TDI: {v:0{n}b} (0x{v:x}), {n} bits")
    await b.send(0, words)
    await b.run(30_000)                  # the last scans still in the FIFO
    return want
