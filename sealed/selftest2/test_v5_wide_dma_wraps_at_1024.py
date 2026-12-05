"""v5 wide DMA: a TX channel set through DMA0_ADDR wraps from 0x3FF to 0x000.

SPEC: v5.md 2.2 "`RAM_ADDR` wraps from 0x3FF to 0x000"; v5.md 4 "wide (after a
      write to `DMAn_ADDR`): `ADDR` wraps from 0x3FF to 0x000"; "`DMAn` (legacy)
      reads `{DIR, C, ADDR[6:0]}`"; isa-v4.md 4 "Step runs one tick of a
      disabled engine".
CONFIDENCE: high
EXPECT: RAM[0x3FF] = 0x1234, RAM[0x000] = 0x5678 written through RAM_ADDR
        0x3FF (auto-increment wraps). TX channel 0 at 0x3FF, COUNT 2, engine 0
        disabled: after it finishes, DMA0_ADDR = 0x001, DMA0_COUNT = 0, legacy
        DMA0 = 0x0001, TX level 2. Four STEPs run pull / mov x, osr / pull /
        mov y, osr: X = 0x1234, Y = 0x5678.
"""

E0 = 0x40
PROG = """
    pull block
    mov x, osr
    pull block
    mov y, osr
"""


async def test(bench):
    p = bench.assemble(PROG)
    await bench.load(0, p.code)
    await bench.write(E0 + 0x1, p.prog_reg(0))
    await bench.write(0x68, 0x3FF)
    await bench.write(0x69, 0x1234)
    await bench.write(0x69, 0x5678)
    assert await bench.read(0x68) == 0x001
    await bench.write(0x72, 0x3FF)                    # DMA0_ADDR, DIR 0 (TX), wide window
    await bench.write(0x73, 2)                        # DMA0_COUNT
    await bench.clocks(50)
    regs = [await bench.read(a) for a in (0x72, 0x73, 0x6A)]
    assert regs == [0x001, 0, 0x0001], [hex(r) for r in regs]
    st = await bench.read(E0 + 0xD)
    assert (st >> 5) & 7 == 2, f"TX level {(st >> 5) & 7}, expected 2"
    for _ in range(4):
        await bench.write(0x60, 1 << 6)               # STEP0
    x, y = await bench.read(E0 + 0x9), await bench.read(E0 + 0xA)
    assert (x, y) == (0x1234, 0x5678), (hex(x), hex(y))
