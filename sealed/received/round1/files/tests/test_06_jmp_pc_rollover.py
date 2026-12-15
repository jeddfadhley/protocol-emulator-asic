"""Fall-through from PC 63 wraps to PC 0 modulo 64.

SPEC: isa.md 2.1 "Otherwise it is `PC + 1` (mod 64)."
CONFIDENCE: high
EXPECT: Wrap top=62 (not 63). Step raw JMP 63, SET X,11 at PC63 then fall through to PC0. STATUS PC[5] is bit15.
"""

async def step(bench, engine=0, loopback=False):
    await bench.write(0x60, (1 << (6 + engine)) | (int(loopback) << 2))

async def test(bench):
    await bench.load(0,[0xC01F]+[0]*62+[0xE02B])
    await bench.write(0x41,62<<10)
    await bench.write(0x60,0x10)
    await step(bench)
    s1=await bench.read(0x4D)
    await step(bench)
    s2=await bench.read(0x4D)
    x=await bench.read(0x49)
    assert (s1&0x801F,s2&0x801F,x)==(0x801F,0,11), (s1,s2,x)
