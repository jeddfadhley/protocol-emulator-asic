"""v5 third engine: engine 2, set up through BANK.ENG and started with CTRL2, drives a pin.

SPEC: v5.md 8: "With `BANK.ENG` = 1 ...: 0x40-0x4F is engine 2's block",
      "`IMEM_SEL[2]` selects engine 2's instruction memory", "CTRL2 ... [0] EN2
      ... [4] RESTART2", "0x76 is `PC2`"; v5.md 5 "An absent engine ... reads 0".
CONFIDENCE: high
EXPECT: engine 2 runs `set pins, 1` then loops on word 1: PIN_OUT bit 10 = 1,
        PC2 = 1, CTRL2 reads 1; with BANK = 0, 0x76 is PC0 = 0 (engine 0 never
        ran). Engine 3's block (BANK.ENG, 0x50-0x5F) reads 0.
"""

PROG = """
    set pins, 1
loop:
    jmp loop
"""


async def test(bench):
    await bench.require("engine2")
    p = bench.assemble(PROG)
    await bench.load(2, p.code)
    await bench.write(0x78, 0b01)                      # BANK.ENG
    await bench.write(0x41, p.prog_reg(0))
    await bench.write(0x42, 10 << 4)                   # SET_BASE 10
    await bench.write(0x43, 1 << 4)                    # SET_COUNT 1
    await bench.write(0x78, 0)
    await bench.start(0b100)
    await bench.clocks(50)
    assert (await bench.read(0x63) >> 10) & 1 == 1
    assert await bench.read(0x79) == 1
    assert await bench.read(0x76) == 0
    await bench.write(0x78, 0b01)
    pc2 = await bench.read(0x76)
    e3 = await bench.read(0x51)
    await bench.write(0x78, 0)
    assert (pc2, e3) == (1, 0), (pc2, e3)
