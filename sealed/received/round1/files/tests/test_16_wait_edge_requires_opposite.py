"""Rising-edge WAIT must see low during the current WAIT before high completes it.

SPEC: isa.md 3 WAIT sources "the pin has been seen at `!pol` and is now `pol`, both during this WAIT."
CONFIDENCE: high
EXPECT: Input8 starts high, which cannot finish WAIT 1 edge. After low then high, pin9 rises.
"""

PROGRAM = """
wait 1 edge 0
set pins, 1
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
    await load(bench,PROGRAM,pinmap=(8<<12)|(9<<4),pincfg=1<<4)
    await bench.start(1)
    await bench.clocks(20)
    assert not (bench.pins&512),hex(bench.pins)
    bench.set_inputs(0xFEFF)
    await bench.clocks(20)
    assert not (bench.pins&512),hex(bench.pins)
    bench.set_inputs(0xFFFF)
    await bench.clocks(20)
    assert bench.pins&512,hex(bench.pins)
