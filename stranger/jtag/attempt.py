"""JTAG controller on PEMU, judged by sigrok's "jtag" decoder.

The firmware (jtag.pasm, engine 0) resets the TAP, then runs IR and DR scans
the host asks for: it drives TCK, TMS and TDI and samples TDO. The host only
sends "scan IR/DR of n bits" plus the TDI bits, and reads the TDO bits back.
A small TAP target model (below) drives TDO on ui_in[0] so that the
controller's TDO capture is checked too.

Messages from rng: pairs of an IR scan (4 bits, random instruction) and a DR
scan (random length 1-64, random data). The decoder shows each scan in the
"bitstring-tdi" class as "IR TDI: <bits> (0x<hex>), <n> bits".
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

TDO, TDI, TMS, TCK = 8, 9, 10, 11   # TDO in = ui_in[0]; outputs uo_out[1..3]
DIV = 1                             # 2 clocks per tick
DECODER = "jtag"
CHANNELS = {"tdi": TDI, "tdo": 16, "tck": TCK, "tms": TMS}   # trace bit 16 = ui_in[0]
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "bitstring-tdi"
IR_LEN = 4

# TAP state machine (IEEE 1149.1), next state for TMS = 0 / 1.
NEXT = {
    "TLR": ("RTI", "TLR"), "RTI": ("RTI", "SELDR"),
    "SELDR": ("CAPDR", "SELIR"), "CAPDR": ("SHDR", "EX1DR"), "SHDR": ("SHDR", "EX1DR"),
    "EX1DR": ("PADR", "UPDR"), "PADR": ("PADR", "EX2DR"), "EX2DR": ("SHDR", "UPDR"),
    "UPDR": ("RTI", "SELDR"),
    "SELIR": ("CAPIR", "TLR"), "CAPIR": ("SHIR", "EX1IR"), "SHIR": ("SHIR", "EX1IR"),
    "EX1IR": ("PAIR", "UPIR"), "PAIR": ("PAIR", "EX2IR"), "EX2IR": ("SHIR", "UPIR"),
    "UPIR": ("RTI", "SELDR"),
}


class TapTarget:
    """A JTAG target with a 4-bit IR: 0x1 IDCODE (32 bits), 0xF BYPASS
    (1 bit), anything else a 32-bit read/write USER register. Samples TMS/TDI
    on TCK rising edges, changes TDO on falling edges. Records the TDO bit it
    presented at every shifting rising edge, one list per scan."""

    IDCODE = 0x1BADB477

    def __init__(self):
        self.state = "TLR"
        self.prev = 0
        self.ir = 0x1
        self.user = 0
        self.sr, self.n = 0, 1
        self.out = 1
        self.scans = []

    def _dr(self):
        if self.ir == 0xF:
            return 0, 1
        if self.ir == 0x1:
            return self.IDCODE, 32
        return self.user, 32

    def step(self, wires):
        tck = (wires >> TCK) & 1
        if tck and not self.prev:
            tms, tdi = (wires >> TMS) & 1, (wires >> TDI) & 1
            s = self.state
            if s in ("SHDR", "SHIR"):
                self.scans[-1].append(self.out)
                self.sr = (self.sr >> 1) | (tdi << (self.n - 1))
            self.state = s = NEXT[s][tms]
            if s == "TLR":
                self.ir = 0x1
            elif s == "CAPIR":
                self.sr, self.n = 0b0001, IR_LEN
                self.scans.append([])
            elif s == "CAPDR":
                self.sr, self.n = self._dr()
                self.scans.append([])
            elif s == "UPIR":
                self.ir = self.sr
            elif s == "UPDR" and self.ir not in (0x1, 0xF):
                self.user = self.sr
        elif not tck and self.prev:
            if self.state in ("SHDR", "SHIR"):
                self.out = self.sr & 1
        self.prev = tck
        return self.out


async def scan(b, ir, n, value):
    """One scan: send the command and TDI words, return the TDO bits."""
    words = [((n - 1) << 1) | int(ir)]
    words += [(value >> (16 * i)) & 0xFFFF for i in range((n + 15) // 16)]
    nrx = n // 16 + 1
    got, i = [], 0
    for _ in range(100_000):
        if i == len(words) and len(got) == nrx:
            break
        st = await b.status(0)
        for _ in range(min((st >> 8) & 7, nrx - len(got))):
            got.append(await b.pop(0))
        if i < len(words) and ((st >> 5) & 7) < 4:
            await b.push(0, words[i])
            i += 1
    else:
        raise TimeoutError("scan did not complete")
    bits = []
    for k in range(n // 16):
        bits += [(got[k] >> j) & 1 for j in range(16)]
    r = n % 16
    bits += [(got[-1] >> (16 - r + j)) & 1 for j in range(r)]
    return bits


def text(kind, n, value):
    return f"{kind} TDI: {value:0{n}b} (0x{value:x}), {n} bits"


async def scenario(b, rng):
    tap = b.ui(TapTarget(), 0)
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "jtag.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=TDI, set_base=TMS, set_count=1,
                       side_base=TCK, in_base=TDO, out_right=True, in_right=True,
                       autopull=True, autopush=True, pull_thresh=16, push_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)

    want = []
    for _ in range(10):
        ins = rng.randrange(1 << IR_LEN)
        n = rng.randint(1, 64)
        data = rng.getrandbits(n)
        for ir, length, value in ((True, IR_LEN, ins), (False, n, data)):
            tdo = await scan(b, ir, length, value)
            if tdo != tap.scans[-1]:
                raise AssertionError(f"TDO read back {tdo}, target sent {tap.scans[-1]}")
            want.append(text("IR" if ir else "DR", length, value))
    await b.run(100)
    return want
