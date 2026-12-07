"""Conflicting same-tick engine flag writes resolve engine 0 then engine 1.

SPEC: isa.md 3 Event flags "There are 8 shared flags. Engines change them with `SET FLAG` and `WAIT flag`
      (auto-clear). Engine 0 applies first, then engine 1, then a host write to
      `FLAGS`, `FLAG_SET` or `FLAG_CLR` applies on top."
CONFIDENCE: medium (assumes common restart pulse aligns divider-zero evaluations)
EXPECT: Both engines start simultaneously. Engine0 sets flag0 and clears flag7; engine1 clears flag0 and sets flag7 on corresponding ticks. Final flags 0x80, not 0x01.
"""

PROGRAM = """
set flag, 0
clr flag, 7
halt: jmp halt
"""

OTHER = """
clr flag, 0
set flag, 7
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
    await load(bench,OTHER,engine=1)
    await bench.start(3)
    await bench.clocks(30)
    flags=await bench.read(0x61)
    assert flags==0x80,hex(flags)
