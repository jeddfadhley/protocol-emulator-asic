"""Any-edge WAIT ignores a transition that occurred before first evaluation.

SPEC: isa.md 3 WAIT sources "The first evaluation of an any-edge WAIT records the pin level and arms the
      wait, so it never completes on that evaluation. An edge that is already
      visible then counts as the starting level."
CONFIDENCE: high
EXPECT: At first evaluation pin8 already low. First WAIT must stall until pin8 rises; second WAIT arms on high and stalls until pin8 falls.
"""

PROGRAM = """
wait any edge 0
set pins, 1
wait any edge 0
set pins, 0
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
    bench.set_inputs(0xFEFF)
    await load(bench,PROGRAM,pinmap=(8<<12)|(9<<4),pincfg=1<<4)
    await bench.start(1)
    await bench.clocks(20)
    assert not(bench.pins&512),hex(bench.pins)
    bench.set_inputs(0xFFFF)
    await bench.clocks(20)
    assert bench.pins&512,hex(bench.pins)
    bench.set_inputs(0xFEFF)
    await bench.clocks(20)
    assert not(bench.pins&512),hex(bench.pins)
