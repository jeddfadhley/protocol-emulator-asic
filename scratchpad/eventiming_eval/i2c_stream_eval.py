"""Evaluate sw/programs/proposed/i2c_stream.pasm: encoder from i2c_master's
host words, the i2c scenario's checks, sigrok i2c decode, UM10204 limits at
50 and 66 MHz. Run from sw/."""
import asyncio, sys
sys.path.insert(0, ".")
from pemu import scenarios as sc, sigrok, spec_audit as sa, independent as ind
from pemu.asm import assemble_file
from pemu.host import EngineConfig
from pemu.periph import I2cTarget
from pemu.model import A_FLAGS

PROG = assemble_file("programs/proposed/i2c_stream.pasm")

def cfg(div=1):
    return EngineConfig(clkdiv=div, out_base=sc.SDA, out_count=2, set_base=sc.SCL, set_count=1,
                        in_base=sc.SDA, autopull=True, pull_thresh=15, push_thresh=5, timeout=400)

class Enc:
    """i2c_master words -> symbols (scl_low, sda) with SDA as pindir (1 = low)."""
    def __init__(self):
        self.busy, self.sda = False, 0
        self.syms, self.marks = [], []     # marks: (first symbol index of the 9 bits, ack-read?)
    def clock(self, d): self.syms.append((1, d)); self.sda = d
    def high(self, d): self.syms.append((0, d)); self.sda = d
    def word(self, w):
        start, data, ack, stop = w >> 15 & 1, ~(w >> 7) & 0xFF, w >> 6 & 1, w >> 5 & 1
        if start:
            if self.busy:
                self.clock(0)                  # SCL low, release SDA, SCL high
            self.high(1)                       # SDA falls while SCL is high
            self.busy = True
        self.marks.append(len(self.syms))
        for i in range(7, -1, -1):
            self.clock(0 if data >> i & 1 else 1)
        self.clock(1 if ack else 0)
        if stop:
            self.clock(1); self.high(0); self.busy = False
    def words(self):
        s = list(self.syms)
        if not s or s[0][0] == 1: s.insert(0, (0, self.sda)); self.marks = [m + 1 for m in self.marks]
        while len(s) % 5: s.append((0, s[-1][1]))
        out = []
        for k in range(0, len(s), 5):
            v = 0
            for j in range(5):
                a2 = s[k + j][1]
                nxt = s[k + j + 1] if k + j + 1 < len(s) else (0, a2)
                v = v << 3 | a2 << 2 | nxt[0] << 1 | a2     # A1 of the next symbol keeps SDA
            out.append(v << 1)
        self.syms = s
        return out

def decode(rx, marks):
    bits = []
    for r in rx:
        bits += [(r >> (4 - j)) & 1 for j in range(5)]
    res = []
    for m in marks:
        b = bits[m:m + 9]
        res.append(sum(x << (8 - i) for i, x in enumerate(b)))
    return res

async def xfer(b, words, polls=1_000_000):
    e = Enc()
    for w in words: e.word(w)
    tx = e.words()
    rx = []
    for i in range(0, len(tx), 4):
        await b.send(0, tx[i:i + 4], polls=polls)
        rx += await b.drain(0, len(tx[i:i + 4]), polls)
    return decode(rx, e.marks)

W = sc.i2c_word

async def scen_i2c(b):          # the checks of scenarios.i2c, unchanged
    dev = b.gpio(I2cTarget(sc.SDA, sc.SCL, address=0x50, stretch=7))
    await b.setup(0, PROG, 0, cfg()); await b.start(1)
    res = await xfer(b, [W(0xA0, start=True), W(0x10), W(0xDE), W(0xAD), W(0xBE, stop=True)])
    assert [r >> 1 for r in res] == [0xA0, 0x10, 0xDE, 0xAD, 0xBE], res
    assert [r & 1 for r in res] == [0] * 5
    assert dev.mem[0x10:0x13] == [0xDE, 0xAD, 0xBE]
    res = await xfer(b, [W(0xA0, start=True), W(0x10), W(0xA1, start=True), W(ack=True), W(ack=True),
                         W(ack=False, stop=True)])
    assert [r >> 1 for r in res[3:]] == [0xDE, 0xAD, 0xBE], [hex(r) for r in res]
    assert [r & 1 for r in res] == [0, 0, 0, 0, 0, 1], res
    await b.run(200)
    assert dev.log.count("start") == 3 and dev.log.count("stop") == 2, dev.log
    res = await xfer(b, [W(0x42 << 1, start=True, stop=True)])
    assert res[0] & 1 == 1
    assert (await b.read(A_FLAGS)) & 2 == 0

async def scen_timeout(b):
    dev = b.gpio(I2cTarget(sc.SDA, sc.SCL, address=0x50))
    await b.setup(0, PROG, 0, cfg()); await b.start(1)
    dev.hang = True
    e = Enc(); e.word(W(0xA0, start=True, stop=True))
    await b.send(0, e.words()); await b.run(3000)
    assert (await b.read(A_FLAGS)) & 2, "bus error flag not set"
    await b.write(A_FLAGS, 0)
    from pemu.model import engine_base, R_STATUS
    await b.write(engine_base(0) + R_STATUS, 1 << 12)
    while (await b.status(0)) & 0: pass
    await b.write(sc.A_CTRL, sc.ctrl(en=1, flush=1)) if hasattr(sc, "ctrl") else None
    dev.hang = False
    await b.run(2000)
    # drain whatever samples arrived, then a fresh transfer
    from pemu.model import R_STATUS as _
    res = await xfer(b, [W(0xA0, start=True), W(0x00, stop=True)])
    assert [r & 1 for r in res] == [0, 0], res

def main():
    asyncio.run(scen_i2c(sc_bench())); print("i2c scenario checks: pass")
    tr = ind.record(scen_i2c, after=300)
    r = sigrok.decode("i2c", tr, {"scl": sc.SCL, "sda": sc.SDA}, ind.CLOCK)
    names = {"start", "repeat-start", "stop", "ack", "nack", "address-read", "address-write", "data-read", "data-write"}
    got = [t for *_, t in ind.anns(r, names)]
    A, Wr, R = "ACK", "Write", "Read"
    want = (["Start", "Address write: 50", Wr, A, "Data write: 10", A, "Data write: DE", A,
             "Data write: AD", A, "Data write: BE", A, "Stop"] +
            ["Start", "Address write: 50", Wr, A, "Data write: 10", A, "Start repeat",
             "Address read: 50", R, A, "Data read: DE", A, "Data read: AD", A,
             "Data read: BE", "NACK", "Stop"] +
            ["Start", "Address write: 42", Wr, "NACK", "Stop"])
    ind.expect(got, want, "i2c"); ind.no_problems(r); print("sigrok i2c (stand-in): pass")
    import shutil
    if shutil.which("sigrok-cli"): print("real sigrok-cli present: not run by this script")
    else: print("real sigrok-cli: not installed")
    bad = 0
    for clock in (50e6, 66e6):
        for mode, fmax in (("Sm", 100e3), ("Fm", 400e3)):
            div = sa.div_max(clock, 11, fmax)
            async def scen(b, div=div):
                b.gpio(I2cTarget(sc.SDA, sc.SCL, address=0x50))
                await b.setup(0, PROG, 0, cfg(div)); await b.start(1)
                for words in sa.i2c_traffic(b, W):
                    await xfer(b, words, polls=10_000_000)
                    await b.run(30 * (div + 1))
            s = sa.record(scen, clock)
            m = sa.i2c_measure(s, sc.SDA, sc.SCL, clock)
            for L in sa._i2c_limits(mode):
                v = m[L.param]
                if not v: print("  no samples", L.param); continue
                scale = 1
                lo, hi = min(v), max(v)
                ok = (L.lo is None or lo >= L.lo) and (L.hi is None or hi <= L.hi)
                bad += not ok
                print(f"  {clock/1e6:.0f} MHz {mode} CLKDIV {div}: {L.param} {lo:.3f}..{hi:.3f} {L.unit} limit {L.lo}..{L.hi} {'ok' if ok else 'FAIL'}")
    print("spec limits:", "pass" if not bad else f"{bad} FAIL")

def sc_bench():
    from pemu.bench import ModelBench
    return ModelBench()

if __name__ == "__main__":
    main()

async def scen_timeout2(b):
    dev = b.gpio(I2cTarget(sc.SDA, sc.SCL, address=0x50))
    await b.setup(0, PROG, 0, cfg()); await b.start(1)
    dev.hang = True
    e = Enc(); e.word(W(0xA0, start=True, stop=True))
    tx = e.words()
    await b.send(0, tx); await b.run(6000)
    assert (await b.read(A_FLAGS)) & 2, "bus error flag not set"
    await b.write(A_FLAGS, 0)
    dev.hang = False
    await b.run(3000)
    n = 0
    while True:                       # drop the failed transfer's samples
        try:
            await b.drain(0, 1, 200); n += 1
        except Exception:
            break
    res = await xfer(b, [W(0xA0, start=True), W(0x00, stop=True)])
    assert [r & 1 for r in res] == [0, 0], res
    print("timeout: flag set, bus recovers; dropped", n, "RX words")

if __name__ == "__main__" and "timeout" in sys.argv:
    asyncio.run(scen_timeout2(sc_bench()))
