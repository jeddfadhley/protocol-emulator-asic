"""cJTAG (IEEE 1149.7, OScan1) controller on PEMU engine 0.

The firmware (cjtag_oscan1.pasm) makes the escape sequence, the online
activation code, and then whole IR/DR scans as OScan1 packets (nTDI, TMS,
TDO), generating the TMS path of each scan itself. The host only sends one
command word per scan (IR/DR flag and bit count) and the scan data.
TMSC is released in every TDO slot; no target is attached, so the pulled-up
line reads 1 there (the TDO bitstrings are all ones and are not judged).

The judged annotation is sigrok's "bitstring-tdi": "DR TDI: <bits> (0x..),
N bits" (or IR), bits written last-shifted first."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_OE, A_PIN_OUT  # noqa: E402

TCKC, TMSC = 0, 1              # uio[0], uio[1] (open-drain capable)
DIV = 1                        # 2 clocks per tick; TCKC half period 4 ticks
DECODER = "cjtag"
CHANNELS = {"tckc": TCKC, "tmsc": TMSC}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "bitstring-tdi"


def program():
    prog = assemble_file(os.path.join(HERE, "cjtag_oscan1.pasm"))
    # SET cannot take a label: the return addresses are .defines; check them.
    for name in ("trail", "t2", "idle", "dr", "d1", "d2", "shift"):
        want = prog.labels[name]
        src = open(os.path.join(HERE, "cjtag_oscan1.pasm")).read()
        assert f".define R_{name.upper()} {want}\n" in src, name
    return prog


def scan_words(ir, bits):
    """Command word + data words (LSB = first bit shifted)."""
    n = len(bits)
    words = [(ir << 15) | (n - 1)]
    for i in range(0, n, 16):
        words.append(sum(b << k for k, b in enumerate(bits[i:i + 16])))
    return words


async def scenario(b, rng):
    prog = program()
    cfg = EngineConfig(clkdiv=DIV, side_base=TCKC, set_base=TMSC, set_count=1,
                       out_base=TMSC, out_count=1, out_right=True,
                       autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_OUT, 0)
    await b.write(A_PIN_OE, (1 << TCKC) | (1 << TMSC))   # both driven, low
    await b.run(20)
    await b.start(1)

    want, words, total = [], [], 0
    for _ in range(rng.randint(6, 10)):
        ir = rng.random() < 0.4
        n = rng.randint(1, 16) if ir else rng.randint(1, 72)
        bits = [rng.randrange(2) for _ in range(n)]
        words += scan_words(int(ir), bits)
        total += n + 8
        s = "".join(str(x) for x in reversed(bits))   # last-shifted bit first
        want.append(f"{'IR' if ir else 'DR'} TDI: {s} (0x{int(s, 2):x}), {n} bits")
    await b.send(0, words)
    # each packet is about 30 ticks of 2 clocks; generous margin
    await b.run(total * 30 * (DIV + 1) * 2 + 2000)
    return want
