"""MOV add wraps modulo 65536 and supports the timestamp subtraction idiom.

SPEC: isa.md 2.5 "add a source to the register, modulo 2^16."; "measure a pulse with `mov x, ~time` at one edge and `mov x, x + time` at
      the next (X = width - 1 ticks)"
CONFIDENCE: high
EXPECT: Y=0xFFFF and X=3: MOV Y,Y+X ->2. At tick1 MOV X,~TIME gives 0xFFFE; delay 11 means subsequent ADD at tick13: X=11.
"""

PROGRAM = """
mov y, y + x
mov x, ~time [11]
mov x, x + time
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
    await load(bench, PROGRAM)
    await bench.write(0x49,3)
    await bench.write(0x4A,0xFFFF)
    await bench.start(1)
    await bench.clocks(100)
    xy=[await bench.read(a) for a in (0x49,0x4A)]
    assert xy==[11,2],xy
