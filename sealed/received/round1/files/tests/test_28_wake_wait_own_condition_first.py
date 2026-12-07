"""WAIT flag auto-clear wins when both its own and WAKE conditions hold.

SPEC: isa.md 2.5 "The wait's own condition is checked
      first, so a flag it waits for is still cleared when it is the reason."
CONFIDENCE: high
EXPECT: FLAGS=0xC0: wake flag6 and wait flag7 both true. WAIT must clear flag7, leave flag6, then set X=9.
"""

PROGRAM = """
wake flag 6
wait 1 flag 7
set x, 9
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

async def test(bench):
    await load(bench,PROGRAM)
    await bench.write(0x61,0xC0)
    await bench.start(1)
    await bench.clocks(20)
    got=(await bench.read(0x61),await bench.read(0x49))
    assert got==(0x40,9),got
