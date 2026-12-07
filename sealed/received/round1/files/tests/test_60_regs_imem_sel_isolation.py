"""IMEM_SEL isolates engine instruction memories and IMEM reads return zero.

SPEC: isa.md 4 register map "write only: instruction memory word `addr`, of the engines selected by `IMEM_SEL`. Reads return 0."; "[0] engine 0, [1] engine 1: the instruction memories an `IMEM` write reaches. Reset 3 (both)."
CONFIDENCE: high
EXPECT: Reset IMEM_SEL=3 so raw SET X,7 to address0 reaches both. Select engine1 only and overwrite address0 with SET X,19; IMEM read zero. STEP each engine gives X0=7 and X1=19.
"""

async def step(bench, engine=0, loopback=False):
    await bench.write(0x60, (1 << (6 + engine)) | (int(loopback) << 2))

async def test(bench):
    await bench.write(0,0xE027)
    await bench.write(0x70,2)
    await bench.write(0,0xE033)
    r=await bench.read(0)
    await bench.write(0x60,0x30)
    await step(bench,0)
    await step(bench,1)
    xy=[await bench.read(a) for a in (0x49,0x59)]
    assert (r,xy)==(0,[7,19]),(r,xy)
