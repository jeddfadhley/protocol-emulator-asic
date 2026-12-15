"""GPIO WAIT uses an absolute pin whereas PIN WAIT adds IN_BASE.

SPEC: isa.md 3 WAIT sources "absolute pin `index` == pol"; "pin `IN_BASE + index` == pol"
CONFIDENCE: high
EXPECT: IN_BASE=8: GPIO index0 is external low; PIN index0 is input8 high. Both waits initially hold; callback releases pin0, then pulls pin8 low, causing marker and completion in that order.
"""

PROGRAM = """
wait 1 gpio 0
set pins, 1
wait 0 pin 0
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
    bench.set_inputs(0xFFFE)
    await load(bench,PROGRAM,pinmap=(8<<12)|(8<<4),pincfg=1<<4)
    rec=bench.record()
    await bench.clocks(2)
    await bench.start(1)
    await bench.clocks(10)
    assert not (bench.pins & 256),hex(bench.pins)
    bench.set_inputs(0xFFFF)
    await bench.clocks(12)
    assert bench.pins&256,hex(bench.pins)
    bench.set_inputs(0xFEFF)
    await bench.clocks(12)
    assert not (bench.pins&256),hex(bench.pins)
    assert [lv for _,lv in rec.edges(8)]==[1,0],rec.edges(8)
