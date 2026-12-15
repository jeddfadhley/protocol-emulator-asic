"""A FIFO-port read loaded while the RX FIFO is empty reads 0 and does not pop
a word the engine pushes before the read commits.

SPEC: isa.md 4 "A read of a FIFO port pops the RX FIFO only when the 16th bit
      of the word has been clocked, and only if the FIFO held data when the
      word started. ... an empty FIFO reads as 0 without losing a word that
      arrives during the read."
      API.md 4a: read_at(t) loads at edge t and commits at edge t + 124.
CONFIDENCE: high
EXPECT: CLKDIV 199, EN0 written at edge w: ticks at w+200, w+400, w+600
        (set x / in x / push): the word 21 is in the RX FIFO from edge w+600.
        A read loaded at w+590 (empty) returns 0; commit at w+714 does not pop:
        RX level 1. A read loaded at w+1500 returns 21 and pops: level 0.
"""

E0 = 0x40
PROG = """
    set x, 21
    in x, 16
    push
hang:
    jmp hang
"""


async def test(bench):
    prog = bench.assemble(PROG)
    await bench.load(0, prog.code)
    await bench.write(E0 + 0x0, 199)
    await bench.write(E0 + 0x1, prog.wrap_bottom << 4 | prog.wrap_top << 10)
    w = bench.now + 500
    await bench.write_at(w, 0x60, 0b01)
    first = await bench.read_at(w + 590, E0 + 0xF)
    level1 = (await bench.read(E0 + 0xD) >> 8) & 7
    second = await bench.read_at(w + 1500, E0 + 0xF)
    level2 = (await bench.read(E0 + 0xD) >> 8) & 7
    assert (first, level1, second, level2) == (0, 1, 21, 0), (first, level1, second, level2)
