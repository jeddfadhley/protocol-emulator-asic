"""A partial SPI FIFO read must not pop a word; a full read begins immediately after command.

SPEC: isa.md 4 Host interface "For reads, `MISO` carries the word starting on the SCK falling
      edge after the command byte. No dummy bytes are needed."; "A
      read that is cut short leaves the data in the FIFO"
CONFIDENCE: high
EXPECT: RX0 contains one 0xB6E3. Raw read of 8 command +15 data bits aborts before commit. STATUS RX level1. Full raw read command 0xCF returns bytes B6 E3 at offsets1,2; subsequent full read returns 00 00.
"""

PROGRAM = """
in x, 16
push block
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
    await bench.write(0x49,0xB6E3)
    await bench.start(1)
    await bench.clocks(20)
    await bench.spi(bytes([0xCF,0,0]),bits=23)
    s=await bench.read(0x4D)
    full=await bench.spi(bytes([0xCF,0,0]))
    empty=await bench.spi(bytes([0xCF,0,0]))
    assert ((s>>8)&7,list(full[1:]),list(empty[1:]))==(1,[0xB6,0xE3],[0,0]),(s,full,empty)
