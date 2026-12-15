"""SET_COUNT 6 and 7 act as five, with pin indices wrapping at 16.

SPEC: isa.md 3 Pin writes; 4 register map "Writing n bits at base b sets pin `(b + k) mod 16` to bit k of the value."; "`SET_COUNT` values 6 and 7 act as 5."
CONFIDENCE: high
EXPECT: SET_BASE=14, SET pins,0 with PIN_OUT=FFFF affects only 14,15,0,1,2. Expected mask is 0xC007 and result 0x3FF8 for both count fields.
"""

PROGRAM = """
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
    for count in (6,7):
        await load(bench,PROGRAM,pinmap=14<<4,pincfg=count<<4)
        await bench.write(0x63,0xFFFF)
        await bench.start(1)
        await bench.clocks(12)
        got=await bench.read(0x63)
        assert got==0x3FF8,(count,hex(got))
        await bench.stop()
