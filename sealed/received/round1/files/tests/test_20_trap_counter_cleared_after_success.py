"""A completed WAIT clears the stall counter before the next WAIT.

SPEC: isa.md 2.2 "The counter and the edge-armed bit clear
      whenever any instruction completes."
CONFIDENCE: high
EXPECT: Step first false WAIT twice (counter 2); set flag and step successful WAIT. Next false WAIT with timeout 2 requires three evaluations, then handler. PC sequence 0,0,1,1,1,3.
"""

PROGRAM = """
.trap recover
wait 1 flag 0 timeout
wait 1 flag 0 timeout
halt: jmp halt
recover: jmp recover
"""

async def load(bench, source, *, engine=0, origin=0, clkdiv=0, pinmap=0, pincfg=0, shift=0, timeout=None):
    p = bench.assemble(source)
    base = 0x40 + 16 * engine
    await bench.load(engine, p.code, origin=origin)
    await bench.write(base + 0, clkdiv)
    await bench.write(base + 1, (origin // 4) | (p.wrap_bottom << 4) | (p.wrap_top << 10))
    await bench.write(base + 2, pinmap)
    await bench.write(base + 3, pincfg | (p.side_count << 7) | (int(p.side_pindir) << 9))
    await bench.write(base + 4, shift)
    if timeout is not None:
        await bench.write(base + 5, timeout)
        await bench.write(base + 6, p.trap)

async def step(bench, engine=0, loopback=False):
    await bench.write(0x60, (1 << (6 + engine)) | (int(loopback) << 2))

async def test(bench):
    await load(bench,PROGRAM,timeout=2)
    await bench.write(0x60,0x10)
    pcs=[]
    for i in range(6):
        if i==2: await bench.write(0x61,1)
        await step(bench)
        s=await bench.read(0x4D)
        pcs.append((s&31)|((s>>10)&32))
    assert pcs==[0,0,1,1,1,3],pcs
