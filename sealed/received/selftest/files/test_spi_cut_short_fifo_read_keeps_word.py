"""A FIFO-port read cut short over SPI does not pop the word.

SPEC: isa.md 4 "A read of a FIFO port pops the RX FIFO only when the 16th bit
      of the word has been clocked, and only if the FIFO held data when the
      word started. A read that is cut short leaves the data in the FIFO".
CONFIDENCE: high
EXPECT: engine 0 pushes one word (21) into its RX FIFO. A raw SPI read of the
        FIFO port 0x4F ended after the command byte + 10 data bits leaves RX
        level 1; a full read then returns 21 and leaves RX level 0.
        Needs bench.spi(): SKIP on the model.
"""

PROG = """
    set x, 21
    in x, 16
    push
hang:
    jmp hang
"""

E0 = 0x40


async def test(bench):
    p = bench.assemble(PROG)
    await bench.load(0, p.code)
    await bench.write(E0 + 0x1, p.wrap_bottom << 4 | p.wrap_top << 10)
    await bench.start(1)
    await bench.clocks(50)
    assert (await bench.read(E0 + 0xD) >> 8) & 7 == 1, "the program did not push one word"
    await bench.spi([0x80 | 0x4F, 0, 0], bits=8 + 10)
    assert (await bench.read(E0 + 0xD) >> 8) & 7 == 1, "a cut-short read popped the word"
    assert await bench.read(E0 + 0xF) == 21
    assert (await bench.read(E0 + 0xD) >> 8) & 7 == 0
