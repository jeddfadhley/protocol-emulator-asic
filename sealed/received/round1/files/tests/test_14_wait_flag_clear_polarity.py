"""WAIT flag clears a set flag only for polarity 1.

SPEC: isa.md 3 WAIT sources "event flag `index[2:0]` == pol. When pol = 1, the flag is cleared as the wait completes."
CONFIDENCE: high
EXPECT: Flags=0xA5; WAIT 0 flag1 completes with flags unchanged; WAIT 1 flag7 clears bit7 leaving 0x25.
"""

PROGRAM = """
wait 0 flag 1
wait 1 flag 7
halt: jmp halt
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
    await load(bench,PROGRAM)
    await bench.write(0x61,0xA5)
    await bench.write(0x60,0x10)
    await step(bench)
    a=await bench.read(0x61)
    await step(bench)
    b=await bench.read(0x61)
    assert (a,b)==(0xA5,0x25),(a,b)
