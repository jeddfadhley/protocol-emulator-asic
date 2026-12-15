"""TIMED_OUT persists after successful instructions and clears only on its W1C bit.

SPEC: isa.md 2.2; 4 register map "sets the sticky `TIMED_OUT` status bit."; "Write 1 to bits 12-14 to clear them."
CONFIDENCE: high
EXPECT: False WAIT with timeout=0 traps to self-loop. Writing 0 or bit13 must leave bit12 set; writing bit12 clears it.
"""

PROGRAM = """
.trap recover
wait 1 flag 0 timeout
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

async def test(bench):
    await load(bench,PROGRAM,timeout=0)
    await bench.start(1)
    await bench.clocks(20)
    await bench.stop()
    seen=[await bench.read(0x4D)&0x1000]
    for v in (0,0x2000,0x1000):
        await bench.write(0x4D,v)
        seen.append(await bench.read(0x4D)&0x1000)
    assert seen==[4096,4096,4096,0],seen
