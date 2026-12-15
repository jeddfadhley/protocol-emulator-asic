"""SKIP selects flags 4–7 and negates them without clearing any flag.

SPEC: isa.md 2.5 Conditions "event flag n (0-7) is set. The flag is not cleared."; "Write `!` before a condition to negate it"
CONFIDENCE: high
EXPECT: With flags=0xA5, each condition contributes two bits (!flag, flag) in MSB-first order. For bits0..3 = 1,0,1,0 -> 01 10 01 10 = 0x66; bits4..7=0,1,0,1 -> 10 01 10 01 = 0x99. Flags remain 0xA5.
"""

PROGRAM = """
set y, 0
skip flag 4
set y, 1
in y, 1
set y, 0
skip !flag 4
set y, 1
in y, 1
set y, 0
skip flag 5
set y, 1
in y, 1
set y, 0
skip !flag 5
set y, 1
in y, 1
set y, 0
skip flag 6
set y, 1
in y, 1
set y, 0
skip !flag 6
set y, 1
in y, 1
set y, 0
skip flag 7
set y, 1
in y, 1
set y, 0
skip !flag 7
set y, 1
in y, 1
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
    await bench.write(0x61,0xA5)
    await bench.start(1)
    await bench.clocks(100)
    actual=(await bench.read(0x4B),await bench.read(0x61))
    assert actual==(153,0xA5),actual
